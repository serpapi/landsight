"""Builds the demo: a landsight home with one Austin search over a fictional job market, read twice by the real
pipeline (three days ago, then a refresh today), a profile from examples/sample-cv.md and a small funnel.
No SerpApi key and no searches: board, lookup and company answers come from tools/demo/cast.py.

    uv run --with pillow python tools/demo/build.py ~/.local/share/landsight-demo [--grade] [--ollama-url URL]
"""

import argparse
import hashlib
import io
import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
QUERY, WHERE = "backend engineer", "Austin, Texas, United States"
WISHES = [("Go or Python on the backend", "want"), ("Product company, not consulting or staffing", "want"),
          ("Fintech or developer tools", "nice"), ("Heavy on-call rotation", "avoid"), ("Social media or ad tech", "avoid"),
          ("Crypto or gambling", "never"), ("Tobacco or weapons", "never"), ("Why the role is open", "ask")]
ELIGIBILITY = {"lives_in": "Austin, Texas, US", "authorized": "US (citizen)", "sponsorship": False, "clearance": "none",
               "hours": "US Central, business hours", "onsite": "3", "languages": "English", "contract": False}


def slug(name):
    return "".join(c for c in name.lower() if c.isalnum())


def linkedin_id(p):
    return str(4100000000 + p["n"])


def linkedin_link(p):
    return f"https://www.linkedin.com/jobs/view/{linkedin_id(p)}"


def logo_url(company):
    return f"https://logos.landsight-demo.invalid/{slug(company)}.png"


def money(n):
    return f"${n // 1000}K" if n >= 1000 else f"${n}"


PERIOD = {"year": "a year", "hour": "an hour", "month": "a month"}
SHORT = {"year": "/yr", "hour": "/hr", "month": "/mo"}


class Market:
    """Every posting's view on each board, in the shape that board's SerpApi engine returns."""

    def __init__(self, postings):
        self.postings = postings
        for n, p in enumerate(postings, 1):
            p["n"] = n

    def company(self, name):
        from cast import COMPANIES, FILLER_COMPANIES
        if name in COMPANIES:
            rating, reviews, industry, size, _, _ = COMPANIES[name]
        else:
            _, industry, rating = next(c for c in FILLER_COMPANIES if c[0] == name)
            reviews, size = (int(hashlib.sha1(name.encode()).hexdigest(), 16) % 900 + 40, "201 to 500 Employees")
        return dict(rating=rating, reviews=reviews, industry=industry, size=size, employer_id=int(hashlib.sha1(name.encode()).hexdigest(), 16) % 10**7)

    def apply_options(self, p):
        if p["ats"]:
            ats, board = p["ats"]
            own = {"title": p["company"], "link": f"https://boards.greenhouse.io/{board}/jobs/{4000 + p['n']}"}
        else:
            own = {"title": p["company"], "link": f"https://careers.{slug(p['company'])}.example/jobs/{p['n']}"}
        return [own, {"title": "LinkedIn", "link": linkedin_link(p)}]

    def google(self, p):
        b = p["boards"].get("google", {})
        lo_hi = p["pay"] and f"{money(p['pay'][0])}–{money(p['pay'][1])} {PERIOD[p['pay'][2]]}"
        return {"job_id": f"g{p['n']}", "title": b.get("title", p["title"]), "company_name": p["company"], "location": p["location"],
                "via": "LinkedIn", "description": p["text"], "job_highlights": highlights(p["text"]), "extensions": [f"{p['days']} days ago", *([lo_hi] if lo_hi else []), "Full-time"],
                "apply_options": self.apply_options(p), "share_link": f"https://www.google.com/search?ibp=htl;jobs#htivrt=jobs&htidocid=g{p['n']}",
                "thumbnail": logo_url(p["company"])}

    def salary(self, p):
        lo, hi, period = p["pay"]
        return {"min": lo, "max": hi, "period": period, "currency": "USD"}

    def indeed(self, p):
        b, c = p["boards"]["indeed"], self.company(p["company"])
        return {"job_id": f"i{p['n']}", "title": b.get("title", p["title"]), "company_name": p["company"],
                "location": "Remote" if p["location"] == "Anywhere" else p["location"], "link": f"https://www.indeed.com/viewjob?jk=demo{p['n']:04d}",
                "snippet": b.get("snippet"), "salary_range": p["pay"] and self.salary(p),
                "salary": p["pay"] and f"{money(p['pay'][0])} - {money(p['pay'][1])} {PERIOD[p['pay'][2]]}", "posted_at": f"{p['days']} days ago",
                "rating": c["rating"], "reviews": c["reviews"], "easy_apply": b.get("easy_apply", False), "sponsored": False,
                "thumbnail": logo_url(p["company"]), "remote_work": b.get("remote_work")}

    def glassdoor(self, p):
        b, c = p["boards"]["glassdoor"], self.company(p["company"])
        est = b.get("pay_source", "employer")
        return {"job_id": 1010000000000 + p["n"], "title": b.get("title", p["title"]), "company_name": p["company"],
                "location": "Remote" if p["location"] == "Anywhere" else p["location"], "link": f"https://www.glassdoor.com/job-listing/jv?jl={1010000000000 + p['n']}",
                "snippet": b.get("snippet"), "salary_range": p["pay"] and self.salary(p), "salary_source": est,
                "salary": p["pay"] and f"{money(p['pay'][0])} - {money(p['pay'][1])} ({'Employer' if est == 'employer' else 'Glassdoor'} est.)",
                "days_since_posted": p["days"], "company_rating": c["rating"], "company_id": c["employer_id"], "easy_apply": b.get("easy_apply", False),
                "sponsored": False, "skills": [], "thumbnail": logo_url(p["company"])}

    def linkedin(self, p):
        b = p["boards"]["linkedin"]
        return {"job_id": linkedin_id(p), "title": b.get("title", p["title"]), "company_name": p["company"],
                "location": "United States" if p["location"] == "Anywhere" else p["location"], "link": linkedin_link(p),
                "posted_date": (date.fromtimestamp(time.time()) - timedelta(days=p["days"])).isoformat(), "thumbnail": logo_url(p["company"])}

    def linkedin_posting(self, p):
        b, c = p["boards"]["linkedin"], self.company(p["company"])
        pay = b.get("salary") and p["pay"] and f"{money(p['pay'][0])}{SHORT[p['pay'][2]]} - {money(p['pay'][1])}{SHORT[p['pay'][2]]}"
        criteria = [("Seniority level", "Not Applicable"), ("Employment type", "Contract" if "contract" in p["title"].lower() else "Full-time"),
                    ("Industries", c["industry"])]
        return {**self.linkedin(p), "description": p["text"], "easy_apply": b.get("easy_apply", False), **({"salary": pay} if pay else {}),
                "job_criteria": [{"name": n, "value": v} for n, v in criteria if v]}


HIGHLIGHT = {"what you'll do": "Responsibilities", "responsibilities": "Responsibilities", "the work": "Responsibilities",
             "requirements": "Qualifications", "nice to have": "Qualifications"}


def highlights(text):
    """Google Jobs' own summary of a posting: its bulleted sections, under Google's headings."""
    out = {}
    for block in text.split("\n\n"):
        lines = block.splitlines()
        title = HIGHLIGHT.get(lines[0].strip().lower()) if lines else None
        if title:
            out.setdefault(title, []).extend(l[2:] for l in lines[1:] if l.startswith("- "))
    return [{"title": t, "items": items} for t, items in out.items()]


def titles(p):
    return {p["title"], *(b["title"] for b in p["boards"].values() if "title" in b)}


class FakeApi:
    """Stands in for landsight.api.Api; counts calls the way a real search would spend them."""

    def __init__(self, market):
        self.market, self.calls, self.cached, self.board_age = market, 0, 0, 86400

    def pages(self, records, size, params):
        page = int(params.get("next_page_token", "p1")[1:])
        chunk = records[(page - 1) * size: page * size]
        more = len(records) > page * size
        return {"jobs_results": chunk, "serpapi_pagination": {"next_page_token": f"p{page + 1}"} if more else {}}

    def search(self, max_age=None, **params):
        self.calls += 1
        m, engine, q = self.market, params["engine"], params.get("q", "")
        on = lambda board: [p for p in m.postings if board in p["boards"]]
        if engine == "google_jobs" and q == QUERY:
            return self.pages([m.google(p) for p in on("google")], 10, params)
        if engine == "google_jobs":
            hit = next((p for p in m.postings if q.endswith(p["company"]) and p.get("findable", True)
                        and any(t.startswith(q[: -len(p["company"])].strip()) for t in titles(p))), None)
            return {"jobs_results": [m.google(hit)] if hit else []}
        if engine == "indeed_jobs":
            return {"jobs_results": [m.indeed(p) for p in on("indeed")]}
        if engine == "glassdoor_jobs":
            return self.pages([m.glassdoor(p) for p in on("glassdoor")], 30, params)
        if engine == "linkedin_jobs":
            records, start = [m.linkedin(p) for p in on("linkedin")], int(params.get("start", 0))
            end = 60 if start == 0 else start + 10
            return {"jobs_results": records[start:end], "serpapi_pagination": {"next": "https://serpapi.com/search.json"} if len(records) > end else {}}
        if engine == "linkedin_jobs_listing":
            hit = next((p for p in m.postings if linkedin_id(p) == params["job_id"]), None)
            return {"job_result": m.linkedin_posting(hit)} if hit else {}
        if engine == "glassdoor_companies":
            c = m.company(q) if any(p["company"] == q for p in m.postings) else None
            if not c or c["rating"] is None:
                return {"organic_results": []}
            return {"organic_results": [{"name": q, "employer_id": c["employer_id"], "rating": c["rating"], "reviews": c["reviews"], "size": c["size"],
                                         "industry": c["industry"], "headquarters": "Austin, TX", "link": f"https://www.glassdoor.com/Overview/{slug(q)}"}]}
        return {}

    def account(self):
        return {}


def draw_logos(postings, cache):
    from PIL import Image, ImageDraw, ImageFont
    from cast import COMPANIES
    (cache / "logos").mkdir(parents=True, exist_ok=True)
    for name in {p["company"] for p in postings}:
        colour, initials = COMPANIES[name][4:] if name in COMPANIES else (
            "#%06x" % (int(hashlib.sha1(name.encode()).hexdigest(), 16) % 0xAAAAAA + 0x222222), "".join(w[0] for w in name.split()[:2]))
        img = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, 127, 127), radius=26, fill=colour)
        light = sum(int(colour[i:i + 2], 16) for i in (1, 3, 5)) > 560
        font = ImageFont.load_default(size=54)
        d.text((64, 66), initials, font=font, anchor="mm", fill="#1a1a1a" if light else "#ffffff")
        buf = io.BytesIO()
        img.save(buf, "PNG")
        src = logo_url(name)
        (cache / "logos" / hashlib.sha1(src.encode()).hexdigest()).write_bytes(b"image/png\n" + buf.getvalue())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("home")
    ap.add_argument("--grade", action="store_true", help="grade every reachable match with the model set below")
    ap.add_argument("--ollama-url", default=os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"))
    args = ap.parse_args()
    home = Path(args.home).expanduser()
    if (home / "landsight.db").exists():
        sys.exit(f"{home} already has a landsight.db; point at an empty folder.")
    os.environ["LANDSIGHT_HOME"] = str(home)
    sys.path.insert(0, str(Path(__file__).parent))

    from cast import FUNNEL, GONE_AFTER_FIRST_READ, NEW_AT_REFRESH, PAST_APPLICATIONS, STARS, filler, on_linkedin
    from landsight import enrich, pipeline, places, store
    from landsight.paths import CACHE, save_config

    save_config(llm_provider="ollama", ollama_url=args.ollama_url, full_text_limit=40, company_limit=60, auto_grade=0)
    rest = filler()
    linkedin_only = on_linkedin(STARS, rest)
    first = STARS + rest[:-NEW_AT_REFRESH] + linkedin_only
    second = [p for p in STARS if (p["company"], p["title"]) not in GONE_AFTER_FIRST_READ] + rest + linkedin_only
    market = Market(STARS + rest + linkedin_only)
    draw_logos(market.postings, CACHE)

    store.save_profile(cv_text=(ROOT / "examples" / "sample-cv.md").read_text(), cv_name="sample-cv.md",
                       wishes=[{"id": f"w{i}", "text": t, "kind": k} for i, (t, k) in enumerate(WISHES, 1)],
                       places=["Austin, TX"], remote_ok=True, pay_target=170000, pay_floor=None, eligibility=ELIGIBILITY)
    boards = {}
    for p in STARS:
        if p["ats"]:
            boards.setdefault(p["ats"][1], []).extend((t, market.apply_options(p)[0]["link"]) for t in titles(p))
    enrich.board = lambda ats, board_slug: boards.get(board_slug)

    real_time, shift = time.time, [3 * 86400]
    time.time = lambda: real_time() - shift[0]
    sid = store.new_search(QUERY, places.label([WHERE], False), "", None, [WHERE], False)

    def read(postings, fresh):
        market.postings = postings
        api = FakeApi(market)
        pipeline.api = lambda: api
        def say(**kv):
            if fields := {k: v for k, v in kv.items() if k in ("stage", "done", "total", "note", "sources")}:
                store.update_search(sid, **fields)
        r = pipeline.run_search(sid, say, fresh=fresh)
        before = store.search(sid)
        store.update_search(sid, state="done", stage="done", calls=(before["calls"] or 0) + r["calls"], cached=0, note=f"{r['jobs']} jobs", error=None)
        print(f"read {'again' if fresh else 'first'}: {r['jobs']} jobs, {r['new']} new, {r['calls']} searches")

    read(first, False)
    shift[0] = 0
    for p in market.postings:
        p["days"] += 3 if p in first else 0
    read(second, True)
    time.time = real_time

    jobs = store.jobs(sid)
    by = {(j["company"], j["title"]): j["id"] for j in jobs}
    for company, title, stage in FUNNEL:
        store.track(by[(company, title)], stage)
    for i, a in enumerate(PAST_APPLICATIONS):
        t = time.time() - a["days_ago"] * 86400
        store.run("insert into funnel (job_id, stage, channel, interest, follow_up, notes, events, job, updated) values (?, ?, ?, 3, null, '', ?, ?, ?)",
                  f"past{i}", a["stage"], a["channel"], json.dumps([{"t": t - 21 * 86400, "stage": "sent"}, {"t": t, "stage": "closed"}]),
                  json.dumps({"title": a["title"], "company": a["company"], "location": "Austin, TX"}), t)
    print(f"{len(jobs)} jobs in {home}")

    if args.grade:
        g = pipeline.grade_search(sid, lambda **kv: kv.get("done") and print(f"\rgraded {kv['done']}/{kv.get('total', '?')}", end=""), fetch_text=False)
        print(f"\n{g['graded']} graded, {len(g['failed'])} failed", *g["failed"][:5], sep="\n")


if __name__ == "__main__":
    main()
