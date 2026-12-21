"""The five dimensions that come from data. The three AI ones come from grade.py. Weighting happens in the browser, so dragging a weight never costs anything; `rank` mirrors it for the CLI."""

import re
import statistics
import time

from .normalize import norm_company, same_level, similar_titles

DIMS = ["fit", "wishes", "level", "pay", "place", "company", "fresh", "way"]
DEFAULT_WEIGHTS = {"fit": 5, "wishes": 4, "pay": 3, "place": 4, "level": 3, "company": 2, "fresh": 1, "way": 2}
DEFAULT_PREFS = {"weights": DEFAULT_WEIGHTS, "unknown": "avg", "musts": ["place", "eligible"]}
WAY = {"found": 10, "direct": 9, "easy": 6, "board": 4, "not_matched": 3, "aggregator": 3}


def clamp(x):
    return max(0.0, min(10.0, x))


def pay(job, target):
    p = job.get("pay")
    if not p or not target:
        return None
    return round(clamp(((p["min"] + p["max"]) / 2 / target - 0.6) / 0.6 * 10), 1)


def city(text):
    return (text or "").split(",")[0].strip().lower()


def region(text):
    parts = [p.strip().lower() for p in (text or "").split(",")]
    return parts[1].split()[0] if len(parts) > 1 and parts[1] else None


def place(job, profile):
    if job["mode"] == "remote":
        return 10.0 if profile.get("remote_ok", True) else 2.0
    loc = job.get("location") or ""
    if not loc:
        return None
    wanted = profile.get("places") or []
    if not wanted:
        return None
    if any(city(w) and city(w) == city(loc) for w in wanted):
        return 9.0 if job["mode"] == "hybrid" else 10.0
    if any(region(w) and region(w) == region(loc) for w in wanted):
        return 4.0
    return 1.0


def in_reach(place_score):
    """A place that is unknown (no cities given, or no location on the listing) doesn't rule a job out."""
    return place_score is None or place_score >= 5


def rating(job):
    """Glassdoor first (the company lookup, then the listing), Indeed's own rating otherwise."""
    if job.get("company_info") and job["company_info"].get("rating"):
        return {"value": job["company_info"]["rating"], "source": "Glassdoor", "reviews": job["company_info"].get("reviews")}
    by = {r["source"]: r for r in job.get("ratings") or []}
    return by.get("Glassdoor") or by.get("Indeed")


def company(job):
    r = rating(job)
    return round(clamp((r["value"] - 3) / 1.5 * 10), 1) if r else None


def age(job, now=None):
    """Days since posted as of now: a board gives the age on the day it was read, so the days since then are added."""
    if job.get("days") is None:
        return None
    seen = job.get("last_seen")
    return job["days"] + (max(0, int(((now or time.time()) - seen) // 86400)) if seen else 0)


def fresh(job):
    days = age(job)
    return None if days is None else round(clamp(10 - days / 3), 1)


def way(job):
    """The best way in that is known: the employer's board having the job beats a direct link beats easy apply beats a board."""
    board = (job.get("board") or {}).get("status")
    if board == "found":
        return "found"
    kinds = {r["kind"] for r in job.get("routes") or []}
    if "direct" in kinds or "ats" in kinds:
        return "direct"
    if board == "not_matched":
        return "not_matched"
    if job.get("easy_apply"):
        return "easy"
    return "board" if "board" in kinds else "aggregator"


def data_scores(job, profile):
    return {"pay": pay(job, profile.get("pay_target")), "place": place(job, profile), "company": company(job),
            "fresh": fresh(job), "way": float(WAY[way(job)])}


def wish_score(answers, wishes):
    got = most = 0
    for w in wishes:
        a = (answers.get(w["id"]) or {}).get("answer", "unknown")
        if w["kind"] == "want":
            most += 2
            got += 2 if a == "yes" else 0
        elif w["kind"] == "nice":
            most += 1
            got += 1 if a == "yes" else 0
        elif w["kind"] == "avoid":
            most += 1
            got += -2 if a == "yes" else 1
    return round(clamp(got / most * 10), 1) if most else None


def scores(job, profile, grade=None):
    s = data_scores(job, profile)
    s["fit"] = grade["fit"] if grade else None
    s["level"] = float(grade["level"]["score"]) if grade and grade["level"]["score"] is not None else None
    s["wishes"] = wish_score(grade["wishes"], profile.get("wishes", [])) if grade else None
    return s


def total(s, weights, unknown="avg"):
    num = den = 0.0
    for k, w in weights.items():
        v = s.get(k)
        if v is None:
            if unknown == "skip":
                continue
            v = 5.0 if unknown == "avg" else 2.0
        num += w * v
        den += w
    return round(num / den * 10) if den else 0


def blocked(job, s, profile, grade=None, musts=("place",)):
    """Reasons a listing is hidden: a must below 5, pay under the floor, a never-wish that hits, a hidden company."""
    why = [k for k in musts if k != "eligible" and s.get(k) is not None and s[k] < 5]
    if "eligible" in musts and grade and grade.get("eligible") == "blocked":
        why.append("dealbreaker: " + ", ".join(dict.fromkeys(g["demand"] for g in grade["gates"] if g["fits"] == "no")))
    if profile.get("pay_floor") and job.get("pay") and job["pay"]["max"] < profile["pay_floor"]:
        why.append("pay under your floor")
    for w in profile.get("wishes", []):
        if w["kind"] == "never" and grade and (grade["wishes"].get(w["id"]) or {}).get("answer") == "yes":
            why.append(f"dealbreaker: {w['text']}")
    if norm_company(job["company"]) in {norm_company(c) for c in profile.get("hidden_companies", [])}:
        why.append("hidden company")
    return why


def seniority(title):
    t = (title or "").lower()
    if re.search(r"\b(staff|principal|lead|architect|distinguished)\b", t):
        return "staff"
    if re.search(r"\b(senior|sr\b|sr\.|iii\b|iv\b)", t):
        return "senior"
    if re.search(r"\b(junior|jr\b|jr\.|entry|graduate|new grad|associate|intern)\b", t):
        return "junior"
    return "mid"


def midpoint(job):
    p = job.get("pay")
    return (p["min"] + p["max"]) / 2 if p else None


def market(jobs):
    """Each job's pay midpoint against the median midpoint of jobs at the same level and currency in the same search. Fewer than three peers at a level falls back to the whole search."""
    by_level, every = {}, {}
    for j in jobs:
        m = midpoint(j)
        if m:
            cur = j["pay"].get("currency", "USD")
            by_level.setdefault((seniority(j["title"]), cur), []).append(m)
            every.setdefault(cur, []).append(m)
    out = {}
    for j in jobs:
        lv, m, cur = seniority(j["title"]), midpoint(j), (j.get("pay") or {}).get("currency", "USD")
        peers, all_ = by_level.get((lv, cur), []), every.get(cur, [])
        base, scope = (statistics.median(peers), lv) if len(peers) >= 3 else (statistics.median(all_), "all") if len(all_) >= 3 else (None, None)
        vs = round((m - base) / base * 100) if m and base else None
        mids = [(p["min"] + p["max"]) / 2 for p in j.get("pays") or []]
        odd = ("the boards disagree by more than half" if len(mids) > 1 and max(mids) > 1.5 * min(mids)
               else "far below the market for its level; check whether it is hourly or monthly" if vs is not None and vs <= -55
               else "far above the market for its level; check the period and currency" if vs is not None and vs >= 120 else None)
        out[j["id"]] = {"level": lv, "scope": scope, "median": base, "n": len(peers) if scope == lv else len(all_), "vs": vs, "odd": odd, "currency": cur}
    return out


def history(jobs, funnel_rows):
    """For each job, the other applications at the same company, and the closed one it looks like a repost of."""
    by_company = {}
    for r in funnel_rows:
        by_company.setdefault(norm_company((r["job"] or {}).get("company")), []).append(r)
    out = {}
    for j in jobs:
        rows = [r for r in by_company.get(norm_company(j["company"]), []) if r["job_id"] != j["id"]]
        if not rows:
            continue
        repost = next((r for r in rows if r["stage"] == "closed" and same_level(r["job"]["title"], j["title"])
                       and similar_titles(r["job"]["title"], j["title"]) >= 0.8), None)
        out[j["id"]] = {"others": [{"title": r["job"]["title"], "stage": r["stage"], "updated": r["updated"]} for r in rows][:3],
                        "repost_of": repost and {"title": repost["job"]["title"], "updated": repost["updated"]}}
    return out
