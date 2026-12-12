"""ការប៉ាន់ស្មានចំណាយ USD (សម្រាប់ Admin ប៉ុណ្ណោះ) និងពិដានចំណាយប្រចាំថ្ងៃ។

- តម្លៃជា USD ក្នុង 1,000 តួអក្សរ — ប៉ាន់ស្មាន កំណត់បានតាម .env (GEMINI_USD_PER_1K_CHARS ។ល។)
- ម៉ាស៊ីនដែលតម្លៃ > 0 ត្រូវបានចាត់ទុកជា "paid upstream" ហើយត្រូវផ្អាកពេលចំណាយថ្ងៃនេះដល់ពិដាន។
- ទិន្នន័យនេះមិនត្រូវចេញទៅ Customer API ឬ UI ជាដាច់ខាត (មើល main.py: /api/admin/cost តែមួយគត់)។
"""
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import api_keys

DEFAULT_PRICE_PER_1K = {
    "gemini": 0.02,
    "google": 0.016,   # Neural2/WaveNet ≈ $16 / 1M តួអក្សរ
    "voxcpm": 0.002,   # ប៉ាន់ស្មានថ្លៃ GPU (Modal/Colab) — កែតាមការពិត
    "standard": 0.0,
}
_ENV_NAMES = {
    "gemini": "GEMINI_USD_PER_1K_CHARS",
    "google": "GOOGLE_USD_PER_1K_CHARS",
    "voxcpm": "VOXCPM_USD_PER_1K_CHARS",
}


def price_per_1k(engine: str) -> float:
    raw = os.getenv(_ENV_NAMES.get(engine, ""), "")
    try:
        return max(0.0, float(raw)) if raw.strip() else DEFAULT_PRICE_PER_1K.get(engine, 0.0)
    except ValueError:
        return DEFAULT_PRICE_PER_1K.get(engine, 0.0)


def is_paid_upstream(engine: str) -> bool:
    return price_per_1k(engine) > 0


def estimate_usd(engine: str, chars: int) -> float:
    return price_per_1k(engine) * chars / 1000.0


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(api_keys.DB_PATH, timeout=5)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS cost_ledger "
        "(day TEXT, kind TEXT, engine TEXT, chars INTEGER, usd REAL, created_at REAL)"
    )
    conn.execute("CREATE TABLE IF NOT EXISTS admin_settings (key TEXT PRIMARY KEY, value TEXT)")
    return conn


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def record(kind: str, engine: str, chars: int) -> None:
    """kind = "spend" (ហៅ upstream ពិត) | "saved" (cache hit — សន្សំបាន)"""
    usd = estimate_usd(engine, chars)
    if usd <= 0:
        return
    with closing(_connect()) as conn, conn:
        conn.execute(
            "INSERT INTO cost_ledger VALUES (?,?,?,?,?,?)", (_today(), kind, engine, chars, usd, time.time())
        )


def get_daily_cap() -> Optional[float]:
    """ពិដាន USD/ថ្ងៃ (None = គ្មាន)។ តម្លៃដែល Admin កំណត់ក្នុង UI មុន .env DAILY_CAP_USD"""
    with closing(_connect()) as conn:
        row = conn.execute("SELECT value FROM admin_settings WHERE key = 'daily_cap_usd'").fetchone()
    raw = row[0] if row else os.getenv("DAILY_CAP_USD", "")
    try:
        value = float(raw) if str(raw).strip() else 0.0
    except ValueError:
        return None
    return value if value > 0 else None


def set_daily_cap(value: Optional[float]) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            "INSERT INTO admin_settings VALUES ('daily_cap_usd', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (str(value or 0),),
        )


def spent_today() -> float:
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(usd), 0) FROM cost_ledger WHERE day = ? AND kind = 'spend'", (_today(),)
        ).fetchone()
    return float(row[0])


def cap_reached() -> bool:
    cap = get_daily_cap()
    return cap is not None and spent_today() >= cap


def summary() -> Dict[str, Any]:
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT kind, engine, COALESCE(SUM(usd),0), COALESCE(SUM(chars),0) FROM cost_ledger "
            "WHERE day = ? GROUP BY kind, engine",
            (_today(),),
        ).fetchall()
    by_engine: Dict[str, Dict[str, float]] = {}
    for kind, engine, usd, chars in rows:
        entry = by_engine.setdefault(engine, {"spent_usd": 0.0, "saved_usd": 0.0, "chars": 0})
        entry["spent_usd" if kind == "spend" else "saved_usd"] += usd
        if kind == "spend":
            entry["chars"] += chars
    spent = sum(e["spent_usd"] for e in by_engine.values())
    cap = get_daily_cap()
    return {
        "day": _today(),
        "spent_usd": round(spent, 4),
        "saved_usd": round(sum(e["saved_usd"] for e in by_engine.values()), 4),
        "daily_cap_usd": cap,
        "cap_reached": cap is not None and spent >= cap,
        "by_engine": {k: {**v, "spent_usd": round(v["spent_usd"], 4), "saved_usd": round(v["saved_usd"], 4)}
                      for k, v in by_engine.items()},
        "prices_per_1k_chars_usd": {e: price_per_1k(e) for e in DEFAULT_PRICE_PER_1K},
    }


def _mask(value: str) -> str:
    return "—" if not value else (f"••••{value[-4:]}" if len(value) > 8 else "••••")


def master_keys_status() -> Dict[str, Any]:
    """ស្ថានភាព Master Key (បង្ហាញតែ 4 តួចុង) — កែក្នុង backend/.env មិនមែនតាម UI"""
    return {
        "gemini": {"configured": bool(os.getenv("GEMINI_API_KEY")), "masked": _mask(os.getenv("GEMINI_API_KEY", ""))},
        "google": {"configured": bool(os.getenv("GOOGLE_TTS_API_KEY")), "masked": _mask(os.getenv("GOOGLE_TTS_API_KEY", ""))},
        "modal": {
            "configured": bool(os.getenv("VOXCPM_API_URL")),
            "masked": _mask(os.getenv("VOXCPM_API_KEY", "")),
            "url_host": (os.getenv("VOXCPM_API_URL") or "").split("//")[-1].split("/")[0] or "—",
        },
    }
