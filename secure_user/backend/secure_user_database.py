"""User lookup and schema preparation shared by authentication routes."""

from __future__ import annotations

import sys

from secure_user_config import ROOT_DIR

users_backend_path = str(ROOT_DIR / "usuarios" / "backend")
if users_backend_path not in sys.path:
    sys.path.insert(0, users_backend_path)

from users_db import db_transaction, run_query  # noqa: E402


def _lookup_user(email: str) -> dict | None:
    rows = run_query(
        "SELECT id, fullname, email, role, password, twofa_enabled, twofa_secret "
        "FROM users WHERE email = %s LIMIT 1",
        (email,),
    )
    return dict(rows[0]) if rows else None


def _lookup_user_by_id(user_id: str) -> dict | None:
    rows = run_query(
        "SELECT id, fullname, email, role, twofa_enabled, twofa_secret, "
        "google_id, local_password_set, birthdate, country, address, phone "
        "FROM users WHERE id = %s LIMIT 1",
        (user_id,),
    )
    return dict(rows[0]) if rows else None


def _ensure_google_id_column() -> None:
    """Add the Google account identifier column when it is missing."""
    try:
        with db_transaction() as cur:
            cur.execute(
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS "
                "google_id VARCHAR(255) UNIQUE"
            )
    except Exception:
        pass


def _ensure_2fa_columns() -> None:
    """Add columns used to configure TOTP when they are missing."""
    try:
        with db_transaction() as cur:
            cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS twofa_secret TEXT")
            cur.execute(
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS twofa_enabled "
                "BOOLEAN NOT NULL DEFAULT FALSE"
            )
    except Exception:
        pass


def _ensure_local_password_column() -> None:
    """Add the local-password marker used by Google-only accounts."""
    try:
        with db_transaction() as cur:
            cur.execute(
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS local_password_set "
                "BOOLEAN NOT NULL DEFAULT TRUE"
            )
    except Exception:
        pass


def _ensure_ssh_tables() -> None:
    """Add SSH keys and trusted-device storage when they are missing."""
    try:
        with db_transaction() as cur:
            cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS ssh_public_key TEXT")
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS device_tokens (
                    id SERIAL PRIMARY KEY,
                    user_id VARCHAR(255) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    token VARCHAR(255) NOT NULL UNIQUE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '365 days')
                )
                """
            )
    except Exception:
        pass


_ensure_google_id_column()
_ensure_2fa_columns()
_ensure_local_password_column()
_ensure_ssh_tables()
