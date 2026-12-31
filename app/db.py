"""SQLite database layer for SafePaadhai AI V3.

Design notes (for judges):
- SQLite is deliberate for the hackathon: zero-config, file-based,
  transactional, and the schema maps 1:1 to PostgreSQL/DynamoDB later.
- All queries are parameterised (no string-built SQL) → SQL-injection safe.
- Passwords are never stored; only PBKDF2 hashes (see app/auth.py).
- Session tokens are stored hashed, so a leaked DB does not leak sessions.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from .data import SEGMENTS

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("SAFEPAADHAI_DB", ROOT / "data" / "safepaadhai.db"))

SAFE_POINTS = [
    ("Anna Nagar School Relief Shelter", "Shelter", "anna-nagar", "400 people"),
    ("Tambaram Govt Hospital", "Hospital", "tambaram", "Emergency care"),
    ("Chromepet Community Hall", "Shelter", "chromepet", "250 people"),
    ("Koyambedu Relief Centre", "Shelter", "koyambedu", "600 people"),
    ("Porur Hospital", "Hospital", "porur", "Emergency care"),
    ("Mylapore School Shelter", "Shelter", "mylapore", "300 people"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'citizen' CHECK (role IN ('citizen','officer','admin')),
    persona TEXT NOT NULL DEFAULT 'student',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS zones (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, lat REAL NOT NULL, lng REAL NOT NULL,
    elevation_m REAL NOT NULL, drain_capacity REAL NOT NULL, blockage REAL NOT NULL,
    water_depth_cm REAL NOT NULL, vulnerability REAL NOT NULL, population INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS safe_points (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, type TEXT NOT NULL,
    zone_id TEXT NOT NULL REFERENCES zones(id), capacity TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    zone_id TEXT NOT NULL REFERENCES zones(id),
    hazard TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    ai_hazard TEXT, ai_confidence REAL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','acknowledged','resolved')),
    reporter_id INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS sos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    zone_id TEXT NOT NULL REFERENCES zones(id),
    need TEXT NOT NULL, persona TEXT NOT NULL DEFAULT 'student',
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','acknowledged','resolved')),
    reporter_id INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS sensor_readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    zone_id TEXT NOT NULL REFERENCES zones(id),
    rainfall_mm_hr REAL NOT NULL, water_depth_cm REAL NOT NULL, blockage REAL NOT NULL,
    battery_pct INTEGER, source TEXT NOT NULL DEFAULT 'simulated-sensor',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id INTEGER, action TEXT NOT NULL, entity TEXT NOT NULL,
    entity_id INTEGER, detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL DEFAULT 'anonymous', rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    message TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_reports_zone ON reports(zone_id, status);
CREATE INDEX IF NOT EXISTS idx_sos_status ON sos(status);
CREATE INDEX IF NOT EXISTS idx_sensors_zone_time ON sensor_readings(zone_id, created_at);
"""


def connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(db_path: Path | str | None = None) -> None:
    """Create schema and seed zones/safe points/demo accounts (idempotent)."""
    from .auth import hash_password  # local import avoids a cycle

    with connect(db_path) as conn:
        conn.executescript(SCHEMA)
        for seg in SEGMENTS:
            conn.execute(
                """INSERT INTO zones (id,name,lat,lng,elevation_m,drain_capacity,blockage,
                   water_depth_cm,vulnerability,population)
                   VALUES (?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET name=excluded.name""",
                (seg["id"], seg["name"], seg["lat"], seg["lng"], seg["elevation_m"],
                 seg["drain_capacity"], seg["blockage"], seg["water_depth_cm"],
                 seg["vulnerability"], seg["population"]))
        if conn.execute("SELECT COUNT(*) c FROM safe_points").fetchone()["c"] == 0:
            conn.executemany(
                "INSERT INTO safe_points (name,type,zone_id,capacity) VALUES (?,?,?,?)",
                SAFE_POINTS)
        # Demo accounts — passwords overridable via environment, change in production.
        demo = [
            ("Demo Officer", "officer@safepaadhai.demo",
             os.environ.get("SAFEPAADHAI_OFFICER_PASSWORD", "Officer@123"), "officer", "officer"),
            ("Demo Citizen", "citizen@safepaadhai.demo",
             os.environ.get("SAFEPAADHAI_CITIZEN_PASSWORD", "Citizen@123"), "citizen", "student"),
        ]
        for name, email, password, role, persona in demo:
            conn.execute(
                """INSERT INTO users (name,email,password_hash,role,persona) VALUES (?,?,?,?,?)
                   ON CONFLICT(email) DO NOTHING""",
                (name, email, hash_password(password), role, persona))
        conn.commit()


def audit(conn: sqlite3.Connection, actor_id, action: str, entity: str,
          entity_id=None, detail: str = "") -> None:
    conn.execute(
        "INSERT INTO audit_log (actor_id,action,entity,entity_id,detail) VALUES (?,?,?,?,?)",
        (actor_id, action, entity, entity_id, detail[:500]))
