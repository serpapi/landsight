import pytest

from landsight import pipeline, store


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
