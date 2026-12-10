"""កំណត់ចំនួនសំណើក្នុងមួយម៉ោង ដើម្បីកុំឱ្យអ្នកក្រៅប្រើ GEMINI_API_KEY អស់។
ផ្ទុកក្នុង RAM (រាប់ឡើងវិញពេល Server restart ឬដាស់ពី Sleep)។
មិនពឹងលើ uid ព្រោះ Frontend ផ្ញើវាមក ដោយ Backend មិនបានផ្ទៀងផ្ទាត់។
"""
import math
import os
import threading
import time
from collections import deque
from typing import Deque, Dict

from fastapi import HTTPException, Request

WINDOW_S = 3600
PER_IP_LIMIT = 10
# ពិដានរួម៖ ការពារករណីក្លែង IP (X-Forwarded-For) ឬប្រើ IP ច្រើន
GLOBAL_LIMIT = 60

_LOOPBACK = {"127.0.0.1", "::1"}
_LOCAL_HOSTNAMES = {"127.0.0.1", "localhost", "::1"}

_lock = threading.Lock()
_by_ip: Dict[str, Deque[float]] = {}
_all: Deque[float] = deque()


def is_local(request: Request) -> bool:
    """ម៉ាស៊ីនផ្ទាល់ពិតប្រាកដ៖ មិននៅលើ Render, ភ្ជាប់ពី loopback ហើយមិនឆ្លងកាត់ proxy/tunnel"""
    return (
        not os.getenv("RENDER")  # Render កំណត់ RENDER=true ដោយស្វ័យប្រវត្តិ
        and request.client is not None
        and request.client.host in _LOOPBACK
        and "x-forwarded-for" not in request.headers
        and request.url.hostname in _LOCAL_HOSTNAMES
    )


def _client_ip(request: Request) -> str:
    # នៅលើ Render អាសយដ្ឋានពិតស្ថិតក្នុង X-Forwarded-For (request.client ជា proxy)
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


def _expire(hits: Deque[float], now: float) -> None:
    while hits and now - hits[0] >= WINDOW_S:
        hits.popleft()


def check_script_rate_limit(request: Request) -> None:
    """រាប់សំណើនេះ ឬ raise 429 បើលើសកំណត់"""
    if is_local(request):
        return

    ip = _client_ip(request)
    now = time.monotonic()
    with _lock:
        _expire(_all, now)
        # លុប IP ចាស់ៗ ដើម្បីកុំឱ្យ RAM កើនឡើង
        for key in list(_by_ip):
            _expire(_by_ip[key], now)
            if not _by_ip[key]:
                del _by_ip[key]

        mine = _by_ip.get(ip, deque())
        if len(mine) >= PER_IP_LIMIT:
            oldest, reason = mine[0], f"អ្នកបានរៀបចំស្គ្រីបគ្រប់ {PER_IP_LIMIT} ដងក្នុងមួយម៉ោងហើយ។"
        elif len(_all) >= GLOBAL_LIMIT:
            oldest, reason = _all[0], "Server កំពុងមានអ្នកប្រើច្រើន។"
        else:
            mine.append(now)
            _by_ip[ip] = mine
            _all.append(now)
            return

    wait_s = max(1, math.ceil(WINDOW_S - (now - oldest)))
    raise HTTPException(
        status_code=429,
        detail=f"{reason} សូមព្យាយាមម្តងទៀតក្នុងរយៈពេល {math.ceil(wait_s / 60)} នាទី។",
        headers={"Retry-After": str(wait_s)},
    )
