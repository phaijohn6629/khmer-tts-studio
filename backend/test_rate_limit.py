"""តេស្តការកំណត់ចំនួនសំណើ (offline) — រត់ដោយ: python test_rate_limit.py ឬ pytest test_rate_limit.py"""
import os

from fastapi import HTTPException, Request

import rate_limit
from rate_limit import GLOBAL_LIMIT, PER_IP_LIMIT, WINDOW_S, check_script_rate_limit


def _request(client="203.0.113.5", host="khmer-tts-studio.onrender.com", forwarded=None) -> Request:
    headers = [(b"host", host.encode())]
    if forwarded:
        headers.append((b"x-forwarded-for", forwarded.encode()))
    return Request({
        "type": "http", "method": "POST", "scheme": "http", "path": "/api/script/prepare",
        "query_string": b"", "headers": headers, "client": (client, 5000), "server": ("server", 80),
    })


def _reset():
    rate_limit._by_ip.clear()
    rate_limit._all.clear()
    os.environ.pop("RENDER", None)


def _allowed(request: Request) -> bool:
    try:
        check_script_rate_limit(request)
        return True
    except HTTPException as e:
        assert e.status_code == 429 and int(e.headers["Retry-After"]) > 0
        return False


def test_per_ip_limit():
    _reset()
    assert all(_allowed(_request()) for _ in range(PER_IP_LIMIT))
    assert not _allowed(_request())
    assert _allowed(_request(client="203.0.113.6"))


def test_forwarded_ip_is_used_behind_proxy():
    _reset()
    for _ in range(PER_IP_LIMIT):
        assert _allowed(_request(client="10.0.0.1", forwarded="198.51.100.1, 10.0.0.1"))
    assert not _allowed(_request(client="10.0.0.1", forwarded="198.51.100.1"))
    assert _allowed(_request(client="10.0.0.1", forwarded="198.51.100.2"))


def test_global_cap_stops_spoofed_ips():
    _reset()
    results = [_allowed(_request(forwarded=f"198.51.100.{i}")) for i in range(GLOBAL_LIMIT + 5)]
    assert results.count(True) == GLOBAL_LIMIT


def test_limit_resets_after_window():
    _reset()
    real = rate_limit.time.monotonic
    try:
        rate_limit.time.monotonic = lambda: 1000.0
        for _ in range(PER_IP_LIMIT):
            assert _allowed(_request())
        assert not _allowed(_request())
        rate_limit.time.monotonic = lambda: 1000.0 + WINDOW_S
        assert _allowed(_request())
    finally:
        rate_limit.time.monotonic = real


def test_localhost_is_unlimited():
    _reset()
    for host in ("127.0.0.1:8000", "localhost:8000"):
        assert all(_allowed(_request("127.0.0.1", host)) for _ in range(GLOBAL_LIMIT + 5))


def test_localhost_cannot_be_faked():
    fakes = [
        _request(host="localhost:8000"),  # Host ក្លែង ពី IP ខាងក្រៅ
        _request("127.0.0.1", "localhost", forwarded="127.0.0.1"),  # ឆ្លងកាត់ proxy
        _request("127.0.0.1", "abc.trycloudflare.com"),  # tunnel
    ]
    for fake in fakes:
        _reset()
        assert not rate_limit.is_local(fake)
    _reset()
    os.environ["RENDER"] = "true"
    try:
        assert not rate_limit.is_local(_request("127.0.0.1", "localhost"))
    finally:
        del os.environ["RENDER"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("✅", name)
