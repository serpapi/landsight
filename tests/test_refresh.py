from landsight import pipeline, store
from landsight.sources import listing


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
    monkeypatch.setattr(pipeline.enrich, "full_text", lambda *a, **k: {"description": "full text", "highlights": [], "routes": [careers]})
    sid = store.new_search("engineer", "Austin", "us")
    monkeypatch.setattr(pipeline, "search_all", boards("Backend Engineer"))
    pipeline.run_search(sid)
    pipeline.run_search(sid, fresh=True)
    job = store.jobs(sid)[0]
    assert careers in job["routes"] and "google_jobs" in job["sources"]
