"""តេស្ត Step 1.5៖ Cache, Retry, API Key, Render Pack .zip, Usage, Admin cost (offline) — pytest test_step15.py"""
import asyncio
import io
import json
import shutil
import subprocess
import zipfile

import pytest
from fastapi.testclient import TestClient

import api_keys
import costs
import tts_engine
from main import app

client = TestClient(app)
needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ត្រូវការ FFmpeg")


def make_mp3(seconds=0.5, freq=440) -> bytes:
    return subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds}",
         "-ac", "1", "-ar", "24000", "-b:a", "48k", "-f", "mp3", "pipe:1"],
        capture_output=True, check=True,
    ).stdout


class FakeProvider:
    def __init__(self, name="standard", fail_times=0, error=None, audio=b"MP3"):
        self.name, self.calls, self.fail_times, self.error, self.audio = name, 0, fail_times, error, audio

    def is_configured(self):
        return True

    async def synthesize(self, segments, voice_key, rate, pitch, volume="+0%", **options):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise self.error
        return self.audio


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(api_keys, "DB_PATH", str(tmp_path / "data.db"))
    monkeypatch.setattr(tts_engine, "RETRY_BACKOFF_S", 0)
    monkeypatch.setattr("main.check_script_rate_limit", lambda r: None)
    for var in ("ADMIN_UIDS", "ADMIN_MODE", "DAILY_CAP_USD"):
        monkeypatch.delenv(var, raising=False)
    tts_engine.cache_clear()
    yield
    tts_engine.cache_clear()


def use_provider(monkeypatch, provider):
    monkeypatch.setattr(tts_engine, "get_provider", lambda name: provider)
    return provider


def as_user(monkeypatch, uid="user-1", token="fb-token"):
    monkeypatch.setattr(api_keys, "_verify_firebase_token", lambda t: uid if t == token else None)
    return {"Authorization": f"Bearer {token}"}


def tts(headers=None, **extra):
    return client.post("/api/tts", json={"text": "សួស្តី", "studio": False, **extra}, headers=headers or {})


# ===== Cache =====
def test_cache_hit_skips_provider(monkeypatch):
    provider = use_provider(monkeypatch, FakeProvider())
    first, second = tts(), tts()
    assert (first.headers["X-Cache"], second.headers["X-Cache"]) == ("MISS", "HIT")
    assert first.content == second.content and provider.calls == 1


@pytest.mark.parametrize("change", [{"voice": "male"}, {"rate": "+10%"}, {"text": "ជំរាបសួរ"}, {"style_prompt": "x"}])
def test_cache_key_changes_with_inputs(monkeypatch, change):
    provider = use_provider(monkeypatch, FakeProvider())
    tts()
    tts(**change)
    assert provider.calls == 2


def test_cache_key_is_sha256_of_inputs():
    key = tts_engine.cache_key("a", "standard", "female", "-5%")
    assert len(key) == 64 and key == tts_engine.cache_key("a", "standard", "female", "-5%")


def test_cache_evicts_oldest(monkeypatch):
    monkeypatch.setattr(tts_engine, "CACHE_MAX_BYTES", 10)
    tts_engine.cache_put("a", b"123456")
    tts_engine.cache_put("b", b"123456")
    assert tts_engine.cache_get("a") is None and tts_engine.cache_get("b") is not None


def test_cache_hit_costs_no_quota_and_records_savings(monkeypatch):
    use_provider(monkeypatch, FakeProvider("gemini"))
    monkeypatch.setattr("main.check_quota", lambda *a: (True, {}))
    logged = []
    monkeypatch.setattr("main.log_usage", lambda *a: logged.append(a))
    tts(engine="gemini")
    tts(engine="gemini")
    assert len(logged) == 1
    summary = costs.summary()
    assert summary["spent_usd"] > 0 and summary["saved_usd"] == summary["spent_usd"]


# ===== Retry =====
def test_transient_errors_are_retried_then_succeed(monkeypatch):
    provider = use_provider(monkeypatch, FakeProvider("voxcpm", fail_times=2, error=RuntimeError("មិនអាចភ្ជាប់ទៅ VoxCPM2 API បានទេ៖ timed out")))
    monkeypatch.setattr("main.check_quota", lambda *a: (True, {}))
    res = tts(engine="voxcpm")
    assert res.status_code == 200 and provider.calls == 3


def test_gives_up_after_two_retries_with_khmer_message(monkeypatch):
    provider = use_provider(monkeypatch, FakeProvider("voxcpm", fail_times=99, error=asyncio.TimeoutError()))
    monkeypatch.setattr("main.check_quota", lambda *a: (True, {}))
    res = tts(engine="voxcpm")
    assert res.status_code == 503 and "GPU" in res.json()["detail"] and provider.calls == 3
    assert res.headers["retry-after"]


def test_permanent_errors_are_not_retried(monkeypatch):
    provider = use_provider(monkeypatch, FakeProvider(fail_times=99, error=RuntimeError("Gemini TTS មិនបានត្រឡប់សំឡេងទេ។")))
    assert tts().status_code == 500 and provider.calls == 1


def test_backoff_is_exponential(monkeypatch):
    delays = []

    async def fake_sleep(d):
        delays.append(d)

    monkeypatch.setattr(tts_engine, "RETRY_BACKOFF_S", 1.5)
    monkeypatch.setattr(tts_engine.asyncio, "sleep", fake_sleep)
    use_provider(monkeypatch, FakeProvider(fail_times=2, error=TimeoutError()))
    assert tts().status_code == 200 and delays == [1.5, 3.0]


# ===== API Keys =====
def test_key_lifecycle(monkeypatch):
    headers = as_user(monkeypatch)
    created = client.post("/api/v1/keys", json={"name": "claude"}, headers=headers).json()
    token = created["token"]
    assert token.startswith("ktts_live_")
    listed = client.get("/api/v1/keys", headers=headers).json()["keys"]
    assert [k["id"] for k in listed] == [created["id"]] and "token" not in listed[0]
    assert token not in json.dumps(listed)

    use_provider(monkeypatch, FakeProvider())
    key_headers = {"Authorization": f"Bearer {token}"}
    assert tts(key_headers).status_code == 200
    assert client.get("/api/v1/me", headers=key_headers).json()["uid"] == "user-1"

    assert client.delete(f"/api/v1/keys/{created['id']}", headers=headers).status_code == 200
    assert tts(key_headers).status_code == 401


def test_keys_are_stored_hashed(monkeypatch):
    token = client.post("/api/v1/keys", json={}, headers=as_user(monkeypatch)).json()["token"]
    raw = open(api_keys.DB_PATH, "rb").read()
    assert token.encode() not in raw


def test_cannot_revoke_someone_elses_key(monkeypatch):
    mine = client.post("/api/v1/keys", json={}, headers=as_user(monkeypatch, "alice")).json()
    other = as_user(monkeypatch, "bob")
    assert client.delete(f"/api/v1/keys/{mine['id']}", headers=other).status_code == 404


def test_key_management_requires_login_and_key_cannot_mint_keys(monkeypatch):
    assert client.post("/api/v1/keys", json={}).status_code == 401
    token = client.post("/api/v1/keys", json={}, headers=as_user(monkeypatch)).json()["token"]
    assert client.post("/api/v1/keys", json={}, headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_key_limit_per_user(monkeypatch):
    headers = as_user(monkeypatch)
    for _ in range(api_keys.MAX_KEYS_PER_USER):
        assert client.post("/api/v1/keys", json={}, headers=headers).status_code == 200
    assert client.post("/api/v1/keys", json={}, headers=headers).status_code == 400


def test_scopes_are_enforced(monkeypatch):
    token = client.post("/api/v1/keys", json={"scopes": ["script"]}, headers=as_user(monkeypatch)).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    use_provider(monkeypatch, FakeProvider())
    assert tts(headers).status_code == 403
    assert client.post("/api/script/split", json={"text": "សួស្តី។", "mode": "fast"}, headers=headers).status_code == 200


def test_bogus_api_key_is_401():
    assert tts({"Authorization": "Bearer ktts_live_nope"}).status_code == 401


def test_key_usage_is_charged_to_key_owner(monkeypatch):
    token = client.post("/api/v1/keys", json={}, headers=as_user(monkeypatch, "owner-9")).json()["token"]
    use_provider(monkeypatch, FakeProvider("gemini"))
    seen = []
    monkeypatch.setattr("main.check_quota", lambda uid, *a: (seen.append(("check", uid)) or True, {}))
    monkeypatch.setattr("main.log_usage", lambda uid, *a: seen.append(("log", uid)))
    assert tts({"Authorization": f"Bearer {token}"}, engine="gemini", uid="someone-else").status_code == 200
    assert ("check", "owner-9") in seen and ("log", "owner-9") in seen
    assert not any(uid == "someone-else" for _, uid in seen)


def test_quota_exceeded_returns_429_for_key(monkeypatch):
    token = client.post("/api/v1/keys", json={}, headers=as_user(monkeypatch)).json()["token"]
    use_provider(monkeypatch, FakeProvider("gemini"))
    monkeypatch.setattr("main.check_quota", lambda *a: (False, {"error": "quota_5h_exceeded"}))
    assert tts({"Authorization": f"Bearer {token}"}, engine="gemini").status_code == 429


# ===== Usage + Admin cost =====
def fake_quota(monkeypatch, used=100, limit=200):
    monkeypatch.setattr(
        "main.check_quota",
        lambda *a: (True, {"plan": "free", "used_5h": used, "limit_5h": limit, "used_week": used, "limit_week": limit * 4}),
    )


def test_usage_has_percentages_and_no_money(monkeypatch):
    fake_quota(monkeypatch)
    data = client.get("/api/v1/usage").json()
    assert (data["pct_5h"], data["pct_week"]) == (50, 12)
    assert "usd" not in json.dumps(data).lower() and "$" not in json.dumps(data)


def test_admin_cost_is_admin_only(monkeypatch):
    assert client.get("/api/admin/cost").status_code == 403
    assert client.get("/api/admin/cost", headers=as_user(monkeypatch, "cust")).status_code == 403
    monkeypatch.setenv("ADMIN_UIDS", "boss")
    admin = as_user(monkeypatch, "boss", "boss-token")
    assert client.get("/api/admin/cost", headers=admin).status_code == 200
    assert client.get("/api/v1/me", headers=admin).json()["role"] == "admin"


def test_claimed_uid_cannot_make_you_admin(monkeypatch):
    monkeypatch.setenv("ADMIN_UIDS", "boss")
    res = client.get("/api/admin/cost", params={"uid": "boss"})
    assert res.status_code == 403
    use_provider(monkeypatch, FakeProvider())
    assert tts(uid="boss").status_code == 200  # ប្រើបាន ប៉ុន្តែមិនមែនជា Admin
    assert client.get("/api/admin/cost").status_code == 403


def test_customer_responses_never_contain_money(monkeypatch):
    use_provider(monkeypatch, FakeProvider("gemini"))
    fake_quota(monkeypatch)
    token = client.post("/api/v1/keys", json={}, headers=as_user(monkeypatch)).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    bodies = [
        json.dumps(client.get("/api/v1/usage", headers=headers).json()),
        json.dumps(client.get("/api/v1/me", headers=headers).json()),
        json.dumps(client.post("/api/tts/batch", json={"chunks": ["ក", "ខ"], "engine": "gemini"}, headers=headers).json()),
    ]
    for body in bodies:
        assert "usd" not in body.lower() and "cost" not in body.lower() and "$" not in body
    assert "admin/cost" not in client.get("/openapi.json").text  # មិនបង្ហាញក្នុង schema សាធារណៈ


def test_daily_cap_pauses_paid_engine_but_not_cache_or_free(monkeypatch):
    monkeypatch.setenv("ADMIN_UIDS", "boss")
    admin = as_user(monkeypatch, "boss", "boss-token")
    use_provider(monkeypatch, FakeProvider("gemini"))
    monkeypatch.setattr("main.check_quota", lambda *a: (True, {}))
    assert tts(engine="gemini", text="cached line").status_code == 200

    res = client.put("/api/admin/cost/cap", json={"daily_cap_usd": 0.0001}, headers=admin)
    assert res.status_code == 200 and res.json()["cap_reached"] is True

    blocked = tts(engine="gemini", text="new line")
    assert blocked.status_code == 503 and "$" not in blocked.text and "usd" not in blocked.text.lower()
    assert tts(engine="gemini", text="cached line").status_code == 200  # cache មិនចំណាយ
    use_provider(monkeypatch, FakeProvider("standard"))
    assert tts(engine="standard", text="free").status_code == 200  # ម៉ាស៊ីនឥតគិតថ្លៃមិនត្រូវផ្អាក

    client.put("/api/admin/cost/cap", json={"daily_cap_usd": 0}, headers=admin)
    use_provider(monkeypatch, FakeProvider("gemini"))
    assert tts(engine="gemini", text="new line").status_code == 200


def test_master_keys_are_masked(monkeypatch):
    monkeypatch.setenv("ADMIN_UIDS", "boss")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSySECRETSECRET1234")
    body = client.get("/api/admin/cost", headers=as_user(monkeypatch, "boss", "boss-token")).text
    assert "1234" in body and "SECRETSECRET" not in body


# ===== Render Pack =====
@needs_ffmpeg
def test_render_pack_zip_layout_and_manifest(monkeypatch):
    use_provider(monkeypatch, FakeProvider(audio=make_mp3(0.6)))
    token = client.post("/api/v1/keys", json={}, headers=as_user(monkeypatch)).json()["token"]
    res = client.post(
        "/api/v1/render-pack", json={"chunks": ["សួស្តី។", "ជំរាបសួរ។"], "studio": False},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200 and res.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(res.content))
    assert sorted(z.namelist()) == ["chunks/01.mp3", "chunks/02.mp3", "full_voiceover.mp3", "manifest.json", "subtitles.srt"]
    manifest = json.loads(z.read("manifest.json"))
    assert manifest["chunk_count"] == 2 and "usd" not in json.dumps(manifest).lower()
    first, second = manifest["chunks"]
    assert 550 <= first["file_duration_ms"] <= 700
    assert first["start_ms"] == 0 and second["start_ms"] >= first["end_ms"] + tts_engine.CHUNK_GAP_MS - 1
    assert manifest["total_duration_ms"] == second["end_ms"]
    assert "00:00:00,000 -->" in z.read("subtitles.srt").decode()


@needs_ffmpeg
def test_render_pack_script_is_split_and_second_run_is_cached(monkeypatch):
    provider = use_provider(monkeypatch, FakeProvider(audio=make_mp3(0.3)))
    body = {"script": "មួយ។ ពីរ។ បី។", "max_chars": 50, "studio": False}
    first = client.post("/api/v1/render-pack", json=body)
    calls = provider.calls
    assert first.status_code == 200 and calls >= 1
    second = client.post("/api/v1/render-pack", json=body)
    assert second.status_code == 200 and provider.calls == calls  # គ្មានការហៅ upstream ម្តងទៀត
    assert json.loads(zipfile.ZipFile(io.BytesIO(second.content)).read("manifest.json"))["cached_chunks"] >= 1


def test_render_pack_requires_exactly_one_input():
    assert client.post("/api/v1/render-pack", json={}).status_code == 400
    assert client.post("/api/v1/render-pack", json={"chunks": ["ក"], "script": "ខ"}).status_code == 400


@needs_ffmpeg
def test_batch_zip_packages_uploaded_clips():
    mp3 = make_mp3(0.4)
    res = client.post(
        "/api/tts/batch/zip",
        files=[("files", ("a.mp3", mp3, "audio/mpeg")), ("files", ("b.mp3", mp3, "audio/mpeg"))],
        data={"texts": json.dumps(["មួយ", "ពីរ"])},
    )
    assert res.status_code == 200
    assert "full_voiceover.mp3" in zipfile.ZipFile(io.BytesIO(res.content)).namelist()


def test_batch_zip_rejects_mismatched_texts():
    res = client.post(
        "/api/tts/batch/zip", files=[("files", ("a.mp3", b"x", "audio/mpeg"))], data={"texts": json.dumps(["a", "b"])}
    )
    assert res.status_code == 400


# ===== OpenAPI =====
def test_openapi_is_discoverable_for_agents():
    spec = client.get("/openapi.json").json()
    assert spec["openapi"].startswith("3.1")
    assert spec["servers"][0]["url"].startswith("https://")
    for path in ("/api/v1/render-pack", "/api/tts/batch/zip", "/api/tts/batch", "/api/script/split", "/api/tts", "/api/v1/usage"):
        assert path in spec["paths"], path
    assert "ApiKeyBearer" in spec["components"]["securitySchemes"]
    op = spec["paths"]["/api/v1/render-pack"]["post"]
    assert op["operationId"] == "renderPack" and "application/zip" in op["responses"]["200"]["content"]
