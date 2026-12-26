"""Configuration and import paths shared by Secure User backend modules."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "criptografia"))
sys.path.insert(0, str(ROOT_DIR / "usuarios" / "backend"))
sys.path.insert(0, "/app/criptografia")
sys.path.insert(0, "/app/usuarios/backend")

COOKIE_NAME = "session_token"
COOKIE_MAX_AGE = 86400
REFRESH_WINDOW = 3600
ACCESS_EXPIRY = 86400
REFRESH_EXPIRY = 7 * 86400

DEVICE_COOKIE = "device_token"
DEVICE_TOKEN_MAX_AGE = 365 * 86400

MAX_LOGIN_ATTEMPTS = int(os.getenv("MAX_LOGIN_ATTEMPTS", "5"))
LOGIN_WINDOW_SECONDS = int(os.getenv("LOGIN_WINDOW_SECONDS", "300"))
LOGIN_LOCKOUT_SECONDS = int(os.getenv("LOGIN_LOCKOUT_SECONDS", "900"))

SECURE_COOKIE = os.getenv("SECURE_COOKIE", "true").lower() != "false"
ALLOWED_ORIGINS = os.getenv(
    "ALLOWED_ORIGINS",
    "https://empireyoncar.duckdns.org",
).split(",")

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.getenv(
    "GOOGLE_REDIRECT_URI",
    "https://empireyoncar.duckdns.org/CriptoBendicion/auth/google/callback",
)
APP_BASE_URL = os.getenv("APP_BASE_URL", "https://empireyoncar.duckdns.org")
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
OAUTH_STATE_COOKIE = "oauth_state"


def _get_allowed_admins() -> set[str]:
    """Return administrators protected from security reset operations."""
    env = os.getenv("ALLOWED_ADMIN_IDS", "001,jonatan salazar")
    return {admin.strip().lower() for admin in env.split(",") if admin.strip()}
