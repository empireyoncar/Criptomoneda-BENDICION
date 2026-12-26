"""Secure user 2fa route blueprint."""

from flask import Blueprint, jsonify, request  # noqa: E402
import os
import pyotp

from secure_user_manager import (
    _lookup_user_by_id,
    _require_auth,
    _verify_totp,
    db_transaction,
)

bp = Blueprint("secure_user_2fa", __name__)

@bp.post("/seguridad/2fa/setup")
def twofa_setup():
    payload, err = _require_auth()
    if err:
        return err

    user_id = str(payload.get("sub", ""))
    user = _lookup_user_by_id(user_id)
    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404

    if bool(user.get("twofa_enabled")):
        return jsonify({"error": "2FA ya está activado"}), 400

    secret = pyotp.random_base32()
    issuer = os.getenv("APP_ISSUER", "CriptoBendicion")
    account_name = str(user.get("email") or f"user-{user_id}")
    otpauth_url = pyotp.TOTP(secret).provisioning_uri(
        name=account_name,
        issuer_name=issuer,
    )

    with db_transaction() as cur:
        cur.execute(
            "UPDATE users SET twofa_secret = %s, twofa_enabled = FALSE WHERE id = %s",
            (secret, user_id),
        )

    return jsonify({
        "secret": secret,
        "otpauth_url": otpauth_url,
        "issuer": issuer,
        "account": account_name,
    }), 200

@bp.post("/seguridad/2fa/enable")
def twofa_enable():
    payload, err = _require_auth()
    if err:
        return err

    body = request.get_json(silent=True) or {}
    code = str(body.get("code", "")).strip()

    user_id = str(payload.get("sub", ""))
    user = _lookup_user_by_id(user_id)
    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404

    secret = str(user.get("twofa_secret") or "")
    if not secret:
        return jsonify({"error": "Primero debes generar la configuración 2FA"}), 400

    if not _verify_totp(secret, code):
        return jsonify({"error": "Código inválido"}), 400

    with db_transaction() as cur:
        cur.execute("UPDATE users SET twofa_enabled = TRUE WHERE id = %s", (user_id,))

    return jsonify({"enabled": True}), 200

@bp.post("/seguridad/2fa/disable")
def twofa_disable():
    payload, err = _require_auth()
    if err:
        return err

    body = request.get_json(silent=True) or {}
    code = str(body.get("code", "")).strip()

    user_id = str(payload.get("sub", ""))
    user = _lookup_user_by_id(user_id)
    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404

    if not bool(user.get("twofa_enabled")):
        return jsonify({"error": "2FA no está activado"}), 400

    secret = str(user.get("twofa_secret") or "")
    if not _verify_totp(secret, code):
        return jsonify({"error": "Código inválido"}), 400

    with db_transaction() as cur:
        cur.execute(
            "UPDATE users SET twofa_enabled = FALSE, twofa_secret = NULL WHERE id = %s",
            (user_id,),
        )

    return jsonify({"enabled": False}), 200
