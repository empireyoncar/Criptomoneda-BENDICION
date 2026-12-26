"""Google OAuth state and user-account persistence helpers."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import uuid

import bcrypt
import requests as google_requests

from secure_user_config import (
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    GOOGLE_REDIRECT_URI,
    GOOGLE_TOKEN_URL,
    GOOGLE_USERINFO_URL,
)
from secure_user_database import db_transaction, run_query


def _oauth_hmac(state: str) -> str:
    secret = os.getenv("CRIPTO_JWT_SECRET", "default_secret_change_me")
    return hmac.new(secret.encode(), state.encode(), hashlib.sha256).hexdigest()


def _exchange_google_code(code: str) -> str:
    response = google_requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "code": code,
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "redirect_uri": GOOGLE_REDIRECT_URI,
            "grant_type": "authorization_code",
        },
        timeout=10,
    )
    response.raise_for_status()
    return response.json().get("access_token", "")


def _fetch_google_userinfo(access_token: str) -> dict:
    response = google_requests.get(
        GOOGLE_USERINFO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=10,
    )
    response.raise_for_status()
    return response.json()


def _get_or_create_google_user(google_id: str, email: str, name: str) -> dict:
    rows = run_query(
        "SELECT id, fullname, email, role FROM users WHERE google_id = %s LIMIT 1",
        (google_id,),
    )
    if rows:
        return dict(rows[0])

    rows = run_query(
        "SELECT id, fullname, email, role FROM users WHERE email = %s LIMIT 1",
        (email,),
    )
    if rows:
        user = dict(rows[0])
        with db_transaction() as cur:
            cur.execute(
                "UPDATE users SET google_id = %s WHERE id = %s",
                (google_id, str(user["id"])),
            )
        return user

    user_id = str(uuid.uuid4())
    random_password = bcrypt.hashpw(
        secrets.token_urlsafe(32).encode(),
        bcrypt.gensalt(rounds=12),
    ).decode()
    kyc_default = {
        "id_document": {"file": None, "status": "pending"},
        "address_document": {"file": None, "status": "pending"},
        "selfie": {"file": None, "status": "pending"},
        "phone_verification": {"status": "pending"},
        "overall_status": "pending",
    }
    with db_transaction() as cur:
        cur.execute(
            """
            INSERT INTO users (
                id, fullname, birthdate, country, address, phone,
                email, password, role, wallets, kyc, google_id, local_password_set
            )
            VALUES (%s, %s, NULL, NULL, NULL, NULL, %s, %s, 'user',
                    '[]'::jsonb, %s::jsonb, %s, FALSE)
            """,
            (
                user_id,
                name,
                email,
                random_password,
                json.dumps(kyc_default),
                google_id,
            ),
        )
    return {"id": user_id, "fullname": name, "email": email, "role": "user"}
