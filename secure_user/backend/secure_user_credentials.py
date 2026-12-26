"""Password, TOTP, and login-attempt verification helpers."""

from __future__ import annotations

import hashlib
import threading
import time

import bcrypt
import pyotp
from flask import request

from secure_user_config import (
    LOGIN_LOCKOUT_SECONDS,
    LOGIN_WINDOW_SECONDS,
    MAX_LOGIN_ATTEMPTS,
)
from secure_user_database import db_transaction

_login_attempts: dict[str, dict[str, int]] = {}
_login_attempts_lock = threading.Lock()


def _client_ip() -> str:
    forwarded_for = request.headers.get("X-Forwarded-For", "")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.remote_addr or "unknown"


def _is_legacy_sha256(stored_hash: str) -> bool:
    return len(stored_hash) == 64 and all(
        char in "0123456789abcdef" for char in stored_hash.lower()
    )


def _verify_totp(secret: str, code: str) -> bool:
    if not secret or not code:
        return False
    if not code.isdigit() or len(code) < 6 or len(code) > 8:
        return False
    try:
        return bool(pyotp.TOTP(secret).verify(code, valid_window=1))
    except Exception:
        return False


def _verify_password_and_upgrade_if_needed(user: dict, raw_password: str) -> bool:
    stored_hash = str(user.get("password") or "")
    if not stored_hash:
        return False

    if stored_hash.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            return bcrypt.checkpw(raw_password.encode("utf-8"), stored_hash.encode("utf-8"))
        except Exception:
            return False

    if not _is_legacy_sha256(stored_hash):
        return False

    sha_match = hashlib.sha256(raw_password.encode("utf-8")).hexdigest() == stored_hash
    if not sha_match:
        return False

    new_hash = bcrypt.hashpw(
        raw_password.encode("utf-8"),
        bcrypt.gensalt(rounds=12),
    ).decode("utf-8")
    with db_transaction() as cur:
        cur.execute(
            "UPDATE users SET password = %s WHERE id = %s",
            (new_hash, str(user["id"])),
        )
    user["password"] = new_hash
    return True


def _attempt_key(email: str, ip: str) -> str:
    return f"{email.lower()}|{ip}"


def _get_lockout_seconds_left(key: str) -> int:
    now = int(time.time())
    with _login_attempts_lock:
        entry = _login_attempts.get(key)
        if not entry:
            return 0
        locked_until = int(entry.get("locked_until", 0))
        if locked_until <= now:
            return 0
        return locked_until - now


def _register_login_failure(key: str) -> None:
    now = int(time.time())
    with _login_attempts_lock:
        entry = _login_attempts.get(key)
        if not entry or now - int(entry.get("first_attempt", now)) > LOGIN_WINDOW_SECONDS:
            entry = {"first_attempt": now, "attempts": 0, "locked_until": 0}
            _login_attempts[key] = entry

        entry["attempts"] = int(entry.get("attempts", 0)) + 1
        if entry["attempts"] >= MAX_LOGIN_ATTEMPTS:
            entry["locked_until"] = now + LOGIN_LOCKOUT_SECONDS
            entry["attempts"] = 0
            entry["first_attempt"] = now


def _reset_login_failures(key: str) -> None:
    with _login_attempts_lock:
        _login_attempts.pop(key, None)
