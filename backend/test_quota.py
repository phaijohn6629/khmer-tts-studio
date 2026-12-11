"""តេស្ត cache កូតា និងការប្តូរទៅ SQLite ពេល Firestore មានបញ្ហា (មិនប្រើបណ្តាញ)"""
import logging

import pytest

import quota


@pytest.fixture(autouse=True)
def fresh_state(tmp_path, monkeypatch):
    monkeypatch.setattr(quota, "LOCAL_DB_PATH", str(tmp_path / "quota.db"))
    monkeypatch.setattr(quota, "_cache", {})
    monkeypatch.setattr(quota, "_offline", False)
    monkeypatch.setattr(quota, "_offline_until", 0.0)


class Clock:
    def __init__(self, monkeypatch):
        self.now = 1000.0
        monkeypatch.setattr(quota.time, "monotonic", lambda: self.now)


def fake_firestore(monkeypatch, used=100, plan="free"):
    calls = []

    def read(uid):
        calls.append(uid)
        return {"plan": plan, "used_5h": used, "used_week": used, "source": "firestore"}

    monkeypatch.setattr(quota, "_firestore_usage", read)
    return calls


def broken_firestore(monkeypatch):
    calls = []

    def fail(*args):
        calls.append(args)
        raise RuntimeError("429 Quota exceeded.")

    monkeypatch.setattr(quota, "_firestore_usage", fail)
    monkeypatch.setattr(quota, "get_db", fail)
    return calls


def test_reads_are_cached_for_ttl(monkeypatch):
    clock = Clock(monkeypatch)
    calls = fake_firestore(monkeypatch)
    for _ in range(5):
        quota.check_quota("u1", "gemini", 0)
    assert len(calls) == 1

    clock.now += quota.CACHE_TTL + 1
    quota.check_quota("u1", "gemini", 0)
    assert len(calls) == 2


def test_limit_is_enforced_when_firestore_works(monkeypatch):
    fake_firestore(monkeypatch, used=2400)
    allowed, info = quota.check_quota("u1", "gemini", 1)
    assert not allowed
    assert info["error"] == "quota_5h_exceeded"


def test_logged_usage_updates_cache(monkeypatch):
    fake_firestore(monkeypatch, used=2300)
    monkeypatch.setattr(quota, "get_db", lambda: (_ for _ in ()).throw(RuntimeError("offline")))
    assert quota.check_quota("u1", "gemini", 50)[0]
    quota.log_usage("u1", "gemini", 50)
    assert not quota.check_quota("u1", "gemini", 100)[0]


def test_429_falls_back_to_local_tracking(monkeypatch):
    broken_firestore(monkeypatch)
    quota.log_usage("u1", "gemini", 300)
    allowed, info = quota.check_quota("u1", "gemini", 0)
    assert allowed
    assert info["source"] == "local"
    assert (info["used_5h"], info["used_week"]) == (300, 300)
    assert "quota_unavailable" not in info


def test_local_fallback_never_blocks(monkeypatch):
    broken_firestore(monkeypatch)
    quota.log_usage("u1", "gemini", 50000)
    assert quota.check_quota("u1", "gemini", 5000)[0]


def test_offline_cooldown_and_single_warning(monkeypatch, caplog):
    clock = Clock(monkeypatch)
    calls = broken_firestore(monkeypatch)
    with caplog.at_level(logging.WARNING, logger="quota"):
        for uid in ("a", "b", "c"):
            quota.check_quota(uid, "gemini", 0)
            quota.log_usage(uid, "gemini", 10)
        assert len(calls) == 1

        clock.now += quota.OFFLINE_COOLDOWN + 1
        quota.check_quota("a", "gemini", 0)
        assert len(calls) == 2
    assert len(caplog.records) == 1


def test_free_engine_skips_quota(monkeypatch):
    calls = broken_firestore(monkeypatch)
    assert quota.check_quota("u1", "standard", 10) == (True, {"engine": "standard", "unlimited": True})
    quota.log_usage("u1", "standard", 10)
    assert not calls
