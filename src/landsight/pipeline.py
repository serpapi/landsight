"""A search, start to finish: the boards, the merge, then the free and paid lookups for the listings you could take. Grading is its own step, since it needs your CV and a model."""

import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import enrich, places, score, store
from .api import Api, SourceError
from .grade import CantGrade, Grader, readiness, trouble
from .merge import merge
from .paths import llm_settings, lookup_limits, serpapi_key
from .score import in_reach, place
from .sources import LISTED_AS, SOURCES, search_all

KEPT = ("description", "highlights", "board", "company_info", "glassdoor_id", "text_tried", "text_pay", "text_easy_apply")


class NoKey(RuntimeError):
    pass


def api():
    key = serpapi_key()
    if not key:
        raise NoKey("No SerpApi key: set SERPAPI_KEY, or paste one on the setup page.")
    return Api(key)


def reachable(jobs, profile):
    """Listings the user could take, by place. Paid lookups are spent only on these."""
    return [j for j in jobs if in_reach(place(j, profile))]


def add_full_text(a, job, s):
    """Look the posting up once, on LinkedIn for a LinkedIn listing, else on Google Jobs where the job was found; a miss is remembered so it is never paid for twice."""
    job["text_tried"] = True
    got = enrich.full_text(a, job, job.get("where") or places.for_search(s)[0])
    if not got:
        return False
    job["description"], job["highlights"] = got["description"], got["highlights"] or job["highlights"]
    job["routes"] += [r for r in got["routes"] if r["url"] not in {x["url"] for x in job["routes"]}]
    job["sources"] = sorted(set(job["sources"]) | {got["source"]})
    job["text_pay"], job["text_easy_apply"] = got.get("pay"), got.get("easy_apply")
    fold_lookup(job)
    return True


def fold_lookup(job):
    """The pay and easy apply a full posting showed, which the board's listing lacked."""
    if job.get("text_pay") and job["text_pay"] not in job["pays"]:
        job["pays"] = job["pays"] + [job["text_pay"]]
        job["pay"] = job["pay"] or job["text_pay"]
    job["easy_apply"] = job["easy_apply"] or bool(job.get("text_easy_apply"))


def keep_lookups(job, old):
    """What lookups found outlives a refresh: their fields, and the apply links and sources none of the boards' listings gave."""
    for k in KEPT:
        if old.get(k) and not job.get(k):
            job[k] = old[k]
    listed = {r["url"] for l in old["listings"] for r in l["routes"]} | {r["url"] for r in job["routes"]}
    job["routes"] += [r for r in old["routes"] if r["url"] not in listed]
    job["sources"] = sorted(set(job["sources"]) | (set(old["sources"]) - {l["source"] for l in old["listings"]}))


def run_search(sid, say=lambda **kv: None, fresh=False):
    """`fresh` re-reads the boards past their day cache and merges into what the search already has:
    known jobs keep what was looked up about them and when they were first seen."""
    a = api()
    if fresh:
        a.board_age = 0
    now, tell = time.time(), say
    say = lambda **kv: tell(calls=a.calls, cached=a.cached, **kv)
    say(stage="search", note="Asking Google Jobs, Indeed, Glassdoor and LinkedIn")
    s = store.search(sid)
    where = places.for_search(s)
    skip = {"Google Jobs": lambda w: None if w["google"] else "no listings here", "Indeed": lambda w: None if w["indeed"] else "US only", "Glassdoor": lambda w: None,
            "LinkedIn": lambda w: "no remote filter" if s.get("remote") else None}
    say(plan=[dict(source=n, place=w["location"], skip=skip[n](w)) for n, _ in SOURCES for w in where])
    listings, sources = search_all(a, s["q"], where, bool(s.get("remote")), s.get("pages"), tick=lambda **kv: say(board=kv))
    say(sources=sources)
    if not listings:
        raise SourceError("No listings from any board. " + " ".join(s.get("note", "") for s in sources if not s["ok"]))
    jobs = merge(listings)
    say(stage="merge", note=f"{len(listings)} listings are {len(jobs)} distinct jobs")
    before = {j["id"]: j for j in store.jobs(sid)}
    if before and not store.runs(sid):
        store.add_run(sid, store.search(sid)["created"])
    for j in jobs:
        old = before.get(j["id"])
        j["first_seen"] = (old.get("first_seen") or store.search(sid)["created"]) if old else now
        j["last_seen"] = now
        if old:
            keep_lookups(j, old)
            fold_lookup(j)
    profile, limits = store.profile(), lookup_limits()
    near = best_first(reachable(jobs, profile), profile)

    unchecked = [j for j in near if not j.get("board")]
    say(stage="boards", done=0, total=len(unchecked), note="Checking employers' own boards")
    with ThreadPoolExecutor(24) as ex:
        for i, (j, b) in enumerate(zip(unchecked, ex.map(enrich.employer_board, unchecked)), 1):
            j["board"] = b
            say(done=i)

    thin = [j for j in near if not j.get("description") and not j.get("text_tried")]
    say(stage="text", done=0, total=len(thin), note="Finding full text for snippet-only listings, best matches first")
    paid = a.calls
    def text(j):
        if a.calls - paid >= limits["full_text"]:
            return
        try:
            add_full_text(a, j, s)
        except SourceError:
            pass
    with ThreadPoolExecutor(4) as ex:
        for i, _ in enumerate(ex.map(text, thin), 1):
            say(done=i)

    need = {}
    for j in near:
        if not j.get("company_info") and not any(r["source"] == "Glassdoor" for r in j["ratings"]):
            need.setdefault(j["company"], j)
    names = list(need)
    say(stage="companies", done=0, total=len(names), note="Looking up companies on Glassdoor, best matches first")
    info, paid = {}, a.calls
    for i, name in enumerate(names, 1):
        if a.calls - paid >= limits["companies"]:
            break
        try:
            info[name] = enrich.company(a, name, need[name].get("glassdoor_id"))
        except SourceError:
            info[name] = None
        say(done=i)
    for j in jobs:
        if info.get(j["company"]):
            j["company_info"] = info[j["company"]]
            j["glassdoor_id"] = j["glassdoor_id"] or info[j["company"]]["employer_id"]

    seen = {x["id"] for x in jobs}
    last_run = (store.runs(sid) or [{"t": store.search(sid)["created"]}])[-1]["t"]
    unseen = [{**j, "last_seen": j.get("last_seen") or last_run, "first_seen": j.get("first_seen") or store.search(sid)["created"]} for i, j in before.items() if i not in seen]
    unread = {LISTED_AS[b["source"]]: set(b["unread"]) for b in sources if b.get("unread")}
    for j in unseen:
        if not store.gone(j, store.runs(sid)) and any(l["source"] in unread and (not l.get("where") or l["where"]["location"] in unread[l["source"]]) for l in j["listings"]):
            j["unchecked"] = now
    store.save_jobs(sid, jobs + unseen)
    store.add_run(sid, now, new=sum(1 for j in jobs if j["id"] not in before) if before else None)
    return {"jobs": len(jobs), "new": sum(1 for j in jobs if j["id"] not in before), "calls": a.calls, "cached": a.cached}


def to_grade(sid, profile, fetch_text=False):
    """Reachable listings with text and no grade yet, or graded from a snippet whose full posting has turned up
    (or, with `fetch_text`, may still be looked up); best first by what is already known, so the cards at the top go first,
    and jobs no board lists any more after every live one."""
    done = store.grades(store.grade_key(profile))
    runs = store.runs(sid)
    todo = [j for j in reachable(store.jobs(sid), profile) if (j.get("description") or j.get("snippet") or (fetch_text and not j.get("text_tried")))
            and (j["id"] not in done or (done[j["id"]].get("thin") and (j.get("description") or (fetch_text and not j.get("text_tried")))))]
    return sorted(best_first(todo, profile), key=lambda j: store.gone(j, runs))


def best_first(jobs, profile):
    """By what is known before grading, so lookups and grading reach the likeliest matches first."""
    prefs = store.get_kv("prefs", score.DEFAULT_PREFS)
    return sorted(jobs, key=lambda j: -score.total(score.data_scores(j, profile), prefs["weights"], prefs["unknown"]))


def grade_search(sid, say=lambda **kv: None, limit=None, fetch_text=True):
    profile = store.profile()
    if not profile["cv_text"].strip():
        raise CantGrade("Add your CV on the profile page first.")
    settings = llm_settings()
    ready, why = readiness(settings)
    if not ready:
        raise CantGrade(why)
    grader = Grader(settings)
    key = store.grade_key(profile)
    a = api() if fetch_text and serpapi_key() else None
    waiting = to_grade(sid, profile, bool(a))
    todo = waiting[:limit] if limit else waiting
    s = store.search(sid)
    graded = store.grades(key)
    found = {"tried": 0, "found": 0}
    say(stage="grade", done=0, total=len(todo), note=f"Grading {len(todo)} listings with {grader.name}")
    wishes = [{"id": w["id"], "text": w["text"], "kind": w["kind"]} for w in profile["wishes"] if w["kind"] != "off"]
    failed, stopped, done, reading = [], [], [], {}

    def one(j):
        if stopped:
            return
        reading[j["id"]] = f"{j['title']} at {j['company']}"
        say(reading=list(reading.values()), reading_ids=list(reading))
        try:
            if a and not j.get("description") and not j.get("text_tried"):
                found["tried"] += 1
                try:
                    hit = add_full_text(a, j, s)
                    found["found"] += hit
                except SourceError:
                    pass
                store.save_jobs(sid, [j])
                if not j.get("description") and (j["id"] in graded or not j.get("snippet")):
                    return
            store.save_grade(j["id"], key, grader.grade(j, profile["cv_text"], wishes, profile.get("eligibility")))
            done.append(j["id"])
        except Exception as e:
            why = trouble(e, settings)
            if why:
                stopped.append(why)
            else:
                failed.append(f"{j['company']}: {type(e).__name__}: {e}")
        finally:
            reading.pop(j["id"], None)
            say(reading=list(reading.values()), reading_ids=list(reading), last=f"{j['title']} at {j['company']}")

    workers = 4 if grader.s["provider"] == "anthropic" else 3
    with ThreadPoolExecutor(workers) as ex:
        for i, _ in enumerate(as_completed([ex.submit(one, j) for j in todo]), 1):
            say(done=i, found=dict(found), note=f"Grading {len(todo)} listings with {grader.name}" + (f"; full postings found for {found['found']} of {found['tried']} snippets" if found["tried"] else ""))
    if a and a.calls:
        store.update_search(sid, calls=(store.search(sid)["calls"] or 0) + a.calls)
    if stopped:
        raise CantGrade(f"{stopped[0]} Graded {len(done)} of {len(todo)} before it stopped.")
    return {"graded": len(done), "failed": failed, "left": len(waiting) - len(todo), **found}
