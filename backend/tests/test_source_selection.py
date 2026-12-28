from datetime import datetime, timedelta
from types import SimpleNamespace

from app.repositories import access


def test_candidate_must_follow_current_baseline(monkeypatch):
    now = datetime.now()
    baseline = SimpleNamespace(created_at=now)
    old = SimpleNamespace(created_at=now - timedelta(seconds=1))
    new = SimpleNamespace(created_at=now + timedelta(seconds=1))
    monkeypatch.setattr(access, "latest_source", lambda *_args: old)
    assert access.current_suggestion(None, None, baseline) is None
    monkeypatch.setattr(access, "latest_source", lambda *_args: new)
    assert access.current_suggestion(None, None, baseline) is new
    monkeypatch.setattr(access, "latest_source", lambda *_args: None)
    assert access.current_suggestion(None, None, baseline) is None
