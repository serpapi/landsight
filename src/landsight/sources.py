"""The four boards, each read into the same listing shape. Every run reports each source's outcome."""

from .api import SourceError
from .normalize import days_from_text, days_since, pay_from_range, pay_from_text, route_kind, work_mode


MAX_PAGES = 40
LINKEDIN_PAGES = 5


def listing(**kv):
    base = dict(source=None, source_id=None, title="", company="", location="", mode="onsite", pay=None, days=None,
                description=None, snippet=None, highlights=[], routes=[], link=None, rating=None, glassdoor_id=None,
                easy_apply=False, sponsored=False, skills=[], logo=None, where=None)
    return {**base, **kv}


def google_jobs(api, q, where, remote=False, pages=None, page=lambda n, got: None):
    if not where["google"]:
        raise Skipped(f"Google Jobs has no listings for {where['country']}")
    out, token = [], None
    for _ in range(pages or MAX_PAGES):
        params = {"engine": "google_jobs", "q": q, "location": where["location"], **{k: v for k, v in where["google"].items() if v}}
        if remote:
            params["ltype"] = "1"
        if token:
            params["next_page_token"] = token
        data = api.search(max_age=api.board_age, **params)
        for j in data.get("jobs_results", []):
            ext = j.get("extensions") or []
            pay_text = next((e for e in ext if any(w in e for w in (" a year", " an hour", " a month", " a week", " a day"))), None)
            routes = [{"title": o.get("title"), "url": o.get("link"), "kind": route_kind(o.get("link"), j.get("company_name"))} for o in j.get("apply_options") or []]
            out.append(listing(
                source="google_jobs", source_id=j.get("job_id"), title=j.get("title"), company=j.get("company_name"),
                location=j.get("location"), mode="remote" if remote else work_mode(j.get("location"), j.get("title"), *ext),
                pay=pay_from_text(pay_text, "Google Jobs") if pay_text else None,
                days=next((d for d in map(days_from_text, ext) if d is not None), None),
                description=j.get("description"), highlights=j.get("job_highlights") or [], routes=routes,
                link=j.get("share_link"), logo=j.get("thumbnail"), via=j.get("via"), where=where))
        page(_ + 1, len(out))
        token = data.get("serpapi_pagination", {}).get("next_page_token")
        if not token:
            break
    return out


def indeed(api, q, where, remote=False, pages=None, page=lambda n, got: None):
    if not where["indeed"]:
        raise Skipped("indeed_jobs searches indeed.com, which covers the US only")
    data = api.search(engine="indeed_jobs", q=q, l="remote" if remote else where["location"], max_age=api.board_age)
    out = []
    for j in data.get("jobs_results", []):
        routes = [{"title": "Indeed", "url": j.get("link"), "kind": "board"}]
        out.append(listing(
            source="indeed", source_id=j.get("job_id"), title=j.get("title"), company=j.get("company_name"),
            location=j.get("location"), mode="remote" if remote else work_mode(j.get("location"), j.get("title"), j.get("remote_work")),
            pay=pay_from_range(j.get("salary_range"), "Indeed", text=j.get("salary")),
            days=days_since(j.get("posted_date")) if j.get("posted_date") else days_from_text(j.get("posted_at")),
            description=j.get("description") or None, snippet=j.get("snippet"), routes=routes, link=j.get("link"),
            rating={"value": j["rating"], "reviews": j.get("reviews"), "source": "Indeed"} if j.get("rating") else None,
            easy_apply=bool(j.get("easy_apply")), sponsored=bool(j.get("sponsored")), logo=j.get("thumbnail"), where=where))
    return out


def glassdoor(api, q, where, remote=False, pages=None, page=lambda n, got: None):
    out, token = [], None
    for _ in range(pages or MAX_PAGES):
        params = dict(engine="glassdoor_jobs", q=q, location=where["location"])
        if remote:
            params["remote"] = "true"
        if token:
            params["next_page_token"] = token
        data = api.search(max_age=api.board_age, **params)
        for j in data.get("jobs_results", []):
            routes = [{"title": "Glassdoor", "url": j.get("link"), "kind": "board"}]
            out.append(listing(
                source="glassdoor", source_id=str(j.get("job_id")), title=j.get("title"), company=j.get("company_name"),
                location=j.get("location"), mode="remote" if remote else work_mode(j.get("location"), j.get("title")),
                pay=pay_from_range(j.get("salary_range"), "Glassdoor", estimate=j.get("salary_source") == "glassdoor_estimate", text=j.get("salary")),
                days=j.get("days_since_posted"), snippet=j.get("snippet"), routes=routes, link=j.get("link"),
                rating={"value": j["company_rating"], "reviews": None, "source": "Glassdoor"} if j.get("company_rating") else None,
                glassdoor_id=j.get("company_id"), easy_apply=bool(j.get("easy_apply")), sponsored=bool(j.get("sponsored")),
                skills=j.get("skills") or [], logo=j.get("thumbnail"), where=where))
        page(_ + 1, len(out))
        token = data.get("serpapi_pagination", {}).get("next_page_token")
        if not token:
            break
    return out


def linkedin(api, q, where, remote=False, pages=None, page=lambda n, got: None):
    """60 jobs on the first page, 10 on each after it, no text or pay: those come with the full posting, one search each."""
    if remote:
        raise Skipped("linkedin_jobs has no remote filter")
    out, seen = [], set()
    for n in range(min(pages or LINKEDIN_PAGES, LINKEDIN_PAGES)):
        data = api.search(max_age=api.board_age, engine="linkedin_jobs", q=q, location=where["location"], **({"start": 50 + 10 * n} if n else {}))
        for j in data.get("jobs_results", []):
            if j.get("job_id") in seen:
                continue
            seen.add(j.get("job_id"))
            out.append(listing(
                source="linkedin", source_id=j.get("job_id"), title=j.get("title"), company=j.get("company_name"),
                location=j.get("location"), mode=work_mode(j.get("location"), j.get("title")), days=days_since(j.get("posted_date")),
                routes=[{"title": "LinkedIn", "url": j.get("link"), "kind": "board"}], link=j.get("link"), logo=j.get("thumbnail"), where=where))
        page(n + 1, len(out))
        if not data.get("serpapi_pagination", {}).get("next"):
            break
    return out


class Skipped(Exception):
    pass


SOURCES = [("Google Jobs", google_jobs), ("Indeed", indeed), ("Glassdoor", glassdoor), ("LinkedIn", linkedin)]
LISTED_AS = {name: fetch.__name__ for name, fetch in SOURCES}


def search_all(api, q, places, remote=False, pages=None, tick=lambda **kv: None):
    """Every board in every place. Each board gets one status line: its count, and the places it skipped or failed.
    `tick` hears about every page read and every board and place finished, for the progress page."""
    listings, status = [], []
    for name, fetch in SOURCES:
        before, got, skipped, failed = api.calls + api.cached, 0, [], []
        for where in places:
            key = dict(source=name, place=where["location"])
            tick(**key, state="reading", pages=0, count=0)
            try:
                found = fetch(api, q, where, remote, pages, page=lambda n, c: tick(**key, state="reading", pages=n, count=c))
                listings += found
                got += len(found)
                tick(**key, state="done", count=len(found))
            except Skipped as e:
                skipped.append((where["location"], str(e)))
                tick(**key, state="skipped", note=str(e))
            except SourceError as e:
                failed.append((where["location"], str(e)))
                tick(**key, state="failed", note=str(e))
        ran = len(places) - len(skipped)
        note = "; ".join(f"{p}: {e}" for p, e in failed) or (skipped[0][1] if not ran else (f"not offered in {', '.join(p for p, _ in skipped)}" if skipped else ""))
        status.append({"source": name, "ok": None if not ran else (got > 0 or not failed), "count": got, "note": note,
                       "calls": api.calls + api.cached - before, "unread": [p for p, _ in failed]})
    return listings, status
