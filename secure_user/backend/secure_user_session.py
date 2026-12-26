"""Session and trusted-device cookie helpers for Secure User routes."""

from __future__ import annotations

from flask import jsonify, request

from secure_user_config import (
    COOKIE_MAX_AGE,
    COOKIE_NAME,
    DEVICE_COOKIE,
    DEVICE_TOKEN_MAX_AGE,
    SECURE_COOKIE,
)
from secure_user_database import run_query
from tokens import (  # noqa: E402
    generar_jwt,
    renovar_jwt,
    revocar_jwt,
    verificar_jwt,
)


def _make_session_cookie(response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        secure=SECURE_COOKIE,
        samesite="Lax",
        max_age=COOKIE_MAX_AGE,
        path="/",
    )


def _clear_session_cookie(response) -> None:
    response.set_cookie(
        COOKIE_NAME,
        "",
        httponly=True,
        secure=SECURE_COOKIE,
        samesite="Lax",
        max_age=0,
        path="/",
        expires=0,
    )


def _get_token_from_request() -> str | None:
    token = request.cookies.get(COOKIE_NAME)
    if token:
        return token
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:].strip()
    return None


def _require_auth() -> tuple[dict | None, tuple | None]:
    token = _get_token_from_request()
    if not token:
        return None, (jsonify({"error": "No autenticado"}), 401)

    result = verificar_jwt(token)
    if not result.get("valido"):
        return None, (jsonify({"error": result.get("error", "Token inválido")}), 401)
    return result, None


def _make_device_cookie(response, token: str) -> None:
    response.set_cookie(
        DEVICE_COOKIE,
        token,
        httponly=True,
        secure=SECURE_COOKIE,
        samesite="Lax",
        max_age=DEVICE_TOKEN_MAX_AGE,
        path="/",
    )


def _is_device_trusted(user_id: str) -> bool:
    token = request.cookies.get(DEVICE_COOKIE, "")
    if not token:
        return False
    rows = run_query(
        "SELECT id FROM device_tokens WHERE user_id = %s AND token = %s "
        "AND expires_at > NOW() LIMIT 1",
        (user_id, token),
    )
    return bool(rows)
