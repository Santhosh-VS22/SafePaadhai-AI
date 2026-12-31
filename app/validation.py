"""Central input validation. Every API write passes through here.

Rule: never trust the client. Types, ranges, lengths and allow-lists
are checked server-side and failures return structured 400 errors.
"""
from __future__ import annotations

import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PERSONAS = {"student", "elderly", "parent", "delivery", "ambulance", "officer"}
HAZARDS = {"blocked drain", "open manhole", "waterlogging",
           "electrical hazard", "fallen tree", "underpass flooding"}
SOS_NEEDS = {"Rescue needed", "Medical help", "Food & water",
             "Power / electrical danger", "Elderly / child assistance"}
STATUSES = {"open", "acknowledged", "resolved"}


class ValidationError(ValueError):
    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field, self.message = field, message


def require_str(payload: dict, field: str, min_len: int = 1, max_len: int = 500) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not (min_len <= len(value.strip()) <= max_len):
        raise ValidationError(field, f"{field} must be {min_len}-{max_len} characters")
    return value.strip()


def optional_str(payload: dict, field: str, max_len: int = 1000, default: str = "") -> str:
    value = payload.get(field, default)
    if value is None:
        return default
    if not isinstance(value, str) or len(value) > max_len:
        raise ValidationError(field, f"{field} must be at most {max_len} characters")
    return value.strip()


def require_email(payload: dict) -> str:
    email = require_str(payload, "email", 5, 254).lower()
    if not EMAIL_RE.match(email):
        raise ValidationError("email", "email is not a valid address")
    return email


def require_password(payload: dict) -> str:
    password = payload.get("password")
    if not isinstance(password, str) or len(password) < 8 or len(password) > 128:
        raise ValidationError("password", "password must be 8-128 characters")
    if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
        raise ValidationError("password", "password must contain letters and digits")
    return password


def require_choice(payload: dict, field: str, choices: set, default=None) -> str:
    value = payload.get(field, default)
    if value not in choices:
        raise ValidationError(field, f"{field} must be one of: {', '.join(sorted(choices))}")
    return value


def number(payload: dict, field: str, low: float, high: float, default=None) -> float:
    value = payload.get(field, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(field, f"{field} must be a number")
    if not (low <= float(value) <= high):
        raise ValidationError(field, f"{field} must be between {low} and {high}")
    return float(value)


def scenario_from_query(query: dict) -> dict:
    """Parse + clamp scenario query params; bad values fall back to defaults."""
    def pick(key, default, low, high):
        try:
            return max(low, min(high, float(query[key][0])))
        except (KeyError, IndexError, ValueError):
            return default
    return {
        "rainfall_mm_hr": pick("rainfall_mm_hr", 38.0, 0, 150),
        "tide_m": pick("tide_m", 0.9, 0, 3),
        "blockage_delta": pick("blockage_delta", 0.0, 0, 0.6),
        "duration_hr": pick("duration_hr", 2.0, 0.5, 6),
    }
