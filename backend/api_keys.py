"""API Key (`ktts_live_...`) និងការកំណត់អត្តសញ្ញាណអ្នកប្រើ (Admin | Customer)។

- Token ពេញលេញបង្ហាញតែម្តងគត់ពេលបង្កើត — ក្នុង DB រក្សាតែ SHA-256 hash ប៉ុណ្ណោះ។
- Role កំណត់នៅ Server ប៉ុណ្ណោះ៖ `ADMIN_UIDS` (uid ដែលបានផ្ទៀងផ្ទាត់ហើយ) ឬ `ADMIN_MODE=1` លើម៉ាស៊ីនផ្ទាល់។
  Frontend មិនអាចប្តូរខ្លួនជា Admin ដោយផ្ញើ uid ក្លែងបានទេ។
- DB ដើម្បីរក្សា Key៖ `KTTS_DATA_DB` (លំនាំដើម = ឯកសារ local_quota.db)។ លើ Render ឌីស្កគឺបណ្តោះអាសន្ន
  ដូច្នេះត្រូវភ្ជាប់ Persistent Disk ទើប Key មិនបាត់ពេល restart។
"""
import hashlib
import logging
import os
import secrets
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, Request

from rate_limit import is_local

logger = logging.getLogger("api_keys")

KEY_PREFIX = "ktts_live_"
ALL_SCOPES = ("tts", "script", "render")
MAX_KEYS_PER_USER = 5
DB_PATH = os.getenv(
    "KTTS_DATA_DB",
    os.getenv("LOCAL_QUOTA_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "local_quota.db")),
)


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE IF NOT EXISTS api_keys ("
        "id TEXT PRIMARY KEY, uid TEXT NOT NULL, name TEXT, key_hash TEXT NOT NULL UNIQUE, "
        "key_hint TEXT, scopes TEXT, created_at REAL, last_used_at REAL, revoked_at REAL)"
    )
    return conn


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _public(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "hint": row["key_hint"],  # ដើម + ចុង ប៉ុណ្ណោះ
        "scopes": (row["scopes"] or "").split(","),
        "created_at": row["created_at"],
        "last_used_at": row["last_used_at"],
    }


def create_key(uid: str, name: str = "", scopes: Optional[List[str]] = None) -> Dict[str, Any]:
    """បង្កើត Key ថ្មី។ ត្រឡប់ `token` ពេញលេញតែម្តងគត់។"""
    scopes = [s for s in (scopes or ALL_SCOPES) if s in ALL_SCOPES]
    if not scopes:
        raise ValueError("សូមជ្រើសរើសសិទ្ធិយ៉ាងហោចណាស់មួយ (tts, script, render)។")
    token = KEY_PREFIX + secrets.token_urlsafe(32)
    key_id = "key_" + secrets.token_hex(5)
    with closing(_connect()) as conn, conn:
        active = conn.execute(
            "SELECT COUNT(*) FROM api_keys WHERE uid = ? AND revoked_at IS NULL", (uid,)
        ).fetchone()[0]
        if active >= MAX_KEYS_PER_USER:
            raise ValueError(f"មាន Key សកម្មអតិបរមា {MAX_KEYS_PER_USER} ហើយ សូមលុប Key ចាស់ជាមុន។")
        conn.execute(
            "INSERT INTO api_keys (id, uid, name, key_hash, key_hint, scopes, created_at) VALUES (?,?,?,?,?,?,?)",
            (key_id, uid, (name or "").strip()[:60] or "API Key", _hash(token),
             f"{token[:len(KEY_PREFIX) + 4]}…{token[-4:]}", ",".join(scopes), time.time()),
        )
        row = conn.execute("SELECT * FROM api_keys WHERE id = ?", (key_id,)).fetchone()
    return {**_public(row), "token": token}


def list_keys(uid: str) -> List[Dict[str, Any]]:
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT * FROM api_keys WHERE uid = ? AND revoked_at IS NULL ORDER BY created_at DESC", (uid,)
        ).fetchall()
    return [_public(r) for r in rows]


def revoke_key(uid: str, key_id: str) -> bool:
    """លុបបានតែ Key របស់ខ្លួនឯង"""
    with closing(_connect()) as conn, conn:
        cur = conn.execute(
            "UPDATE api_keys SET revoked_at = ? WHERE id = ? AND uid = ? AND revoked_at IS NULL",
            (time.time(), key_id, uid),
        )
        return cur.rowcount > 0


def lookup_key(token: str) -> Optional[Dict[str, Any]]:
    """រក Key សកម្មពី token (ប្រៀបធៀប hash) ហើយកត់ពេលប្រើចុងក្រោយ"""
    if not token.startswith(KEY_PREFIX) or len(token) > 200:
        return None
    with closing(_connect()) as conn, conn:
        row = conn.execute(
            "SELECT * FROM api_keys WHERE key_hash = ? AND revoked_at IS NULL", (_hash(token),)
        ).fetchone()
        if row is None:
            return None
        conn.execute("UPDATE api_keys SET last_used_at = ? WHERE id = ?", (time.time(), row["id"]))
        return {"uid": row["uid"], "scopes": (row["scopes"] or "").split(","), "id": row["id"]}


# ===== អត្តសញ្ញាណ =====
@dataclass
class Identity:
    uid: str = "guest"
    role: str = "customer"  # "customer" | "admin"
    via: str = "anonymous"  # "api_key" | "firebase" | "anonymous"
    scopes: List[str] = field(default_factory=lambda: list(ALL_SCOPES))

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def verified(self) -> bool:
        return self.via in ("api_key", "firebase")


def _admin_uids() -> set:
    return {u.strip() for u in (os.getenv("ADMIN_UIDS") or "").split(",") if u.strip()}


def _role_for(uid: str, verified: bool, request: Request) -> str:
    if verified and uid in _admin_uids():
        return "admin"
    # ម៉ាស៊ីនផ្ទាល់ម្ចាស់តែម្នាក់ (ADMIN_MODE=1) — មិនដែលសកម្មលើ Render/ឆ្លងកាត់ proxy
    if os.getenv("ADMIN_MODE") == "1" and is_local(request):
        return "admin"
    return "customer"


def _verify_firebase_token(token: str) -> Optional[str]:
    """ត្រឡប់ uid ពី Firebase ID token ឬ None (មិនដែល raise)"""
    try:
        from firebase_admin import auth

        from quota import get_db

        get_db()  # ធានាថា firebase app ត្រូវបាន initialize
        return auth.verify_id_token(token).get("uid")
    except Exception as e:
        logger.info("ផ្ទៀងផ្ទាត់ Firebase token មិនបាន៖ %s", type(e).__name__)
        return None


def get_identity(request: Request) -> Identity:
    """API Key មិនត្រឹមត្រូវ → 401។ Firebase token ផុតកំណត់/ផ្ទៀងផ្ទាត់មិនបាន → ធ្លាក់ជាអនាមិក
    (គ្មានសិទ្ធិពិសេស) ដើម្បីកុំឱ្យ Server ដែលមិនទាន់មាន credentials ធ្វើឱ្យអ្នកប្រើចូលមិនបាន។
    អនាមិក = uid ពី body/query ហើយមិនដែលជា Admin លើ Server សាធារណៈ។"""
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    token = token.strip()
    if scheme.lower() == "bearer" and token:
        if token.startswith(KEY_PREFIX):
            found = lookup_key(token)
            if not found:
                raise HTTPException(status_code=401, detail="API Key មិនត្រឹមត្រូវ ឬត្រូវបានលុបហើយ។")
            return Identity(found["uid"], _role_for(found["uid"], True, request), "api_key", found["scopes"])
        uid = _verify_firebase_token(token)
        if uid:
            return Identity(uid, _role_for(uid, True, request), "firebase")
    return Identity("guest", _role_for("guest", False, request), "anonymous")


def require_scope(identity: Identity, scope: str) -> None:
    if identity.via == "api_key" and scope not in identity.scopes:
        raise HTTPException(status_code=403, detail=f"API Key នេះគ្មានសិទ្ធិ «{scope}» ទេ។")


def require_admin(request: Request) -> Identity:
    identity = get_identity(request)
    if not identity.is_admin:
        raise HTTPException(status_code=403, detail="សម្រាប់ Admin ប៉ុណ្ណោះ។")
    return identity


def require_key_manager(request: Request) -> Identity:
    """គ្រប់គ្រង Key បានតែអ្នកចូលតាម Google (ឬម៉ាស៊ីនផ្ទាល់) — API Key មិនអាចបង្កើត Key ថ្មីបានទេ"""
    identity = get_identity(request)
    if identity.via == "firebase":
        return identity
    if identity.via == "anonymous" and is_local(request):
        return identity
    raise HTTPException(status_code=401, detail="សូមចូលប្រើជាមួយ Google ដើម្បីគ្រប់គ្រង API Key។")
