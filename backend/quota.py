import json
import logging
import os
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from typing import Tuple, Dict, Any

import firebase_admin
from firebase_admin import credentials, firestore
from google.cloud.firestore_v1.base_query import FieldFilter

# កំណត់កូតាតាមកម្រិតគណនី (គិតជាតួអក្សរ: ~800 តួអក្សរ ≈ 1 នាទីសំឡេងខ្មែរ)
PLANS = {
    "free": {
        "limit_5h": 2400,      # ~3 នាទី / 5 ម៉ោង
        "limit_week": 8000,    # ~10 នាទី / សប្តាហ៍
    },
    "pro": {
        "limit_5h": 12000,     # ~15 នាទី / 5 ម៉ោង
        "limit_week": 48000,   # ~60 នាទី / សប្តាហ៍
    },
    "admin": {
        "limit_5h": None,      # គ្មានកំណត់
        "limit_week": None,
    },
}

# ម៉ាស៊ីនដែលត្រូវគិតកូតា (edge មិនគិតកូតាទេ)
PAID_ENGINES = {"gemini", "google"}

CACHE_TTL = 60            # វិនាទី៖ ទុកលទ្ធផលកូតាក្នុង memory
OFFLINE_COOLDOWN = 60     # វិនាទី៖ ពេល Firestore មានបញ្ហា កុំហៅវាម្តងទៀតភ្លាម
FIRESTORE_TIMEOUT = 5     # វិនាទី
LOCAL_DB_PATH = os.getenv(
    "LOCAL_QUOTA_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "local_quota.db")
)

_db = None
_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}  # uid -> (ផុតកំណត់, ការប្រើប្រាស់)
_cache_lock = threading.Lock()
_offline_until = 0.0
_offline = False
logger = logging.getLogger("quota")


def get_db():
    """ភ្ជាប់ Firebase Admin SDK (ប្រើបានទាំងលើ MacBook និង Render)"""
    global _db
    if _db is not None:
        return _db

    if not firebase_admin._apps:
        cred_json = os.getenv("FIREBASE_CREDENTIALS_JSON")
        cred_path = os.getenv("FIREBASE_CREDENTIALS_PATH", "serviceAccountKey.json")

        if cred_json:
            cred = credentials.Certificate(json.loads(cred_json))
        else:
            cred = credentials.Certificate(cred_path)

        firebase_admin.initialize_app(cred)

    _db = firestore.client()
    return _db


def _as_utc(value):
    """បំប្លែង timestamp ពី Firestore ឱ្យមាន timezone UTC (មិនមែន datetime → None)"""
    if not isinstance(value, datetime):
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


# ===== ស្ថានភាព Firestore =====
def _firestore_available() -> bool:
    return time.monotonic() >= _offline_until


def _mark_offline(error: Exception) -> None:
    """ប្តូរទៅកត់ត្រាក្នុងម៉ាស៊ីន (log តែម្តងពេលចាប់ផ្តើមមានបញ្ហា)"""
    global _offline, _offline_until
    _offline_until = time.monotonic() + OFFLINE_COOLDOWN
    if not _offline:
        _offline = True
        reason = (str(error).splitlines() or [""])[0][:120]
        logger.warning(
            "Firestore មិនអាចប្រើបាន (%s: %s) — ប្រើកូតាក្នុងម៉ាស៊ីនជំនួស",
            type(error).__name__, reason,
        )


def _mark_online() -> None:
    global _offline
    if _offline:
        _offline = False
        logger.info("Firestore ប្រើបានវិញហើយ")


# ===== កត់ត្រាក្នុងម៉ាស៊ីន (SQLite) =====
def _local_connect() -> sqlite3.Connection:
    conn = sqlite3.connect(LOCAL_DB_PATH, timeout=5)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS usage "
        "(uid TEXT, engine TEXT, char_count INTEGER, created_at REAL)"
    )
    return conn


def _local_log(uid: str, engine: str, char_count: int) -> None:
    try:
        now = time.time()
        with closing(_local_connect()) as conn, conn:
            conn.execute("DELETE FROM usage WHERE created_at < ?", (now - 7 * 86400,))
            conn.execute("INSERT INTO usage VALUES (?, ?, ?, ?)", (uid, engine, char_count, now))
    except sqlite3.Error as e:
        logger.warning("កត់ត្រាកូតាក្នុងម៉ាស៊ីនបរាជ័យ: %s", e)


def _local_usage(uid: str) -> Tuple[int, int]:
    """ត្រឡប់ (ប្រើក្នុង 5 ម៉ោង, ប្រើក្នុង 7 ថ្ងៃ)"""
    try:
        now = time.time()
        with closing(_local_connect()) as conn, conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(CASE WHEN created_at >= ? THEN char_count END), 0), "
                "COALESCE(SUM(char_count), 0) FROM usage WHERE uid = ? AND created_at >= ?",
                (now - 5 * 3600, uid, now - 7 * 86400),
            ).fetchone()
        return row[0], row[1]
    except sqlite3.Error as e:
        logger.warning("អានកូតាក្នុងម៉ាស៊ីនបរាជ័យ: %s", e)
        return 0, 0


# ===== អានការប្រើប្រាស់ =====
def _firestore_usage(uid: str) -> Dict[str, Any]:
    """ទាញកម្រិតគណនី និងការប្រើប្រាស់ពី Firestore (raise បើមានបញ្ហា)"""
    db = get_db()
    # retry=None៖ បើ 429 ឬដាច់បណ្តាញ បរាជ័យភ្លាម ដើម្បីកុំឱ្យអ្នកប្រើរង់ចាំ
    doc = db.collection("tts_users").document(uid).get(retry=None, timeout=FIRESTORE_TIMEOUT)
    plan = (doc.to_dict() or {}).get("plan", "free") if doc.exists else "free"
    plan = plan if plan in PLANS else "free"
    usage = {"plan": plan, "used_5h": 0, "used_week": 0, "source": "firestore"}
    if PLANS[plan]["limit_5h"] is None:
        return usage

    now = datetime.now(timezone.utc)
    since_5h = now - timedelta(hours=5)

    # ទាញទិន្នន័យ 7 ថ្ងៃចុងក្រោយតែ 1 Query ដើម្បីសន្សំ Firestore Reads
    docs = (
        db.collection("tts_usage")
        .where(filter=FieldFilter("uid", "==", uid))
        .where(filter=FieldFilter("created_at", ">=", now - timedelta(days=7)))
        .stream(retry=None, timeout=FIRESTORE_TIMEOUT)
    )

    for item in docs:
        data = item.to_dict()
        chars = data.get("char_count", 0)
        chars = chars if isinstance(chars, (int, float)) else 0
        created_at = _as_utc(data.get("created_at"))

        usage["used_week"] += chars
        if created_at and created_at >= since_5h:
            usage["used_5h"] += chars

    return usage


def _read_usage(uid: str) -> Dict[str, Any]:
    """អានពី cache → Firestore → SQLite ក្នុងម៉ាស៊ីន"""
    with _cache_lock:
        cached = _cache.get(uid)
        if cached and cached[0] > time.monotonic():
            return dict(cached[1])

    usage = None
    if _firestore_available():
        try:
            usage = _firestore_usage(uid)
            _mark_online()
        except Exception as e:
            _mark_offline(e)
    if usage is None:
        used_5h, used_week = _local_usage(uid)
        usage = {"plan": "free", "used_5h": used_5h, "used_week": used_week, "source": "local"}

    with _cache_lock:
        _cache[uid] = (time.monotonic() + CACHE_TTL, usage)
    return dict(usage)


def check_quota(uid: str, engine: str, char_count: int) -> Tuple[bool, Dict[str, Any]]:
    """
    ពិនិត្យកូតាមុនពេលហៅ Gemini API
    ត្រឡប់ (True/False, ព័ត៌មានលម្អិតនៃកូតា)

    មិនដែល raise: បើ Firestore មានបញ្ហា (credentials, 429, បណ្តាញ)
    នឹងរាប់ក្នុងម៉ាស៊ីន ហើយអនុញ្ញាតបន្តជានិច្ច (source = "local")
    """
    if engine not in PAID_ENGINES:
        return True, {"engine": engine, "unlimited": True}

    usage = _read_usage(uid)
    plan_name = usage["plan"]
    limits = PLANS[plan_name]

    if limits["limit_5h"] is None or limits["limit_week"] is None:
        return True, {"plan": plan_name, "unlimited": True}

    info = {
        "plan": plan_name,
        "used_5h": usage["used_5h"],
        "limit_5h": limits["limit_5h"],
        "used_week": usage["used_week"],
        "limit_week": limits["limit_week"],
    }

    # ពេលប្រើទិន្នន័យក្នុងម៉ាស៊ីន មិនដឹងកម្រិតគណនីពិត ដូច្នេះមិនរារាំងការបង្កើតសំឡេង
    if usage["source"] == "local":
        return True, {**info, "source": "local"}

    if usage["used_5h"] + char_count > limits["limit_5h"]:
        return False, {
            **info,
            "error": "quota_5h_exceeded",
            "message": "អស់កូតារង្វង់ 5 ម៉ោងហើយ សូមរង់ចាំបន្តិច ឬប្រើម៉ាស៊ីនស្តង់ដារ (Edge) សិន។",
        }

    if usage["used_week"] + char_count > limits["limit_week"]:
        return False, {
            **info,
            "error": "quota_week_exceeded",
            "message": "អស់កូតាប្រចាំសប្តាហ៍ហើយ សូមរង់ចាំសប្តាហ៍ថ្មី ឬដំឡើងកញ្ចប់គណនី។",
        }

    return True, info


def log_usage(uid: str, engine: str, char_count: int) -> None:
    """កត់ត្រាការប្រើប្រាស់បន្ទាប់ពី Generate សំឡេងជោគជ័យ (បរាជ័យមិនបំបែកសំឡេង)"""
    if engine not in PAID_ENGINES:
        return

    # កត់ក្នុងម៉ាស៊ីនជានិច្ច ដើម្បីមានទិន្នន័យពេល Firestore ដាច់
    _local_log(uid, engine, char_count)

    # បូកចូល cache ដើម្បីឱ្យកូតាថ្មីភ្លាម ដោយមិនបាច់អាន Firestore ម្តងទៀត
    with _cache_lock:
        cached = _cache.get(uid)
        if cached:
            cached[1]["used_5h"] += char_count
            cached[1]["used_week"] += char_count

    if not _firestore_available():
        return
    try:
        get_db().collection("tts_usage").add(
            {
                "uid": uid,
                "engine": engine,
                "char_count": char_count,
                "created_at": datetime.now(timezone.utc),
            },
            retry=None,
            timeout=FIRESTORE_TIMEOUT,
        )
        _mark_online()
    except Exception as e:
        _mark_offline(e)
