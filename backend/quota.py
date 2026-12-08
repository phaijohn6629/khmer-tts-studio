import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Tuple, Dict, Any

import firebase_admin
from firebase_admin import credentials, firestore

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

_db = None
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


def get_user_plan(uid: str) -> str:
    """ទាញកម្រិតគណនីពី tts_users/{uid} (បើមិនទាន់មាន ដាក់ជា free)"""
    try:
        doc = get_db().collection("tts_users").document(uid).get()
        if doc.exists:
            plan = (doc.to_dict() or {}).get("plan", "free")
            return plan if plan in PLANS else "free"
    except Exception as e:
        logger.warning("get_user_plan បរាជ័យ (%s): %s", uid, e)
    return "free"


def _as_utc(value):
    """បំប្លែង timestamp ពី Firestore ឱ្យមាន timezone UTC (មិនមែន datetime → None)"""
    if not isinstance(value, datetime):
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _check_quota(uid: str, engine: str, char_count: int) -> Tuple[bool, Dict[str, Any]]:
    """
    ពិនិត្យកូតាមុនពេលហៅ Gemini API
    ត្រឡប់ (True/False, ព័ត៌មានលម្អិតនៃកូតា)
    """
    if engine not in PAID_ENGINES:
        return True, {"engine": engine, "unlimited": True}

    plan_name = get_user_plan(uid)
    limits = PLANS.get(plan_name, PLANS["free"])

    if limits["limit_5h"] is None or limits["limit_week"] is None:
        return True, {"plan": plan_name, "unlimited": True}

    db = get_db()
    now = datetime.now(timezone.utc)
    since_5h = now - timedelta(hours=5)
    since_week = now - timedelta(days=7)

    # ទាញទិន្នន័យ 7 ថ្ងៃចុងក្រោយតែ 1 Query ដើម្បីសន្សំ Firestore Reads
    docs = (
        db.collection("tts_usage")
        .where("uid", "==", uid)
        .where("created_at", ">=", since_week)
        .stream()
    )

    used_5h = 0
    used_week = 0

    for doc in docs:
        data = doc.to_dict()
        chars = data.get("char_count", 0)
        chars = chars if isinstance(chars, (int, float)) else 0
        created_at = _as_utc(data.get("created_at"))

        used_week += chars
        if created_at and created_at >= since_5h:
            used_5h += chars

    if used_5h + char_count > limits["limit_5h"]:
        return False, {
            "error": "quota_5h_exceeded",
            "message": "អស់កូតារង្វង់ 5 ម៉ោងហើយ សូមរង់ចាំបន្តិច ឬប្រើម៉ាស៊ីនស្តង់ដារ (Edge) សិន។",
            "used_5h": used_5h,
            "limit_5h": limits["limit_5h"],
            "used_week": used_week,
            "limit_week": limits["limit_week"],
        }

    if used_week + char_count > limits["limit_week"]:
        return False, {
            "error": "quota_week_exceeded",
            "message": "អស់កូតាប្រចាំសប្តាហ៍ហើយ សូមរង់ចាំសប្តាហ៍ថ្មី ឬដំឡើងកញ្ចប់គណនី។",
            "used_5h": used_5h,
            "limit_5h": limits["limit_5h"],
            "used_week": used_week,
            "limit_week": limits["limit_week"],
        }

    return True, {
        "plan": plan_name,
        "used_5h": used_5h,
        "limit_5h": limits["limit_5h"],
        "used_week": used_week,
        "limit_week": limits["limit_week"],
    }


def check_quota(uid: str, engine: str, char_count: int) -> Tuple[bool, Dict[str, Any]]:
    """
    ដូច _check_quota ប៉ុន្តែមិនដែល raise: បើ Firestore មានបញ្ហា
    (credentials, 429 quota, index, បណ្តាញ) នឹងអនុញ្ញាតបន្ត ហើយប្រាប់ថា quota_unavailable
    """
    try:
        return _check_quota(uid, engine, char_count)
    except Exception as e:
        logger.warning("check_quota បរាជ័យ (%s): %s: %s", uid, type(e).__name__, e)
        plan = PLANS["free"]
        return True, {
            "plan": "free",
            "quota_unavailable": True,
            "message": "មិនអាចទាញកូតាបានពេលនេះ។",
            "used_5h": None,
            "limit_5h": plan["limit_5h"],
            "used_week": None,
            "limit_week": plan["limit_week"],
        }


def log_usage(uid: str, engine: str, char_count: int) -> None:
    """កត់ត្រាការប្រើប្រាស់បន្ទាប់ពី Generate សំឡេងជោគជ័យ (បរាជ័យមិនបំបែកសំឡេង)"""
    if engine not in PAID_ENGINES:
        return

    try:
        get_db().collection("tts_usage").add({
            "uid": uid,
            "engine": engine,
            "char_count": char_count,
            "created_at": datetime.now(timezone.utc),
        })
    except Exception as e:
        logger.warning("log_usage បរាជ័យ (%s): %s: %s", uid, type(e).__name__, e)