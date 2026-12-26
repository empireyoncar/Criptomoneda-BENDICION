"""Secure user verify route blueprint."""

from flask import Blueprint, jsonify, make_response, redirect, request  # noqa: E402
import bcrypt
import hmac
import secrets
import time
from urllib.parse import urlencode

from secure_user_manager import (
    ACCESS_EXPIRY,
    APP_BASE_URL,
    GOOGLE_AUTH_URL,
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    GOOGLE_REDIRECT_URI,
    OAUTH_STATE_COOKIE,
    SECURE_COOKIE,
    _attempt_key,
    _clear_session_cookie,
    _client_ip,
    _exchange_google_code,
    _fetch_google_userinfo,
    _get_lockout_seconds_left,
    _get_or_create_google_user,
    _get_token_from_request,
    _lookup_user,
    _lookup_user_by_id,
    _make_session_cookie,
    _oauth_hmac,
    _register_login_failure,
    _require_auth,
    _reset_login_failures,
    _verify_password_and_upgrade_if_needed,
    _verify_totp,
    db_transaction,
    generar_jwt,
    renovar_jwt,
    revocar_jwt,
)

bp = Blueprint("secure_user_verify", __name__)

@bp.post("/seguridad/login")
def login():
    """
    Autentica al usuario y emite un JWT en una cookie HttpOnly.
    Body JSON: { "email": str, "password": str, "otp": str opcional }
    """
    body = request.get_json(silent=True) or {}
    email = str(body.get("email", "")).strip().lower()
    password = str(body.get("password", ""))
    otp = str(body.get("otp", "")).strip()
    key = _attempt_key(email or "unknown", _client_ip())

    if not email or not password:
        return jsonify({"error": "Email y contraseña requeridos"}), 400

    seconds_left = _get_lockout_seconds_left(key)
    if seconds_left > 0:
        return jsonify({"error": f"Demasiados intentos. Intenta nuevamente en {seconds_left} segundos"}), 429

    user = _lookup_user(email)
    if not user or not _verify_password_and_upgrade_if_needed(user, password):
        _register_login_failure(key)
        # Mismo tiempo de respuesta independientemente del resultado (timing-safe)
        time.sleep(0.3)
        return jsonify({"error": "Credenciales incorrectas"}), 401

    # Si el usuario tiene 2FA activo, exigir código TOTP antes de emitir sesión.
    if bool(user.get("twofa_enabled")):
        if not otp:
            return jsonify({"error": "Código 2FA requerido", "requires_2fa": True}), 401
        if not _verify_totp(str(user.get("twofa_secret") or ""), otp):
            _register_login_failure(key)
            time.sleep(0.3)
            return jsonify({"error": "Código 2FA inválido", "requires_2fa": True}), 401

    _reset_login_failures(key)

    user_id = str(user["id"])
    token = generar_jwt(user_id=user_id, expires_in=ACCESS_EXPIRY)

    resp = make_response(jsonify({
        "user_id": user_id,
        "fullname": user.get("fullname", ""),
        "email": user.get("email", ""),
        "role": user.get("role", "user"),
    }))
    _make_session_cookie(resp, token)
    return resp, 200

@bp.post("/seguridad/profile/complete")
def complete_profile_for_google_user():
    """Complete missing profile fields and set a local password for Google users."""
    payload, err = _require_auth()
    if err:
        return err

    user_id = str(payload.get("sub", ""))
    user = _lookup_user_by_id(user_id)
    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404

    if not bool(user.get("google_id")):
        return jsonify({"error": "Este endpoint aplica solo para cuentas Google"}), 400

    body = request.get_json(silent=True) or {}
    fullname = str(body.get("fullname", "")).strip()
    birthdate = str(body.get("birthdate", "")).strip()
    country = str(body.get("country", "")).strip()
    address = str(body.get("address", "")).strip()
    phone = str(body.get("phone", "")).strip()
    password = str(body.get("password", ""))
    password2 = str(body.get("password2", ""))

    if not all([fullname, birthdate, country, address, phone, password, password2]):
        return jsonify({"error": "Completa todos los campos requeridos"}), 400

    if password != password2:
        return jsonify({"error": "Las contraseñas no coinciden"}), 400

    if len(password) < 20:
        return jsonify({"error": "La contraseña debe tener al menos 20 caracteres"}), 400

    password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")
    with db_transaction() as cur:
        cur.execute(
            """
            UPDATE users
            SET fullname = %s,
                birthdate = %s,
                country = %s,
                address = %s,
                phone = %s,
                password = %s,
                local_password_set = TRUE
            WHERE id = %s
            """,
            (fullname, birthdate, country, address, phone, password_hash, user_id),
        )

    return jsonify({"ok": True, "message": "Perfil completado y acceso por contraseña habilitado"}), 200

@bp.post("/seguridad/refresh")
def refresh():
    """
    Rota el JWT actual por uno nuevo y actualiza la cookie.
    No requiere body.
    """
    payload, err = _require_auth()
    if err:
        return err

    token = _get_token_from_request()
    try:
        new_token = renovar_jwt(token)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 401

    resp = make_response(jsonify({"refreshed": True}))
    _make_session_cookie(resp, new_token)
    return resp, 200

@bp.post("/seguridad/logout")
def logout():
    """
    Revoca el JWT y limpia la cookie de sesión.
    """
    token = _get_token_from_request()
    if token:
        revocar_jwt(token)

    resp = make_response(jsonify({"logged_out": True}))
    _clear_session_cookie(resp)
    return resp, 200

@bp.get("/seguridad/auth/google")
def google_auth():
    """Redirects the browser to Google's OAuth2 consent screen."""
    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
        return jsonify({"error": "Google OAuth no está configurado en el servidor"}), 503

    state = secrets.token_urlsafe(32)
    sig = _oauth_hmac(state)

    params = urlencode({
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    })

    resp = make_response("", 302)
    resp.headers["Location"] = f"{GOOGLE_AUTH_URL}?{params}"
    resp.set_cookie(
        OAUTH_STATE_COOKIE,
        f"{state}.{sig}",
        httponly=True,
        secure=SECURE_COOKIE,
        samesite="Lax",
        max_age=600,
        path="/",
    )
    return resp

@bp.get("/seguridad/auth/google/callback")
def google_callback():
    """Handles the Google redirect, issues a JWT session cookie."""
    login_url = f"{APP_BASE_URL}/CriptoBendicion/login"
    home_url = f"{APP_BASE_URL}/CriptoBendicion/home"

    if request.args.get("error"):
        return redirect(f"{login_url}?error=google_denied")

    code = request.args.get("code", "")
    state = request.args.get("state", "")

    # CSRF: verify state against signed cookie
    state_cookie = request.cookies.get(OAUTH_STATE_COOKIE, "")
    parts = state_cookie.rsplit(".", 1)
    if (
        len(parts) != 2
        or parts[0] != state
        or not hmac.compare_digest(_oauth_hmac(state), parts[1])
    ):
        return redirect(f"{login_url}?error=state_mismatch")

    if not code:
        return redirect(f"{login_url}?error=no_code")

    # Exchange authorization code for access token
    try:
        access_token = _exchange_google_code(code)
    except Exception:
        return redirect(f"{login_url}?error=token_exchange")

    if not access_token:
        return redirect(f"{login_url}?error=no_access_token")

    # Get user profile from Google
    try:
        info = _fetch_google_userinfo(access_token)
    except Exception:
        return redirect(f"{login_url}?error=userinfo_failed")

    google_id = str(info.get("id", ""))
    email = str(info.get("email", "")).strip().lower()
    name = str(info.get("name", "")).strip() or email.split("@")[0]

    if not google_id or not email:
        return redirect(f"{login_url}?error=missing_google_data")

    # Find or create user in DB
    try:
        user = _get_or_create_google_user(google_id, email, name)
    except Exception:
        return redirect(f"{login_url}?error=db_error")

    # Issue JWT session cookie and redirect home
    user_id = str(user["id"])
    token = generar_jwt(user_id=user_id, expires_in=ACCESS_EXPIRY)

    resp = make_response("", 302)
    resp.headers["Location"] = home_url
    _make_session_cookie(resp, token)
    # Clear the short-lived OAuth state cookie
    resp.set_cookie(OAUTH_STATE_COOKIE, "", max_age=0, expires=0, path="/")
    return resp
