import pytest

from landsight import pipeline, store
from landsight.sources import listing


@pytest.fixture
def fresh_store(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB", tmp_path / "t.db")
    monkeypatch.setattr(store, "HOME", tmp_path)
    monkeypatch.setattr(store, "_db", None)
    monkeypatch.setattr(pipeline, "api", lambda: type("A", (), {"calls": 0, "cached": 0, "board_age": 0})())
    monkeypatch.setattr(pipeline.enrich, "employer_board", lambda j: {"status": "none"})
    monkeypatch.setattr(pipeline.enrich, "full_text", lambda *a, **k: None)
    monkeypatch.setattr(pipeline.enrich, "company", lambda *a, **k: None)
    yield
    store._db = None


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
