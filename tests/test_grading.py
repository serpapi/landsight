import httpx
import pytest

from landsight import grade, pipeline, store
from landsight.grade import CantGrade, check
from landsight.merge import merge
from landsight.sources import listing

DOWN = {"provider": "ollama", "ollama_url": "http://127.0.0.1:9", "ollama_model": "qwen3"}


@pytest.fixture
def sid(fresh_store, monkeypatch):
    monkeypatch.setattr(pipeline, "llm_settings", lambda: DOWN)
    store.save_profile(cv_text="Backend engineer, Go.")
    sid = store.new_search("engineer", "Austin", "us")
    store.save_jobs(sid, merge([listing(source="indeed", title=f"Engineer {n}", company=f"Co {n}", location="Austin, TX", description="Go.") for n in "abcde"]))
    return sid


def test_grading_with_no_model_answering_stops_before_it_starts(sid):
    with pytest.raises(CantGrade, match="No Ollama answering at http://127.0.0.1:9"):
        pipeline.grade_search(sid, fetch_text=False)


def test_a_model_that_goes_away_stops_the_run_with_one_reason(sid, monkeypatch):
    monkeypatch.setattr(pipeline, "readiness", lambda s: (True, None))
    monkeypatch.setattr(pipeline.Grader, "grade", lambda *a: (_ for _ in ()).throw(httpx.ConnectError("refused")))
    with pytest.raises(CantGrade, match="No Ollama answering"):
        pipeline.grade_search(sid, fetch_text=False)


def test_the_connection_test_sends_a_real_request_and_says_what_failed(monkeypatch):
    assert check(DOWN) == (False, "No Ollama answering at http://127.0.0.1:9. Start it, or point the URL at one.")
    monkeypatch.setattr(grade, "readiness", lambda s: (True, None))
    missing = httpx.Response(404, json={"error": 'model "qwen3" not found, try pulling it first'}, request=httpx.Request("POST", "http://x"))
    monkeypatch.setattr(grade.httpx, "post", lambda *a, **k: missing)
    assert check(DOWN) == (False, 'Ollama at http://127.0.0.1:9 answered 404: model "qwen3" not found, try pulling it first.')
    ok = httpx.Response(200, json={"message": {"content": '{"ok": true}'}}, request=httpx.Request("POST", "http://x"))
    monkeypatch.setattr(grade.httpx, "post", lambda *a, **k: ok)
    assert check(DOWN)[0] is True


def test_the_model_test_tries_what_grading_will_use(monkeypatch):
    from landsight import app
    tried = []
    monkeypatch.setattr(app, "check", lambda s: tried.append(s) or (True, "ok"))
    monkeypatch.setattr(app, "config", lambda: {"ollama_model": "saved"})
    monkeypatch.setenv("OLLAMA_HOST", "127.0.0.1:9")
    app.test_llm({"llm_provider": "ollama", "ollama_url": "http://typed:1", "anthropic_key": " "})
    assert (tried[0]["provider"], tried[0]["ollama_url"], tried[0]["ollama_model"]) == ("ollama", "http://127.0.0.1:9", "saved")


def test_a_capped_grading_run_takes_the_best_and_says_how_many_wait(sid, monkeypatch):
    monkeypatch.setattr(pipeline, "readiness", lambda s: (True, None))
    monkeypatch.setattr(pipeline.Grader, "grade", lambda *a: {"fit": 5.0, "thin": False})
    g = pipeline.grade_search(sid, fetch_text=False, limit=2)
    assert (g["graded"], g["left"]) == (2, 3)
