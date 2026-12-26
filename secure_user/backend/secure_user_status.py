"""Secure user status route blueprint."""

from flask import Blueprint, jsonify, make_response  # noqa: E402
import json
import time

from secure_user_manager import (
    REFRESH_WINDOW,
    _get_token_from_request,
    _is_device_trusted,
    _lookup_user_by_id,
    _make_session_cookie,
    _require_auth,
    renovar_jwt,
    run_query,
)

bp = Blueprint("secure_user_status", __name__)

@bp.get("/seguridad/me")
def me():
    """
    Devuelve los datos del usuario autenticado.
    Renueva la cookie automáticamente si el token está próximo a expirar.
    """
    payload, err = _require_auth()
    if err:
        return err

    user_id = str(payload.get("sub", ""))
    rows = run_query(
        "SELECT id, fullname, email, role, twofa_enabled, ssh_public_key, "
        "google_id, local_password_set, birthdate, country, address, phone, kyc "
        "FROM users WHERE id = %s LIMIT 1",
        (user_id,),
    )
    if not rows:
        return jsonify({"error": "Usuario no encontrado"}), 404

    user = dict(rows[0])

    twofa_enabled = bool(user.get("twofa_enabled"))
    ssh_configured = bool(user.get("ssh_public_key"))
    device_trusted = _is_device_trusted(user_id)

    # KYC approval
    kyc = user.get("kyc") or {}
    if isinstance(kyc, str):
        try:
            kyc = json.loads(kyc)
        except Exception:
            kyc = {}
    kyc_approved = kyc.get("overall_status") == "approved"

    # Account is fully activated when 2FA + SSH + KYC are all done
    is_activated = twofa_enabled and ssh_configured and kyc_approved

    # Google users who haven't completed their profile
    is_google_user = bool(user.get("google_id"))
    missing_profile_fields: list[str] = []
    for field in ("fullname", "birthdate", "country", "address", "phone"):
        if not str(user.get(field) or "").strip():
            missing_profile_fields.append(field)
    local_password_set = bool(user.get("local_password_set"))
    needs_profile = is_google_user and (bool(missing_profile_fields) or not local_password_set)

    resp_data = {
        "user_id": str(user["id"]),
        "fullname": user.get("fullname", ""),
        "email": user.get("email", ""),
        "role": user.get("role", "user"),
        "birthdate": user.get("birthdate"),
        "country": user.get("country"),
        "address": user.get("address"),
        "phone": user.get("phone"),
        "twofa_enabled": twofa_enabled,
        "ssh_configured": ssh_configured,
        "device_trusted": device_trusted,
        "kyc_approved": kyc_approved,
        "is_activated": is_activated,
        "is_google_user": is_google_user,
        "local_password_set": local_password_set,
        "missing_profile_fields": missing_profile_fields,
        "needs_profile": needs_profile,
    }

    resp = make_response(jsonify(resp_data))

    # Auto-renovar si quedan menos de REFRESH_WINDOW segundos
    exp = int(payload.get("exp", 0))
    if exp - int(time.time()) < REFRESH_WINDOW:
        token = _get_token_from_request()
        try:
            new_token = renovar_jwt(token)
            _make_session_cookie(resp, new_token)
        except Exception:
            pass  # silenciar: la cookie vieja aún es válida

    return resp, 200

@bp.get("/seguridad/ssh/status")
def ssh_status():
    payload, err = _require_auth()
    if err:
        return err
    user_id = str(payload.get("sub", ""))
    rows = run_query(
        "SELECT ssh_public_key FROM users WHERE id = %s LIMIT 1", (user_id,)
    )
    if not rows:
        return jsonify({"error": "Usuario no encontrado"}), 404
    configured = bool(rows[0]["ssh_public_key"])
    trusted = _is_device_trusted(user_id)
    return jsonify({"configured": configured, "device_trusted": trusted}), 200

@bp.get("/seguridad/2fa/status")
def twofa_status():
    payload, err = _require_auth()
    if err:
        return err

    user_id = str(payload.get("sub", ""))
    user = _lookup_user_by_id(user_id)
    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404

    enabled = bool(user.get("twofa_enabled"))
    has_secret = bool(user.get("twofa_secret"))
    return jsonify({
        "enabled": enabled,
        "has_secret": has_secret,
    }), 200
