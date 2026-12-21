"""The app: search, browse the ranked listings, keep your profile, run your funnel. FastAPI over the same core the CLI uses."""

import hashlib
import io
import ipaddress
import json
import re
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, PackageLoader, select_autoescape
from jinja2.utils import htmlsafe_json_dumps

from . import enrich, pipeline, places, score, store
from .api import SourceError
from .grade import CantGrade, check, readiness
from .paths import CACHE, CONFIG, config, grade_batch, llm_settings, lookup_limits, save_config, serpapi_key

HERE = Path(__file__).parent
USER_AGENT = f"landsight/{version('landsight')} (+https://github.com/serpapi/landsight)"
env = Environment(loader=PackageLoader("landsight", "templates"), autoescape=select_autoescape())
env.filters["tojson"] = lambda v: htmlsafe_json_dumps(v, dumps=json.dumps, ensure_ascii=False)
env.filters["datefmt"] = lambda t: time.strftime("%-d %b", time.localtime(t)) if t else ""
env.filters["brand"] = lambda c: c.title() if c and c == c.lower() else c
env.filters["split_words"] = lambda s: [w for w in s.split() if w[:1].isalnum()]
env.filters["where"] = lambda s: places.short(s.get("places") or ([s["location"]] if s.get("location") else []), bool(s.get("remote")))
env.filters["dateshort"] = lambda iso: time.strftime("%-d %b", time.strptime(iso, "%Y-%m-%d")) if iso else ""
@asynccontextmanager
async def lifespan(_):
    resume_searches()
    yield


app = FastAPI(title="landsight", lifespan=lifespan)
app.mount("/assets", StaticFiles(directory=HERE / "assets"), name="assets")
env.globals["asset_v"] = lambda: int(max(f.stat().st_mtime for f in (HERE / "assets").iterdir()))
pool = ThreadPoolExecutor(max_workers=2)
LOOPBACK, bound = {"127.0.0.1", "localhost", "::1", "[::1]"}, {"loopback": True}


@app.middleware("http")
async def same_origin(request, call_next):
    """Other sites can make a browser post forms here, and a rebound DNS name can make them read pages. On loopback only
    loopback names are answered, and nothing that changes data is accepted from another origin."""
    host = request.headers.get("host", "")
    if bound["loopback"] and host.rsplit(":", 1)[0] not in LOOPBACK:
        return Response("Unknown host.", status_code=421)
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin and urlparse(origin).netloc != host:
        return Response("Refused: the request came from another site.", status_code=403)
    return await call_next(request)


def resume_searches():
    """A search the app was stopped in the middle of picks up where it was: the boards it already read come from the cache."""
    for s in store.searches():
        if s["state"] == "running":
            pool.submit(run, s["id"], bool(store.runs(s["id"])), True)
grading, lock = {}, threading.Lock()
account_cache, ready_cache = {}, {}


def page(name, **ctx):
    llm = llm_settings()
    model = llm["anthropic_model"] if llm["provider"] == "anthropic" else llm["ollama_model"].split(":")[0] + " · local"
    done = [s for s in store.searches() if s["state"] == "done"]
    ctx.setdefault("llm", llm)
    return HTMLResponse(env.get_template(name).render(
        here=name, has_key=bool(serpapi_key()), profile=store.profile(), account=account(), model_label=model, model_ready=model_ready(),
        funnel_count=len(store.tracked()), last_search=done[0]["id"] if done else None, **ctx))


def model_ready():
    llm = llm_settings()
    key = json.dumps(llm, sort_keys=True)
    if ready_cache.get("key") != key or ready_cache.get("t", 0) < time.time() - 60:
        ready_cache.update(key=key, t=time.time(), r=readiness(llm))
    return ready_cache["r"]


def account():
    if not serpapi_key():
        return None
    if account_cache.get("t", 0) > time.time() - 60:
        return account_cache["a"]
    try:
        a = pipeline.api().account()
        account_cache.update(t=time.time(), a=a)
        return a
    except Exception:
        return account_cache.get("a")


# ---- search ------------------------------------------------------------------------------------------------------

def mini_strip(scores, line):
    """Dots for a search card: each score's place on the axis the matches page would draw, stacked where scores tie."""
    if not scores:
        return None
    ts = sorted(round(t) for t in scores)
    lo, hi = min(ts[0], line) // 10 * 10, min(100, -(-(max(ts[-1], line) + 1) // 10) * 10)
    x = lambda t: round((t - lo) / (hi - lo) * 100, 1)
    stack, dots = {}, []
    for t in ts:
        stack[t] = stack.get(t, 0) + 1
        dots.append({"x": x(t), "n": stack[t], "up": t >= line})
    return {"dots": dots, "cut": x(line), "lo": lo, "hi": hi, "up": sum(d["up"] for d in dots)}


@app.get("/", response_class=HTMLResponse)
def home():
    recent, line = [], prefs_or_default().get("line", 70)
    for s in store.searches()[:12]:
        runs = store.runs(s["id"])
        jobs = [j for j in store.jobs(s["id"]) if not store.gone(j, runs)] if s["state"] == "done" else []
        t = totals(jobs)
        top = sorted(jobs, key=lambda j: -t.get(j["id"], 0))
        logos, seen = [], set()
        for j in top:
            if j["company"] not in seen and len(logos) < 5:
                seen.add(j["company"])
                logos.append({"company": j["company"], "logo": logo_url(j)})
        recent.append({**s, "jobs": len(jobs), "best": max(t.values()) if t else None, "logos": logos, "strip": mini_strip(list(t.values()), line), "line": line})
    return page("home.html", searches=recent, llm=llm_settings(), groups=places.GROUPS,
                countries={k: {"google": bool(v), "indeed": k == "United States"} for k, v in places.COUNTRIES.items()})


@app.post("/search")
def start(q: str = Form(...), where: str = Form(""), remote: str = Form(""), depth: str = Form("all")):
    if not serpapi_key():
        return RedirectResponse("/setup", status_code=303)
    typed = [p.strip() for p in where.split(";") if p.strip()] or ["United States"]
    sid = store.new_search(q.strip(), places.label(typed, bool(remote)), "", None if depth == "all" else 2, typed, bool(remote))
    pool.submit(run, sid)
    return RedirectResponse(f"/s/{sid}/run", status_code=303)


progress = {}


def run(sid, fresh=False, resumed=False):
    p = progress[sid] = {"t0": time.time(), "steps": {}, "boards": {}, "plan": [], "calls": 0, "cached": 0}

    def say(**kv):
        now = time.time()
        if kv.get("stage") and kv["stage"] not in p["steps"]:
            for st in p["steps"].values():
                st.setdefault("end", now)
            p["steps"][kv["stage"]] = {"start": now}
        if "board" in kv:
            b = kv["board"]
            key = f"{b['source']}|{b['place']}"
            old = p["boards"].get(key, {"start": now})
            p["boards"][key] = {**old, **b, "t": now, **({"end": now} if b["state"] != "reading" else {})}
        p.update({k: kv[k] for k in ("calls", "cached", "plan") if k in kv})
        fields = {k: v for k, v in kv.items() if k in ("stage", "done", "total", "note", "sources")}
        if fields:
            store.update_search(sid, **fields)

    try:
        r = pipeline.run_search(sid, say, fresh=fresh and not resumed)
        say(stage="done")
        if store.profile()["cv_text"].strip() and model_ready()[0] and lookup_limits()["auto_grade"]:
            start_grading(sid, lookup_limits()["auto_grade"])
        before = store.search(sid)
        store.update_search(sid, state="done", stage="done", calls=(before["calls"] or 0) + r["calls"] if fresh or resumed else r["calls"],
                            cached=r["cached"], note=f"{r['jobs']} jobs", error=None)
    except Exception as e:
        store.update_search(sid, state="done" if fresh or resumed else "error", stage="done", error=f"{type(e).__name__}: {e}")


@app.post("/s/{sid}/refresh")
def refresh(sid: int):
    s = store.search(sid) or raise_404()
    if s["state"] == "running":
        return RedirectResponse(f"/s/{sid}/run", status_code=303)
    store.update_search(sid, state="running", stage="search", done=0, total=0, error=None)
    pool.submit(run, sid, True)
    return RedirectResponse(f"/s/{sid}/run", status_code=303)


@app.get("/s/{sid}/run", response_class=HTMLResponse)
def running(sid: int):
    s = store.search(sid) or raise_404()
    return page("run.html", s=s)


@app.get("/api/s/{sid}")
def search_state(sid: int):
    s = store.search(sid) or raise_404()
    return {**s, "grading": grading.get(sid), "progress": progress.get(sid), "now": time.time(), "limits": lookup_limits()}


def raise_404():
    raise HTTPException(404)


# ---- listings ----------------------------------------------------------------------------------------------------

def prefs_or_default():
    return store.get_kv("prefs", score.DEFAULT_PREFS)


def totals(jobs):
    """The score each job gets with the saved weights, for pages that show a ring without the live re-ranking."""
    p, pr = store.profile(), prefs_or_default()
    grades = store.grades(store.grade_key(p))
    return {j["id"]: score.total(score.scores(j, p, grades.get(j["id"])), pr["weights"], pr["unknown"]) for j in jobs if j.get("id")}


def payload(sid):
    p = store.profile()
    grades = store.grades(store.grade_key(p))
    tracked, passed = store.tracked(), store.passes()
    jobs = store.jobs(sid)
    markets = score.market(jobs)
    runs = store.runs(sid)
    latest = runs[-1]["t"] if runs else None
    past = score.history(jobs, store.funnel())
    out = []
    for j in jobs:
        g = grades.get(j["id"])
        s = score.data_scores(j, p)
        if g:
            s.update(fit=g["fit"], level=None if g["level"]["score"] is None else float(g["level"]["score"]))
        out.append({
            "id": j["id"], "title": j["title"], "company": j["company"], "location": j["location"], "mode": j["mode"],
            "pay": j["pay"], "pays": j["pays"], "rating": score.rating(j), "ratings": j["ratings"], "company_info": j.get("company_info"),
            "days": score.age(j), "routes": j["routes"][:8], "board": j.get("board"), "way": score.way(j), "sources": j["sources"],
            "easy_apply": j["easy_apply"], "logo": logo_url(j), "thin": not j.get("description"), "skills": j.get("skills", [])[:12],
            "snippet": (j.get("description") or j.get("snippet") or "")[:600], "glassdoor_id": j.get("glassdoor_id"),
            "scores": s, "grade": g, "stage": tracked.get(j["id"]), "passed": passed.get(j["id"]),
            "reachable": score.in_reach(s["place"]), "market": markets[j["id"]], "text_tried": bool(j.get("text_tried")),
            "first_seen": j.get("first_seen"), "new": len(runs) > 1 and j.get("first_seen") == latest,
            "gone": store.gone(j, runs), "unchecked": bool(runs and j.get("unchecked", 0) >= runs[-1]["t"]), "last_seen": j.get("last_seen"), "history": past.get(j["id"]),
        })
    return out


@app.get("/s/{sid}", response_class=HTMLResponse)
def listings(sid: int):
    s = store.search(sid) or raise_404()
    if s["state"] != "done":
        return RedirectResponse(f"/s/{sid}/run", status_code=303)
    p = store.profile()
    jobs = payload(sid)
    ungraded = sum(1 for j in jobs if j["reachable"] and not j["grade"] and (j["snippet"] or not j["text_tried"]))
    return page("listings.html", s=s, jobs=jobs, prefs=prefs_or_default(), runs=store.runs(sid),
                wishes=p["wishes"], ungraded=ungraded, llm=llm_settings(), dims=score.DIMS, batch=grade_batch(),
                again=refresh_estimate(s))


def refresh_estimate(s):
    """What a refresh will read and roughly spend: as many board pages as the last read took, or a guess from the places and depth before any read."""
    where, limits, every = places.for_search(s), lookup_limits(), not s.get("pages")
    boards = sum((10 if every else 2) * bool(w["google"]) + (8 if every else 2) + w["indeed"] + (5 if every else 2) * (not s.get("remote")) for w in where)
    last = sum(x.get("calls") or 0 for x in s["sources"])
    return {"places": len(where), "boards": last or boards, "last": last, "lookups": limits["full_text"] + limits["companies"], "grade": limits["auto_grade"]}


@app.get("/api/job/{jid}")
def job_detail(jid: str):
    j = store.job(jid) or raise_404()
    return {k: j.get(k) for k in ("id", "description", "snippet", "highlights", "routes", "board", "company_info", "skills", "pays", "ratings", "listings_meta")} | \
        {"sources": [{"source": l["source"], "link": l["link"], "via": l.get("via")} for l in j["listings"]]}


@app.get("/api/s/{sid}/jobs")
def jobs_json(sid: int):
    return payload(sid)


@app.post("/api/s/{sid}/grade")
def grade(sid: int, body: dict = Body({})):
    return start_grading(sid, body.get("limit"), body.get("fetch", True))


def start_grading(sid, limit=None, fetch=True):
    """Grade the best ungraded matches, `limit` at a time (all when None), in the background."""
    if grading.get(sid, {}).get("state") == "running":
        return grading[sid]
    grading[sid] = {"state": "running", "done": 0, "total": 0, "note": "Starting", "started": time.time()}

    def work():
        def say(**kv):
            grading[sid].update({k: v for k, v in kv.items() if k in ("done", "total", "note", "reading", "reading_ids", "last", "found")})
        try:
            r = pipeline.grade_search(sid, say, limit=limit, fetch_text=fetch)
            grading[sid].update(state="done", failed=r["failed"], graded=r["graded"], ended=time.time())
        except Exception as e:
            grading[sid].update(state="error", error=str(e) if isinstance(e, CantGrade) else f"{type(e).__name__}: {e}")

    pool.submit(work)
    return grading[sid]


@app.post("/api/prefs")
def prefs(body: dict = Body(...)):
    store.set_kv("prefs", {k: body[k] for k in ("weights", "unknown", "musts", "line") if k in body})
    return {"ok": True}


@app.post("/api/wishes/kind")
def wish_kind(body: dict = Body(...)):
    p = store.profile()
    for w in p["wishes"]:
        if w["id"] == body["id"]:
            w["kind"] = body["kind"]
    store.save_profile(wishes=p["wishes"])
    return {"ok": True}


@app.post("/api/job/{jid}/track")
def track(jid: str, body: dict = Body(...)):
    store.track(jid, body.get("stage"), **{k: v for k, v in body.items() if k != "stage"})
    return {"ok": True}


@app.post("/api/job/{jid}/untrack")
def untrack(jid: str):
    store.untrack(jid)
    return {"ok": True}


@app.post("/api/job/{jid}/pass")
def pass_job(jid: str, body: dict = Body(...)):
    store.pass_job(jid, body.get("reason", "none"))
    return {"ok": True}


@app.post("/api/job/{jid}/unpass")
def unpass(jid: str):
    store.unpass(jid)
    return {"ok": True}


@app.post("/api/company/hide")
def hide(body: dict = Body(...)):
    p = store.profile()
    names = [n for n in p["hidden_companies"] if n != body["name"]]
    if body.get("hide", True):
        names.append(body["name"])
    store.save_profile(hidden_companies=names)
    return {"ok": True}


@app.get("/api/job/{jid}/reviews")
def reviews(jid: str):
    j = store.job(jid) or raise_404()
    employer = j.get("glassdoor_id") or (j.get("company_info") or {}).get("employer_id")
    a = pipeline.api()
    if not employer:
        info = enrich.company(a, j["company"])
        employer = info and info["employer_id"]
    if not employer:
        return {"error": f"No Glassdoor page found for {j['company']}."}
    try:
        return enrich.role_reviews(a, employer, enrich.role_of(j["title"]))
    except SourceError as e:
        return {"error": str(e)}


@app.post("/api/job/{jid}/fulltext")
def fulltext(jid: str):
    """Every search that found the job gets the posting; after the first, the lookup comes from the cache."""
    rows = store.rows("select search_id, data from jobs where id = ?", jid)
    if not rows:
        raise_404()
    found, a = False, pipeline.api()
    for row in rows:
        j = json.loads(row["data"])
        if not j.get("description"):
            found = pipeline.add_full_text(a, j, store.search(row["search_id"])) or found
            store.save_jobs(row["search_id"], [j])
    return {"found": found}


def logo_url(j):
    return f"/logo/{j['id']}" if j.get("logo") else None


@app.get("/logo/{jid}")
def logo(jid: str):
    """Boards' logos, fetched once and cached on disk, so the page loads each from here."""
    j = store.job(jid)
    src = j and j.get("logo")
    if not src or not src.startswith(("https://", "http://")):
        raise_404()
    path = CACHE / "logos" / hashlib.sha1(src.encode()).hexdigest()
    if not path.exists():
        got = fetch_image(src)
        if not got:
            raise_404()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(got[0].encode() + b"\n" + got[1])
    kind, body = path.read_bytes().split(b"\n", 1)
    return Response(body, media_type=kind.decode(), headers={"Cache-Control": "max-age=604800", "X-Content-Type-Options": "nosniff",
                                                             "Content-Security-Policy": "sandbox"})


def fetch_image(url, hops=4, limit=2_000_000):
    """A raster image from a public address, under `limit` bytes; every redirect is checked like the first address."""
    for _ in range(hops):
        if not public(url):
            return None
        try:
            with httpx.stream("GET", url, timeout=10, headers={"User-Agent": USER_AGENT}) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers.get("location", ""))
                    continue
                kind = r.headers.get("content-type", "")
                if r.status_code != 200 or not kind.startswith("image/") or "svg" in kind:
                    return None
                body = b""
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > limit:
                        return None
                return kind, body
        except httpx.HTTPError:
            return None
    return None


def public(url):
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return False
    try:
        return all(ipaddress.ip_address(info[4][0]).is_global for info in socket.getaddrinfo(u.hostname, None))
    except (OSError, ValueError):
        return False


# ---- profile, funnel, setup --------------------------------------------------------------------------------------

@app.get("/profile", response_class=HTMLResponse)
def profile_page(saved: int = 0):
    done = [s for s in store.searches() if s["state"] == "done"]
    mids = [m for m in (score.midpoint(j) for j in store.jobs(done[0]["id"])) if m] if done else []
    return page("profile.html", llm=llm_settings(), request_saved=saved, mids=mids)


@app.post("/profile")
async def save_profile(cv_text: str = Form(""), cv: UploadFile | None = File(None), places: str = Form(""), remote_ok: str = Form(""),
                       pay_target: str = Form(""), pay_floor: str = Form(""), wishes: str = Form("[]"), eligibility: str = Form("{}")):
    text, name = cv_text, store.profile()["cv_name"]
    if cv and cv.filename:
        raw = await cv.read()
        text, name = read_cv(cv.filename, raw), cv.filename
    target, floor = money(pay_target), money(pay_floor)
    ws = [w for w in json.loads(wishes or "[]") if w.get("text", "").strip()]
    for i, w in enumerate(ws):
        w["id"] = w.get("id") or f"w{int(time.time() * 1000) % 10**8}{i}"
    store.save_profile(cv_text=text, cv_name=name, places=[p.strip() for p in places.split(";") if p.strip()],
                       remote_ok=bool(remote_ok), pay_target=target, pay_floor=floor, wishes=ws,
                       eligibility={k: v for k, v in json.loads(eligibility or "{}").items() if v not in (None, "")})
    return RedirectResponse("/profile?saved=1", status_code=303)


def money(text):
    t = text.replace(",", "").replace("$", "").strip().lower()
    return int(float(t[:-1]) * 1000) if t.endswith("k") else int(float(t)) if t else None


def read_cv(filename, raw):
    if filename.lower().endswith(".pdf"):
        from pypdf import PdfReader
        text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages)
        return re.sub(r"[\ue000-\uf8ff]", "", text)
    return raw.decode("utf-8", errors="replace")


@app.get("/funnel", response_class=HTMLResponse)
def funnel():
    rows = store.funnel()
    t = totals([store.job(r["job_id"]) or {} for r in rows])
    for r in rows:
        r["score"] = t.get(r["job_id"])
        r["job"]["logo"] = logo_url({"id": r["job_id"], "logo": r["job"].get("logo")})
    reached = sum(1 for r in rows if r["stage"] in ("interviewing", "offer") or any(e.get("stage") == "interviewing" for e in r["events"]))
    by_channel = {}
    for r in rows:
        stages = {e.get("stage") for e in r["events"]} | {r["stage"]}
        c = by_channel.setdefault(r["channel"] or "posting", {"sent": 0, "replied": 0, "interview": 0})
        c["sent"] += bool(stages & {"sent", "replied", "interviewing", "offer"})
        c["replied"] += bool(stages & {"replied", "interviewing", "offer"})
        c["interview"] += bool(stages & {"interviewing", "offer"})
    due = [r for r in rows if r["follow_up"] and r["follow_up"] <= time.strftime("%Y-%m-%d", time.localtime(time.time() + 7 * 86400))]
    order = {st: i for i, st in enumerate(store.STAGES)}
    furthest = [max([order[e["stage"]] for e in r["events"] if e.get("stage") in order and e["stage"] != "closed"] + [0]) for r in rows]
    reach = {st: sum(1 for f in furthest if f >= order[st]) for st in ["watching", "sent", "replied", "interviewing", "offer"]}
    rated = [(c, v) for c, v in by_channel.items() if v["sent"]]
    best = max(rated, key=lambda cv: (cv[1]["interview"] / cv[1]["sent"], cv[1]["sent"])) if sum(v["sent"] for _, v in rated) >= 10 else None
    return page("funnel.html", rows=rows, stages=store.STAGES, channels=store.CHANNELS, reached=reached, by_channel=by_channel, due=due, reach=reach, best=best)


@app.get("/setup", response_class=HTMLResponse)
def setup(saved: int = 0):
    shown = str(CONFIG).replace(str(Path.home()), "~", 1)
    return page("setup.html", llm=llm_settings(), limits=lookup_limits(), request_saved=saved, config_path=shown)


@app.post("/setup")
def save_setup(serpapi_key: str = Form(""), llm_provider: str = Form("anthropic"), anthropic_key: str = Form(""), anthropic_model: str = Form(""),
               ollama_url: str = Form(""), ollama_model: str = Form(""), full_text_limit: int = Form(25), company_limit: int = Form(30), auto_grade: int = Form(60)):
    kv = {"llm_provider": llm_provider, "full_text_limit": max(full_text_limit, 0), "company_limit": max(company_limit, 0), "auto_grade": max(auto_grade, 0)}
    for k, v in dict(serpapi_key=serpapi_key, anthropic_key=anthropic_key, anthropic_model=anthropic_model, ollama_url=ollama_url, ollama_model=ollama_model).items():
        if v.strip():
            kv[k] = v.strip()
    save_config(**kv)
    account_cache.clear()
    ready_cache.clear()
    return RedirectResponse("/setup?saved=1", status_code=303)


@app.post("/api/llm/test")
def test_llm(body: dict = Body({})):
    """What grading would use once the setup form is saved, environment variables still winning, tried with one small real request."""
    typed = {k: str(v).strip() for k, v in body.items() if k in ("llm_provider", "anthropic_key", "anthropic_model", "ollama_url", "ollama_model") and str(v).strip()}
    ok, message = check(llm_settings({**config(), **typed}))
    return {"ok": ok, "message": message}


def serve(host="127.0.0.1", port=8812, open_browser=True):
    bound["loopback"] = host in LOOPBACK
    import uvicorn
    if open_browser and host in ("127.0.0.1", "localhost"):
        import webbrowser
        threading.Timer(1.0, lambda: webbrowser.open(f"http://{host}:{port}")).start()
    uvicorn.run(app, host=host, port=port, log_level="warning")
