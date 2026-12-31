"""Authentication: PBKDF2 password hashing + hashed bearer sessions.

No third-party crypto needed: hashlib.pbkdf2_hmac (260k iterations,
per-user salt) and secrets.compare_digest for constant-time checks.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

ITERATIONS = 260_000
SESSION_DAYS = 7


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return "pbkdf2_sha256${}${}${}".format(
        ITERATIONS, base64.b64encode(salt).decode(), base64.b64encode(digest).decode())


def verify_password(password: str, stored: str) -> bool:
    try:
        _algo, iterations, salt_b64, digest_b64 = stored.split("$")
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), base64.b64decode(salt_b64), int(iterations))
        return hmac.compare_digest(base64.b64encode(digest).decode(), digest_b64)
    except (ValueError, TypeError):
        return False


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(conn: sqlite3.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)).isoformat()
    conn.execute("INSERT INTO sessions (token_hash,user_id,expires_at) VALUES (?,?,?)",
                 (_token_hash(token), user_id, expires))
    conn.commit()
    return token


def user_for_token(conn: sqlite3.Connection, token: str | None) -> dict | None:
    if not token:
        return None
    row = conn.execute(
        """SELECT u.id,u.name,u.email,u.role,u.persona,s.expires_at
           FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=?""",
        (_token_hash(token),)).fetchone()
    if not row:
        return None
    if datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
        conn.execute("DELETE FROM sessions WHERE token_hash=?", (_token_hash(token),))
        conn.commit()
        return None
    return {k: row[k] for k in ("id", "name", "email", "role", "persona")}


def revoke_session(conn: sqlite3.Connection, token: str | None) -> None:
    if token:
        conn.execute("DELETE FROM sessions WHERE token_hash=?", (_token_hash(token),))
        conn.commit()
