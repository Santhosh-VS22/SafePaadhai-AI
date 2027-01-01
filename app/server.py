"""SafePaadhai AI V3 backend — REST API + dashboard server.

Stack: Python standard library only (http.server + sqlite3).
Why: zero-install reliability for a hackathon demo; the API contract
(docs/API.md) is what matters and maps cleanly to FastAPI/Lambda later.

Security: PBKDF2 passwords, hashed session tokens, parameterised SQL,
central validation, payload cap, per-IP rate limiting, security headers,
secrets only from environment variables.
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .alerts import alerts_for
from .auth import create_session, hash_password, revoke_session, user_for_token, verify_password
from .data import SEGMENTS
from .db import audit, connect, init_db
from .ml import classify_hazard_text, model_card, predict_impassable, rewrite_alert_with_llm
from .risk_engine import action_queue, assess_all
from .geo import (compare_routes, history_for, live_data_status,
                  location_detail, location_payload, nearby_locations,
                  risk_zones_geojson, utc_now_iso)
from .leave_now import leave_now, scenario_with_extra, what_if
from .routing import safest_route
from .voice_assistant import answer_query as voice_answer_query
from .validation import (HAZARDS, PERSONAS, SOS_NEEDS, STATUSES, ValidationError,
                         number, optional_str, require_choice, require_email,
                         require_password, require_str, scenario_from_query)

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
ZONE_IDS = {s["id"] for s in SEGMENTS}
MAX_BODY = 64 * 1024
RATE_LIMIT, RATE_WINDOW = 180, 60  # requests per IP per minute
_hits: dict[str, deque] = defaultdict(deque)

PERSONA_LIMITS = {"student": 30, "elderly": 10, "parent": 15,
                  "delivery": 20, "ambulance": 35, "officer": 999}


def db_hazards(conn) -> dict[str, list[str]]:
    hazards: dict[str, list[str]] = defaultdict(list)
    for row in conn.execute(
            "SELECT zone_id,hazard FROM reports WHERE status!='resolved'"):
        if row["hazard"] not in hazards[row["zone_id"]]:
            hazards[row["zone_id"]].append(row["hazard"])
    return dict(hazards)


def sos_zones(conn) -> set[str]:
    return {r["zone_id"] for r in conn.execute(
        "SELECT DISTINCT zone_id FROM sos WHERE status!='resolved'")}


def enriched_segments(conn, scenario) -> list[dict]:
    segments = assess_all(scenario, db_hazards(conn))
    sos = sos_zones(conn)
    for seg in segments:
        seg["ml"] = predict_impassable(seg, scenario)
        seg["sos_active"] = seg["id"] in sos
        if seg["sos_active"]:
            seg["priority_score"] = round(seg["priority_score"] + 15, 1)
    return segments


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, field: str | None = None):
        self.status, self.code, self.message, self.field = status, code, message, field


class Handler(BaseHTTPRequestHandler):
    server_version = "SafePaadhai/3.0"

    def log_message(self, *args):
        pass

    # ------------------------------------------------------------ helpers
    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._security_headers()
        self.end_headers()
        if getattr(self, "_head_only", False):
            return
        self.wfile.write(body)

    def _security_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; "
                         "style-src 'self' 'unsafe-inline' https://unpkg.com; "
                         "script-src 'self' 'unsafe-inline' https://unpkg.com; "
                         "img-src 'self' data: blob: https://*.tile.openstreetmap.org "
                         "https://*.basemaps.cartocdn.com https://server.arcgisonline.com; "
                         "connect-src 'self' https://router.project-osrm.org "
                         "https://*.tile.openstreetmap.org https://*.basemaps.cartocdn.com "
                         "https://server.arcgisonline.com; "
                         "worker-src 'self' blob:; child-src 'self' blob:; "
                         "manifest-src 'self'")

    def _error(self, err: ApiError):
        self._send_json({"ok": False, "error": {"code": err.code,
                                                "message": err.message,
                                                "field": err.field}}, err.status)

    def _rate_limited(self) -> bool:
        now = time.time()
        bucket = _hits[self.client_address[0]]
        while bucket and bucket[0] < now - RATE_WINDOW:
            bucket.popleft()
        bucket.append(now)
        return len(bucket) > RATE_LIMIT

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            raise ApiError(413, "payload_too_large", "Request body exceeds 64 KB")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            raise ApiError(400, "invalid_json", "Request body is not valid JSON")
        if not isinstance(payload, dict):
            raise ApiError(400, "invalid_body", "Request body must be a JSON object")
        return payload

    def _user(self, conn):
        auth = self.headers.get("Authorization", "")
        token = auth[7:] if auth.startswith("Bearer ") else None
        return user_for_token(conn, token), token

    def _require_role(self, conn, roles: set):
        user, _ = self._user(conn)
        if not user:
            raise ApiError(401, "unauthenticated", "Login required")
        if user["role"] not in roles:
            raise ApiError(403, "forbidden", f"Requires role: {', '.join(sorted(roles))}")
        return user

    def _zone(self, payload) -> str:
        zone_id = require_str(payload, "segment_id", 2, 60) \
            if "segment_id" in payload else require_str(payload, "zone_id", 2, 60)
        if zone_id not in ZONE_IDS:
            raise ValidationError("zone_id", f"unknown zone: {zone_id}")
        return zone_id

    def _query_float(self, query, field, low, high, default=None):
        raw = query.get(field, [None])[0]
        if raw is None:
            if default is not None:
                return default
            raise ValidationError(field, f"{field} query parameter is required")
        try:
            value = float(raw)
        except (TypeError, ValueError):
            raise ValidationError(field, f"{field} must be a number")
        if not (low <= value <= high):
            raise ValidationError(field, f"{field} must be between {low} and {high}")
        return value

    # ------------------------------------------------------------ routing
    def do_GET(self):
        self._dispatch("GET")

    def do_HEAD(self):
        # Same routing/headers as GET, body suppressed (uptime checkers).
        self._dispatch("HEAD")

    def do_POST(self):
        self._dispatch("POST")

    def do_PATCH(self):
        self._dispatch("PATCH")

    def _dispatch(self, method: str):
        self._head_only = method == "HEAD"
        if self._head_only:
            method = "GET"
        if self._rate_limited():
            return self._error(ApiError(429, "rate_limited", "Too many requests, slow down"))
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        try:
            with connect() as conn:
                if parsed.path.startswith("/api/"):
                    self._api(method, parsed.path, query, conn)
                elif method == "GET":
                    self._static(parsed.path)
                else:
                    raise ApiError(404, "not_found", "Route not found")
        except ValidationError as exc:
            self._error(ApiError(400, "validation_error", exc.message, exc.field))
        except ApiError as exc:
            self._error(exc)
        except BrokenPipeError:
            pass
        except Exception as exc:  # never leak stack traces to clients
            self._error(ApiError(500, "internal_error", f"Unexpected error: {type(exc).__name__}"))

    # PWA files live at the repo root so the service worker scope covers
    # the whole app (same layout as GitHub Pages).
    _PWA_FILES = {"sw.js", "manifest.webmanifest", "icon.svg",
                  "icons/icon-192.png", "icons/icon-512.png"}
    _CONTENT_TYPES = {".webmanifest": "application/manifest+json",
                      ".js": "text/javascript; charset=utf-8",
                      ".svg": "image/svg+xml", ".png": "image/png"}

    def _static(self, path: str):
        name = "index.html" if path in ("/", "") else path.lstrip("/")
        if name in self._PWA_FILES:
            target = (ROOT / name).resolve()
            if ROOT.resolve() not in target.parents:
                raise ApiError(404, "not_found", "File not found")
        else:
            target = (STATIC / name).resolve()
            if STATIC.resolve() not in target.parents:
                raise ApiError(404, "not_found", "File not found")
        if not target.is_file():
            raise ApiError(404, "not_found", "File not found")
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type",
                         self._CONTENT_TYPES.get(target.suffix)
                         or mimetypes.guess_type(target.name)[0]
                         or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        if name == "sw.js":
            # Browsers must always revalidate the service worker itself,
            # or offline users would be stuck on an old app version.
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Service-Worker-Allowed", "/")
        self._security_headers()
        self.end_headers()
        if not getattr(self, "_head_only", False):
            self.wfile.write(body)

    # ------------------------------------------------------------ API
    def _api(self, method, path, query, conn):
        scenario = scenario_from_query(query)

        if method == "GET" and path == "/api/health":
            db_ok = conn.execute("SELECT 1").fetchone() is not None
            return self._send_json({"ok": True, "service": "SafePaadhai AI", "version": "3.0.0",
                                    "database": "sqlite-ok" if db_ok else "error",
                                    "ml_model": model_card().get("available", False),
                                    "mode": "live-backend; sensor data simulated"})
        if method == "GET" and path == "/api/openapi.json":
            return self._send_json(OPENAPI)
        if method == "GET" and path == "/api/model":
            return self._send_json({"ok": True, "model_card": model_card()})
        if method == "GET" and path == "/api/segments":
            return self._send_json({"ok": True, "scenario": scenario,
                                    "segments": enriched_segments(conn, scenario)})
        m = re.match(r"^/api/segments/([a-z0-9-]+)$", path)
        if method == "GET" and m:
            seg = next((s for s in enriched_segments(conn, scenario)
                        if s["id"] == m.group(1)), None)
            if not seg:
                raise ApiError(404, "not_found", "Zone not found")
            persona = query.get("persona", ["student"])[0]
            if persona not in PERSONAS:
                raise ValidationError("persona", "unknown persona")
            limit = PERSONA_LIMITS[persona]
            depth = seg["forecast"]["60_min_cm"]
            seg["persona_verdict"] = {
                "persona": persona, "safe_limit_cm": limit,
                "verdict": "ACT" if persona == "officer" else
                           "SAFE" if depth <= limit * 0.6 else
                           "CAUTION" if depth <= limit else "DO_NOT_GO"}
            return self._send_json({"ok": True, "segment": seg})
        if method == "GET" and path == "/api/action-queue":
            queue = action_queue(scenario, db_hazards(conn))
            sos = sos_zones(conn)
            for item in queue:
                item["sos_active"] = item["segment_id"] in sos
                if item["sos_active"]:
                    item["priority_score"] = round(item["priority_score"] + 15, 1)
            queue.sort(key=lambda q: -q["priority_score"])
            for i, item in enumerate(queue, 1):
                item["rank"] = i
            return self._send_json({"ok": True, "queue": queue})
        if method == "GET" and path == "/api/alerts":
            lang = query.get("lang", ["en"])[0]
            if lang not in ("en", "ta"):
                raise ValidationError("lang", "lang must be en or ta")
            alerts = alerts_for(enriched_segments(conn, scenario), lang=lang)
            if query.get("polish", ["0"])[0] == "1" and alerts:
                alerts[0] = {**alerts[0], **{"polished": rewrite_alert_with_llm(alerts[0]["message"])}}
            return self._send_json({"ok": True, "alerts": alerts})
        if method == "GET" and path == "/api/route":
            start = query.get("from", ["semmancheri"])[0]
            goal = query.get("to", ["anna-nagar"])[0]
            result = safest_route(start, goal, scenario, db_hazards(conn))
            if not result.get("ok"):
                raise ApiError(400, "route_error", result.get("error", "No route"))
            return self._send_json({"ok": True, "route": result})

        # ---------------- geographical risk intelligence ----------------
        if method == "GET" and path == "/api/locations":
            now = utc_now_iso()
            locations = [location_payload(seg, now)
                         for seg in enriched_segments(conn, scenario)]
            return self._send_json({"ok": True, "count": len(locations),
                                    "locations": locations,
                                    "last_updated": now,
                                    "data_source": locations[0]["data_source"] if locations else None})
        m = re.match(r"^/api/locations/([a-z0-9-]+)$", path)
        if method == "GET" and m:
            seg = next((x for x in enriched_segments(conn, scenario)
                        if x["id"] == m.group(1)), None)
            if not seg:
                raise ApiError(404, "not_found", "Location not found")
            reports = [dict(r) for r in conn.execute(
                """SELECT id,hazard,description,status,ai_hazard,ai_confidence,
                          created_at,updated_at FROM reports
                   WHERE zone_id=? ORDER BY created_at DESC LIMIT 10""",
                (seg["id"],))]
            return self._send_json({"ok": True,
                                    "location": location_detail(seg, reports)})
        if method == "GET" and path == "/api/nearby":
            lat = self._query_float(query, "lat", -90, 90)
            lng = self._query_float(query, "lng", -180, 180)
            radius = self._query_float(query, "radius_km", 0.1, 100, default=5.0)
            results = nearby_locations(enriched_segments(conn, scenario),
                                       lat, lng, radius)
            return self._send_json({"ok": True, "centre": {"lat": lat, "lng": lng},
                                    "radius_km": radius, "count": len(results),
                                    "nearby": results,
                                    "last_updated": utc_now_iso()})
        if method == "GET" and path == "/api/risk-zones":
            return self._send_json({"ok": True,
                                    **risk_zones_geojson(enriched_segments(conn, scenario))})
        if method == "GET" and path == "/api/history":
            zone_id = query.get("zone", [None])[0]
            if not zone_id:
                raise ValidationError("zone", "zone query parameter is required")
            seg = next((x for x in enriched_segments(conn, scenario)
                        if x["id"] == zone_id), None)
            if not seg:
                raise ApiError(404, "not_found", "Zone not found")
            hours = int(self._query_float(query, "hours", 1, 168, default=24))
            return self._send_json({"ok": True, **history_for(conn, seg, hours)})
        if method == "GET" and path == "/api/routes/compare":
            start = query.get("from", [None])[0]
            goal = query.get("to", [None])[0]
            if not start:
                raise ValidationError("from", "from query parameter is required")
            if not goal:
                raise ValidationError("to", "to query parameter is required")
            result = compare_routes(start, goal, scenario, db_hazards(conn),
                                    enriched_segments(conn, scenario))
            if not result.get("ok"):
                raise ApiError(400, "route_error", result.get("error", "No route"))
            return self._send_json(result)
        if method == "GET" and path == "/api/live-data":
            return self._send_json(live_data_status(conn))

        # ------------- Leave-Now countdown + What-if simulator -------------
        if method == "GET" and path in ("/api/leave-now", "/api/what-if"):
            persona = query.get("persona", ["student"])[0]
            if persona not in PERSONAS:
                raise ValidationError("persona", "unknown persona")
            extra_rain = self._query_float(query, "extra_rain_mm", 0, 100,
                                           default=0.0)
            extra_block = self._query_float(query, "extra_blockage_pct",
                                            0, 40, default=0.0) / 100.0
            if path == "/api/what-if":
                return self._send_json(what_if(
                    scenario, persona, extra_rain, extra_block,
                    db_hazards(conn)))
            zone_id = query.get("zone", ["velachery"])[0]
            if zone_id not in ZONE_IDS:
                raise ValidationError("zone", f"unknown zone: {zone_id}")
            sim = scenario_with_extra(scenario, extra_rain, extra_block)
            seg = next(s for s in enriched_segments(conn, sim)
                       if s["id"] == zone_id)
            return self._send_json({"ok": True,
                                    "leave_now": leave_now(seg, persona,
                                                           extra_rain)})

        if method == "GET" and path == "/api/safe-points":
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM safe_points ORDER BY name")]
            return self._send_json({"ok": True, "safe_points": rows})
        if method == "GET" and path == "/api/reports":
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM reports ORDER BY created_at DESC LIMIT 100")]
            return self._send_json({"ok": True, "reports": rows})
        if method == "GET" and path == "/api/sos":
            self._require_role(conn, {"officer", "admin"})
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM sos ORDER BY created_at DESC LIMIT 100")]
            return self._send_json({"ok": True, "sos": rows})
        if method == "GET" and path == "/api/auth/me":
            user, _ = self._user(conn)
            if not user:
                raise ApiError(401, "unauthenticated", "Login required")
            return self._send_json({"ok": True, "user": user})

        # ---------------- writes ----------------
        if method == "POST" and path == "/api/auth/register":
            payload = self._body()
            name = require_str(payload, "name", 2, 80)
            email = require_email(payload)
            password = require_password(payload)
            persona = require_choice(payload, "persona", PERSONAS, default="student")
            if conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
                raise ApiError(409, "email_taken", "An account with this email exists", "email")
            cur = conn.execute(
                "INSERT INTO users (name,email,password_hash,role,persona) VALUES (?,?,?,'citizen',?)",
                (name, email, hash_password(password), persona))
            conn.commit()
            token = create_session(conn, cur.lastrowid)
            return self._send_json({"ok": True, "token": token, "user": {
                "id": cur.lastrowid, "name": name, "email": email,
                "role": "citizen", "persona": persona}}, 201)
        if method == "POST" and path == "/api/auth/login":
            payload = self._body()
            email = require_email(payload)
            password = payload.get("password")
            if not isinstance(password, str):
                raise ValidationError("password", "password is required")
            row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            # Same error either way: do not reveal which emails exist.
            if not row or not verify_password(password, row["password_hash"]):
                raise ApiError(401, "invalid_credentials", "Email or password is incorrect")
            token = create_session(conn, row["id"])
            return self._send_json({"ok": True, "token": token, "user": {
                k: row[k] for k in ("id", "name", "email", "role", "persona")}})
        if method == "POST" and path == "/api/auth/logout":
            _, token = self._user(conn)
            revoke_session(conn, token)
            return self._send_json({"ok": True, "message": "Logged out"})

        if method == "POST" and path == "/api/voice/query":
            payload = self._body()
            text = require_str(payload, "text", 1, 500)
            lang = require_choice(payload, "lang", {"en", "ta"}, default="en")
            persona = require_choice(payload, "persona", PERSONAS,
                                     default="student")
            current_zone = payload.get("zone_id") or payload.get("current_zone")
            if current_zone is not None and current_zone not in ZONE_IDS:
                raise ValidationError("zone_id", f"unknown zone: {current_zone}")
            return self._send_json(voice_answer_query(
                text, lang=lang, persona=persona, scenario=scenario,
                extra_hazards=db_hazards(conn), current_zone=current_zone))

        if method == "POST" and path == "/api/classify":
            payload = self._body()
            text = require_str(payload, "text", 3, 500)
            return self._send_json({"ok": True, "classification": classify_hazard_text(text)})

        if method == "POST" and path in ("/api/reports", "/api/report"):
            payload = self._body()
            zone_id = self._zone(payload)
            description = optional_str(payload, "description", 1000)
            ai = classify_hazard_text(description) if description else {"hazard": None}
            if not payload.get("hazard") and ai.get("low_confidence"):
                # Never silently save a guessed hazard: make the user
                # confirm it manually (the guess is still returned by
                # /api/classify so the UI can show it as a suggestion).
                raise ValidationError(
                    "hazard",
                    "AI classification confidence is low "
                    f"({round((ai.get('confidence') or 0) * 100)}%) — "
                    "please choose the hazard manually to confirm it")
            hazard = payload.get("hazard") or ai.get("hazard")
            if hazard not in HAZARDS:
                raise ValidationError(
                    "hazard", "choose a hazard or describe it so AI can classify it")
            user, _ = self._user(conn)
            cur = conn.execute(
                """INSERT INTO reports (zone_id,hazard,description,ai_hazard,ai_confidence,reporter_id)
                   VALUES (?,?,?,?,?,?)""",
                (zone_id, hazard, description, ai.get("hazard"),
                 ai.get("confidence"), user["id"] if user else None))
            audit(conn, user["id"] if user else None, "create", "report", cur.lastrowid, hazard)
            conn.commit()
            return self._send_json({"ok": True, "report_id": cur.lastrowid,
                                    "hazard": hazard, "ai_classification": ai,
                                    "message": "Report saved. Risk score updated for everyone."}, 201)

        if method == "POST" and path == "/api/sos":
            payload = self._body()
            zone_id = self._zone(payload)
            need = require_choice(payload, "need", SOS_NEEDS)
            persona = require_choice(payload, "persona", PERSONAS, default="student")
            seg = next(s for s in enriched_segments(conn, scenario) if s["id"] == zone_id)
            message = (f"SOS — {need} at {seg['name']}. Flood risk {seg['risk_score']} "
                       f"({seg['risk_level']}), water may reach "
                       f"{seg['forecast']['60_min_cm']} cm in 60 min. Persona: {persona}.")
            user, _ = self._user(conn)
            cur = conn.execute(
                "INSERT INTO sos (zone_id,need,persona,message,reporter_id) VALUES (?,?,?,?,?)",
                (zone_id, need, persona, message, user["id"] if user else None))
            audit(conn, user["id"] if user else None, "create", "sos", cur.lastrowid, need)
            conn.commit()
            return self._send_json({"ok": True, "sos_id": cur.lastrowid,
                                    "message": message}, 201)

        if method == "POST" and path == "/api/feedback":
            payload = self._body()
            rating = int(number(payload, "rating", 1, 5))
            message = require_str(payload, "message", 3, 1000)
            name = optional_str(payload, "name", 80, "anonymous") or "anonymous"
            cur = conn.execute("INSERT INTO feedback (name,rating,message) VALUES (?,?,?)",
                               (name, rating, message))
            conn.commit()
            return self._send_json({"ok": True, "feedback_id": cur.lastrowid,
                                    "message": "Thanks for the feedback."}, 201)

        if method == "POST" and path == "/api/sensors/ingest":
            expected = os.environ.get("SAFEPAADHAI_DEVICE_KEY", "demo-device-key-change-me")
            if self.headers.get("X-Device-Key") != expected:
                raise ApiError(401, "bad_device_key", "Valid X-Device-Key header required")
            payload = self._body()
            zone_id = self._zone(payload)
            rainfall = number(payload, "rainfall_mm_hr", 0, 300)
            depth = number(payload, "water_depth_cm", 0, 300)
            blockage = number(payload, "blockage", 0, 1)
            battery = payload.get("battery_pct")
            if battery is not None:
                battery = int(number(payload, "battery_pct", 0, 100))
            source = optional_str(payload, "source", 60, "iot-sensor")
            cur = conn.execute(
                """INSERT INTO sensor_readings
                   (zone_id,rainfall_mm_hr,water_depth_cm,blockage,battery_pct,source)
                   VALUES (?,?,?,?,?,?)""",
                (zone_id, rainfall, depth, blockage, battery, source))
            conn.execute("UPDATE zones SET water_depth_cm=?, blockage=? WHERE id=?",
                         (depth, blockage, zone_id))
            conn.commit()
            return self._send_json({"ok": True, "reading_id": cur.lastrowid}, 201)

        if method == "POST" and path == "/api/predict":
            payload = self._body()
            zone_id = self._zone(payload)
            seg = next(s for s in enriched_segments(conn, scenario) if s["id"] == zone_id)
            return self._send_json({"ok": True, "zone_id": zone_id,
                                    "explainable_risk_score": seg["risk_score"],
                                    "risk_level": seg["risk_level"],
                                    "top_factors": seg["top_factors"],
                                    "ml": seg["ml"]})

        m = re.match(r"^/api/(reports|sos)/(\d+)$", path)
        if method == "PATCH" and m:
            user = self._require_role(conn, {"officer", "admin"})
            payload = self._body()
            status = require_choice(payload, "status", STATUSES)
            table = m.group(1)
            cur = conn.execute(
                f"UPDATE {table} SET status=?, updated_at=datetime('now') WHERE id=?",
                (status, int(m.group(2))))
            if cur.rowcount == 0:
                raise ApiError(404, "not_found", f"{table[:-1]} not found")
            audit(conn, user["id"], f"status:{status}", table, int(m.group(2)))
            conn.commit()
            return self._send_json({"ok": True, "id": int(m.group(2)), "status": status})

        raise ApiError(404, "not_found", f"No route for {method} {path}")


OPENAPI = {
    "openapi": "3.0.0",
    "info": {"title": "SafePaadhai AI API", "version": "3.0.0",
             "description": "Hyperlocal flood intelligence. See docs/API.md."},
    "paths": {
        "/api/health": {"get": {"summary": "Health + DB + ML status"}},
        "/api/segments": {"get": {"summary": "All zones with explainable + ML risk"}},
        "/api/segments/{id}": {"get": {"summary": "One zone + persona verdict"}},
        "/api/route": {"get": {"summary": "Safest route (from,to,scenario params)"}},
        "/api/action-queue": {"get": {"summary": "Authority priority queue"}},
        "/api/alerts": {"get": {"summary": "Tamil/English alerts (lang=en|ta)"}},
        "/api/safe-points": {"get": {"summary": "Shelters and hospitals"}},
        "/api/auth/register": {"post": {"summary": "Create citizen account"}},
        "/api/auth/login": {"post": {"summary": "Login, returns bearer token"}},
        "/api/auth/me": {"get": {
            "summary": "Current user from bearer credential",
            "security": [{"bearerAuth": []}],
            "responses": {"200": {"description": "Logged-in user"},
                          "401": {"description": "Login required"}}}},
        "/api/auth/logout": {"post": {
            "summary": "Revoke the current session",
            "security": [{"bearerAuth": []}],
            "responses": {"200": {"description": "Logged out"}}}},
        "/api/reports/{id}": {"patch": {
            "summary": "Update report status (officer/admin only)",
            "security": [{"bearerAuth": []}],
            "parameters": [{"name": "id", "in": "path", "required": True,
                            "schema": {"type": "integer"}}],
            "requestBody": {"required": True, "content": {"application/json": {
                "schema": {"type": "object", "required": ["status"],
                           "properties": {"status": {
                               "type": "string",
                               "enum": ["open", "acknowledged", "resolved"]}}}}}},
            "responses": {"200": {"description": "Updated id + status"},
                          "401": {"description": "Login required"},
                          "403": {"description": "Officer/admin role required"},
                          "404": {"description": "Report not found"}}}},
        "/api/sos/{id}": {"patch": {
            "summary": "Update SOS status (officer/admin only)",
            "security": [{"bearerAuth": []}],
            "parameters": [{"name": "id", "in": "path", "required": True,
                            "schema": {"type": "integer"}}],
            "requestBody": {"required": True, "content": {"application/json": {
                "schema": {"type": "object", "required": ["status"],
                           "properties": {"status": {
                               "type": "string",
                               "enum": ["open", "acknowledged", "resolved"]}}}}}},
            "responses": {"200": {"description": "Updated id + status"},
                          "401": {"description": "Login required"},
                          "403": {"description": "Officer/admin role required"},
                          "404": {"description": "SOS not found"}}}},
        "/api/reports": {"get": {"summary": "List reports"},
                         "post": {"summary": "Create report (AI classifies description)"}},
        "/api/voice/query": {"post": {
            "summary": "Tamil/English voice-assistant query (rule-based intent parser, not an LLM): safety, countdown, route, safe point, what-if, SOS guidance",
            "requestBody": {"required": True, "content": {"application/json": {
                "schema": {"type": "object", "required": ["text"],
                           "properties": {
                               "text": {"type": "string",
                                        "example": "வேளச்சேரி பாதுகாப்பா?"},
                               "lang": {"type": "string",
                                        "enum": ["en", "ta"], "default": "en"},
                               "persona": {"type": "string",
                                           "enum": ["student", "elderly",
                                                    "parent", "delivery",
                                                    "ambulance", "officer"]},
                               "zone_id": {"type": "string"}}}}}},
            "responses": {"200": {"description": "Structured answer: intent, zone, persona, verdict, countdown_minutes, reply_text, reply_lang, actions"},
                          "400": {"description": "Structured validation error (empty text, bad lang/persona/zone)"}}}},
        "/api/classify": {"post": {"summary": "AI hazard classification of free text"}},
        "/api/sos": {"post": {"summary": "Create SOS"},
                     "get": {"summary": "List SOS (officer/admin only)",
                             "security": [{"bearerAuth": []}],
                             "responses": {
                                 "200": {"description": "SOS list, newest first"},
                                 "401": {"description": "Login required"},
                                 "403": {"description": "Officer/admin role required"}}}},
        "/api/predict": {"post": {"summary": "Explainable + ML risk for a zone"}},
        "/api/sensors/ingest": {"post": {"summary": "IoT sensor ingest (X-Device-Key)"}},
        "/api/feedback": {"post": {"summary": "Submit feedback"}},
        "/api/model": {"get": {"summary": "ML model card and metrics"}},
        "/api/locations": {"get": {"summary": "All zones: coords, risk score/category, hazards, source label"}},
        "/api/locations/{id}": {"get": {"summary": "Location detail: factors, reports, precautions"}},
        "/api/nearby": {"get": {"summary": "Nearby zones by haversine distance (lat,lng,radius_km)"}},
        "/api/risk-zones": {"get": {"summary": "GeoJSON FeatureCollection of risk zones + category counts"}},
        "/api/history": {"get": {"summary": "Historical risk trend for a zone (zone,hours); demo-labelled if no readings"}},
        "/api/routes/compare": {"get": {"summary": "Safest vs shortest route comparison (from,to) with disclaimer"}},
        "/api/live-data": {"get": {"summary": "Live-data source integration status (demo vs configured)"}},
        "/api/leave-now": {"get": {"summary": "Leave-Now countdown for zone+persona (zone,persona,extra_rain_mm,extra_blockage_pct); estimate from simulated trend, not a guarantee"}},
        "/api/what-if": {"get": {"summary": "What-if rain simulator: all zones recomputed with extra_rain_mm on top of scenario (persona,extra_rain_mm,extra_blockage_pct); labelled SIMULATION, not live data"}},
    },
    "components": {"securitySchemes": {"bearerAuth": {
        "type": "http", "scheme": "bearer",
        "description": "Session credential from /api/auth/login or /register"}}},
}


def main(port: int = 8000):
    init_db()
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"SafePaadhai AI V3 running at http://localhost:{port}  (Ctrl+C to stop)")
    print("Demo logins: officer@safepaadhai.demo / Officer@123 · "
          "citizen@safepaadhai.demo / Citizen@123")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
