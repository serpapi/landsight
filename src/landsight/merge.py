"""The same job on several boards becomes one record that keeps every board's view of it."""

import hashlib

from .normalize import norm_company, norm_title, same_level, similar_titles

SAME_TITLE = 0.8


def place_key(location):
    return (location or "").split(",")[0].strip().lower()


def merge(listings):
    jobs = []
    by_company = {}
    for l in sorted(listings, key=lambda l: (l["description"] is None, l["source"] != "google_jobs")):
        company = norm_company(l["company"])
        twin = next((j for j in by_company.get(company, [])
                     if similar_titles(j["title"], l["title"]) >= SAME_TITLE and same_level(j["title"], l["title"])
                     and (place_key(j["location"]) == place_key(l["location"]) or "remote" in (j["mode"], l["mode"]))), None)
        if twin:
            twin["listings"].append(l)
        else:
            job = {"id": job_id(company, l["title"], l["location"]), "title": l["title"], "company": l["company"],
                   "location": l["location"], "mode": l["mode"], "listings": [l]}
            jobs.append(job)
            by_company.setdefault(company, []).append(job)
    return [summarize(j) for j in jobs]


def job_id(company, title, location):
    return hashlib.sha1(f"{company}|{norm_title(title)}|{place_key(location)}".encode()).hexdigest()[:12]


def summarize(job):
    """One view of the job, keeping where each fact came from."""
    ls = job["listings"]
    first = lambda key: next((l[key] for l in ls if l[key]), None)
    pays = [l["pay"] for l in ls if l["pay"]]
    pays.sort(key=lambda p: (p["estimate"], p["source"] != "Google Jobs"))
    ratings = [l["rating"] for l in ls if l["rating"]]
    routes, seen = [], set()
    for l in ls:
        for r in l["routes"]:
            if r["url"] and r["url"] not in seen:
                seen.add(r["url"])
                routes.append(r)
    days = [l["days"] for l in ls if l["days"] is not None]
    return {
        **job,
        "sources": sorted({l["source"] for l in ls}),
        "description": max((l["description"] for l in ls if l["description"]), key=len, default=None),
        "snippet": first("snippet"),
        "highlights": first("highlights") or [],
        "skills": sorted({s for l in ls for s in l["skills"]}),
        "pay": pays[0] if pays else None,
        "pays": pays,
        "ratings": ratings,
        "glassdoor_id": first("glassdoor_id"),
        "days": min(days) if days else None,
        "routes": routes,
        "easy_apply": any(l["easy_apply"] for l in ls),
        "sponsored_only": all(l["sponsored"] for l in ls),
        "logo": first("logo"),
        "where": first("where"),
        "mode": "remote" if any(l["mode"] == "remote" for l in ls) else "hybrid" if any(l["mode"] == "hybrid" for l in ls) else "onsite",
    }
