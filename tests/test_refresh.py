from landsight import enrich, pipeline, store
from landsight.sources import listing

full_text = enrich.full_text


def boards(*titles):
    return lambda *a, **k: ([listing(source="indeed", title=t, company="Acme", location="Austin, TX", snippet="x") for t in titles],
                       [{"source": "Indeed", "ok": True, "count": len(titles)}])


def test_a_refresh_keeps_what_it_knew_and_marks_new_and_gone(fresh_store, monkeypatch):
    sid = store.new_search("engineer", "Austin", "us")
    monkeypatch.setattr(pipeline, "search_all", boards("Backend Engineer", "Data Engineer"))
    pipeline.run_search(sid)
    old = {j["title"]: j for j in store.jobs(sid)}
    store.save_jobs(sid, [{**old["Backend Engineer"], "description": "full text"}])

    monkeypatch.setattr(pipeline, "search_all", boards("Backend Engineer", "Platform Engineer"))
    r = pipeline.run_search(sid, fresh=True)
    jobs = {j["title"]: j for j in store.jobs(sid)}
    runs = store.runs(sid)
    assert r["new"] == 1 and runs[-1]["new"] == 1 and len(runs) == 2
    assert jobs["Backend Engineer"]["description"] == "full text"
    assert jobs["Backend Engineer"]["first_seen"] == old["Backend Engineer"]["first_seen"]
    assert jobs["Platform Engineer"]["first_seen"] == runs[-1]["t"]
    assert jobs["Data Engineer"]["last_seen"] < runs[-1]["t"]


def test_jobs_from_before_runs_were_recorded_still_show_as_gone(fresh_store, monkeypatch):
    sid = store.new_search("engineer", "Austin", "us")
    monkeypatch.setattr(pipeline, "search_all", boards("Data Engineer"))
    pipeline.run_search(sid)
    store.save_jobs(sid, [{k: v for k, v in j.items() if k not in ("first_seen", "last_seen")} for j in store.jobs(sid)])
    store.run("delete from kv")
    monkeypatch.setattr(pipeline, "search_all", boards("Platform Engineer"))
    pipeline.run_search(sid, fresh=True)
    gone = {j["title"]: j for j in store.jobs(sid)}["Data Engineer"]
    assert gone["last_seen"] < store.runs(sid)[-1]["t"]


def test_a_board_that_failed_leaves_its_jobs_unchecked_not_gone(fresh_store, monkeypatch):
    sid = store.new_search("engineer", "Austin", "us")
    austin = {"location": "Austin, TX"}
    found = lambda source, title: listing(source=source, title=title, company="Acme", location="Austin, TX", snippet="x", where=austin)
    monkeypatch.setattr(pipeline, "search_all", lambda *a, **k: ([found("glassdoor", "AI Developer"), found("indeed", "Data Engineer")], []))
    pipeline.run_search(sid)
    failed = [{"source": "Indeed", "ok": True, "count": 1}, {"source": "Glassdoor", "ok": False, "count": 0, "unread": ["Austin, TX"]}]
    monkeypatch.setattr(pipeline, "search_all", lambda *a, **k: ([found("indeed", "Platform Engineer")], failed))
    pipeline.run_search(sid, fresh=True)
    jobs, runs = {j["title"]: j for j in store.jobs(sid)}, store.runs(sid)
    assert not store.gone(jobs["AI Developer"], runs)
    assert store.gone(jobs["Data Engineer"], runs)
    from landsight.app import payload
    shown = {j["title"]: j for j in payload(sid)}
    assert shown["AI Developer"]["unchecked"] and not shown["Data Engineer"]["unchecked"]


def test_a_board_that_failed_doesnt_bring_back_a_job_already_gone(fresh_store, monkeypatch):
    sid = store.new_search("engineer", "Austin", "us")
    austin = {"location": "Austin, TX"}
    found = lambda source, title: listing(source=source, title=title, company="Acme", location="Austin, TX", snippet="x", where=austin)
    monkeypatch.setattr(pipeline, "search_all", lambda *a, **k: ([found("glassdoor", "AI Developer"), found("indeed", "Data Engineer")], []))
    pipeline.run_search(sid)
    monkeypatch.setattr(pipeline, "search_all", lambda *a, **k: ([found("indeed", "Data Engineer")], []))
    pipeline.run_search(sid, fresh=True)
    failed = [{"source": "Glassdoor", "ok": False, "count": 0, "unread": ["Austin, TX"]}]
    monkeypatch.setattr(pipeline, "search_all", lambda *a, **k: ([found("indeed", "Data Engineer")], failed))
    pipeline.run_search(sid, fresh=True)
    assert store.gone({j["title"]: j for j in store.jobs(sid)}["AI Developer"], store.runs(sid))


def test_a_refresh_keeps_the_ways_in_a_full_posting_lookup_found(fresh_store, monkeypatch):
    careers = {"title": "Acme careers", "url": "https://acme.com/jobs/1", "kind": "direct"}
    monkeypatch.setattr(pipeline.enrich, "full_text", lambda *a, **k: {"source": "google_jobs", "description": "full text", "highlights": [], "routes": [careers]})
    sid = store.new_search("engineer", "Austin", "us")
    monkeypatch.setattr(pipeline, "search_all", boards("Backend Engineer"))
    pipeline.run_search(sid)
    pipeline.run_search(sid, fresh=True)
    job = store.jobs(sid)[0]
    assert careers in job["routes"] and "google_jobs" in job["sources"]


def test_a_linkedin_job_takes_its_text_pay_and_criteria_from_linkedin_and_keeps_them(fresh_store, monkeypatch):
    posting = {"job_result": {"job_id": "7", "description": "Build the ledger service in Go.", "salary": "$60.00/hr - $75.00/hr", "easy_apply": True,
                              "job_criteria": [{"name": "Seniority level", "value": "Not Applicable"}, {"name": "Employment type", "value": "Contract"}]}}
    asked = []
    api = type("A", (), {"calls": 0, "cached": 0, "board_age": 0, "search": lambda self, **p: asked.append(p) or posting})()
    monkeypatch.setattr(pipeline, "api", lambda: api)
    monkeypatch.setattr(pipeline.enrich, "full_text", full_text)
    sid = store.new_search("engineer", "Austin", "us")
    found = lambda *a, **k: ([listing(source="linkedin", source_id="7", title="Backend Engineer", company="Acme", location="Austin, TX")], [])
    monkeypatch.setattr(pipeline, "search_all", found)
    pipeline.run_search(sid)
    pipeline.run_search(sid, fresh=True)
    pipeline.run_search(sid, fresh=True)
    job = store.jobs(sid)[0]
    assert len(job["pays"]) == 1
    assert [p["engine"] for p in asked] == ["linkedin_jobs_listing"] and asked[0]["job_id"] == "7"
    assert job["description"] == "Build the ledger service in Go." and job["sources"] == ["linkedin"] and job["easy_apply"]
    assert (job["pay"]["min"], job["pay"]["max"], job["pay"]["source"]) == (124800, 156000, "LinkedIn")
    assert job["highlights"] == [{"title": "Job criteria", "items": ["Employment type: Contract"]}]


def test_a_job_with_no_text_waits_for_its_posting_before_grading(fresh_store, monkeypatch):
    sid = store.new_search("engineer", "Austin", "us")
    found = lambda *a, **k: ([listing(source="linkedin", source_id="7", title="Backend Engineer", company="Acme", location="Austin, TX")], [])
    monkeypatch.setattr(pipeline, "search_all", found)
    monkeypatch.setattr(pipeline, "lookup_limits", lambda: {"full_text": 0, "companies": 0, "auto_grade": 0})
    pipeline.run_search(sid)
    profile = store.profile()
    assert len(pipeline.to_grade(sid, profile, fetch_text=True)) == 1 and not pipeline.to_grade(sid, profile)


def test_a_linkedin_posting_that_is_gone_falls_back_to_google_jobs():
    asked = []
    class Api:
        def search(self, **p):
            asked.append(p["engine"])
            return {"jobs_results": [{"title": "Backend Engineer", "company_name": "Acme", "description": "Run the billing API."}]} if p["engine"] == "google_jobs" else {}
    job = {"title": "Backend Engineer", "company": "Acme", "mode": "onsite",
           "listings": [listing(source="linkedin", source_id="7"), listing(source="indeed", snippet="x")]}
    got = full_text(Api(), job, {"location": "Austin, TX", "google": {"hl": "en", "gl": "us"}})
    assert asked == ["linkedin_jobs_listing", "google_jobs"] and got["source"] == "google_jobs"


def test_finding_the_full_posting_reaches_every_search_that_has_the_job(fresh_store, monkeypatch):
    from landsight import app as web
    monkeypatch.setattr(pipeline.enrich, "full_text", lambda *a, **k: {"source": "linkedin", "description": "Run the billing API.", "highlights": [], "routes": []})
    found = lambda *a, **k: ([listing(source="linkedin", source_id="7", title="Backend Engineer", company="Acme", location="Austin, TX")], [])
    monkeypatch.setattr(pipeline, "search_all", found)
    monkeypatch.setattr(pipeline, "lookup_limits", lambda: {"full_text": 0, "companies": 0, "auto_grade": 0})
    first, second = store.new_search("engineer", "Austin", "us"), store.new_search("backend", "Austin", "us")
    pipeline.run_search(first)
    pipeline.run_search(second)
    assert web.fulltext(store.jobs(first)[0]["id"]) == {"found": True}
    assert [store.jobs(s)[0]["description"] for s in (first, second)] == ["Run the billing API."] * 2
