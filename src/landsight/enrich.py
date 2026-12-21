"""What the boards don't say: the company's Glassdoor standing, what people in your role wrote lately, whether the employer's own board has the job, and the full text where a board gave only a snippet."""

import json
import re
import time

import httpx

from .normalize import norm_company, pay_from_text, route_kind, same_level, similar_titles
from .paths import CACHE

MONTH = 30 * 86400
SAME_JOB = 0.5


def company(api, name, glassdoor_id=None):
    data = api.search(engine="glassdoor_companies", q=name, max_age=MONTH)
    want = norm_company(name)
    hits = data.get("organic_results") or []
    hit = next((h for h in hits if glassdoor_id and h.get("employer_id") == glassdoor_id), None) \
        or next((h for h in hits if norm_company(h.get("name")) == want), None) \
        or next((h for h in hits if norm_company(h.get("name")).startswith(want) or want.startswith(norm_company(h.get("name")) or "~")), None)
    if not hit:
        return None
    return {k: hit.get(k) for k in ("employer_id", "name", "rating", "reviews", "ratings", "size", "industry", "headquarters", "link", "reviews_link")}


def role_reviews(api, employer_id, role, pages=2):
    """The newest reviews from people with this job title, and from everyone, for comparison."""
    reviews, total, info = [], None, {}
    for page in range(1, pages + 1):
        data = api.search(engine="glassdoor_reviews", employer_id=employer_id, sort_by="newest", job_title=role, page=page, max_age=MONTH)
        info = data.get("company_information") or info
        total = (data.get("search_information") or {}).get("total_results", total)
        got = data.get("reviews") or []
        reviews += [{k: r.get(k) for k in ("rating", "date", "title", "pros", "cons", "job_title", "location", "current_employee", "link")} for r in got]
        if len(got) < 10:
            break
    newest = [r["rating"] for r in reviews[:10] if r.get("rating")]
    return {"role": role, "total": total, "reviews": reviews, "newest_avg": round(sum(newest) / len(newest), 1) if newest else None,
            "newest_n": len(newest), "company": info}


def role_of(title):
    """'Sr. Backend Engineer II, NG-SIEM (Hybrid)' -> 'Software Engineer'-like role Glassdoor reviewers use."""
    t = title.lower()
    for words, role in ((("software", "backend", "frontend", "full stack", "fullstack", "developer", "sre", "platform"), "Software Engineer"),
                        (("data scientist",), "Data Scientist"), (("data engineer",), "Data Engineer"), (("product manager",), "Product Manager"),
                        (("designer",), "Designer"), (("engineer",), "Engineer")):
        if any(w in t for w in words):
            return role
    return re.split(r"[,(\-–]", title)[0].strip()


# ---- the employer's own board ------------------------------------------------------------------------------------

ATS = {
    "greenhouse": ("https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", lambda d: [(j["title"], j["absolute_url"]) for j in d.get("jobs", [])]),
    "lever": ("https://api.lever.co/v0/postings/{slug}?mode=json", lambda d: [(j["text"], j["hostedUrl"]) for j in d] if isinstance(d, list) else []),
    "ashby": ("https://api.ashbyhq.com/posting-api/job-board/{slug}", lambda d: [(j["title"], j["jobUrl"]) for j in d.get("jobs", [])]),
}
ATS_IN_URL = [("greenhouse", re.compile(r"greenhouse\.io/(?:embed/job_board\?for=)?([\w-]+)")), ("lever", re.compile(r"jobs\.lever\.co/([\w-]+)")),
              ("ashby", re.compile(r"jobs\.ashbyhq\.com/([\w.-]+)"))]


def board(ats, slug):
    path = CACHE / f"board-{ats}-{slug}.json"
    if path.exists() and time.time() - path.stat().st_mtime < 86400:
        return json.loads(path.read_text())
    url, read = ATS[ats]
    try:
        r = httpx.get(url.format(slug=slug), timeout=15, follow_redirects=True)
        jobs = read(r.json()) if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jobs))
    return jobs


def slugs(name):
    words = norm_company(name).split()
    return list(dict.fromkeys(s for s in ("".join(words), "-".join(words), words[0] if words else "") if len(s) >= 3))


def employer_board(job):
    """found: the employer's own board has this job; not_matched: its board exists but no title matches (the closest two are kept, since boards rename jobs); unknown: no public board found.
    A board found only by the name's first word ("New York Jets" -> "new") may be another company's, so it can say found but never not_matched."""
    candidates = [(ats, m.group(1)) for r in job["routes"] for ats, rx in ATS_IN_URL if (m := rx.search(r["url"] or ""))]
    candidates += [(ats, s) for s in slugs(job["company"]) for ats in ATS]
    first_word = (norm_company(job["company"]).split() or [""])[0]
    for ats, slug in dict.fromkeys(candidates):
        jobs = board(ats, slug)
        if not jobs:
            continue
        ranked = sorted(jobs, key=lambda j: similar_titles(j[0], job["title"]), reverse=True)
        best = ranked[0]
        if similar_titles(best[0], job["title"]) >= 0.75 and same_level(best[0], job["title"]):
            return {"status": "found", "ats": ats, "slug": slug, "url": best[1], "title": best[0], "open": len(jobs)}
        if slug == first_word and len(norm_company(job["company"]).split()) > 1:
            continue
        return {"status": "not_matched", "ats": ats, "slug": slug, "open": len(jobs),
                "closest": [{"title": t, "url": u} for t, u in ranked[:2]]}
    return {"status": "unknown"}


# ---- full text for snippet-only listings ---------------------------------------------------------------------------

def full_text(api, job, where):
    linkedin_id = next((l["source_id"] for l in job["listings"] if l["source"] == "linkedin" and l["source_id"]), None)
    return (linkedin_id and linkedin_posting(api, linkedin_id)) or google_posting(api, job, where)


def linkedin_posting(api, job_id):
    """LinkedIn's own page for a listing it found: the posting, its pay when shown, and its criteria (employment type, industry)."""
    j = api.search(engine="linkedin_jobs_listing", job_id=job_id, max_age=MONTH).get("job_result") or {}
    if not j.get("description"):
        return None
    criteria = [f"{c['name']}: {c['value']}" for c in j.get("job_criteria") or [] if c.get("name") and c.get("value") and c["value"] != "Not Applicable"]
    return {"source": "linkedin", "description": j["description"], "highlights": [{"title": "Job criteria", "items": criteria}] if criteria else [],
            "routes": [], "pay": pay_from_text(j.get("salary"), "LinkedIn"), "easy_apply": bool(j.get("easy_apply"))}


def google_posting(api, job, where):
    """One Google Jobs search for 'title company', in the place the job was found, finds the full posting and its apply routes."""
    if not where["google"]:
        return None
    title = re.split(r"\s[-–(|]|,|:", job["title"])[0].strip()
    params = {"engine": "google_jobs", "q": f"{title} {job['company']}", **{k: v for k, v in where["google"].items() if v}}
    if job["mode"] != "remote" or where["google"]["hl"] != "en":
        params["location"] = where["location"]
    data = api.search(max_age=MONTH, **params)
    want = norm_company(job["company"])
    for j in data.get("jobs_results") or []:
        got = norm_company(j.get("company_name"))
        if (got == want or got.startswith(want) or want.startswith(got or "~")) and similar_titles(j.get("title"), job["title"]) >= SAME_JOB:
            return {"source": "google_jobs", "description": j.get("description"), "highlights": j.get("job_highlights") or [],
                    "routes": [{"title": o.get("title"), "url": o.get("link"), "kind": route_kind(o.get("link"), job["company"])} for o in j.get("apply_options") or []]}
    return None
