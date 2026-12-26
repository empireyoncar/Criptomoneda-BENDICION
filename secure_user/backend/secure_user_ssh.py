"""Secure user ssh route blueprint."""

from flask import Blueprint, jsonify, make_response, request  # noqa: E402
import json
import secrets
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from secure_user_manager import (
    _make_device_cookie,
    _require_auth,
    db_transaction,
    run_query,
)

bp = Blueprint("secure_user_ssh", __name__)


def _extract_public_key_pem(private_key_pem: bytes) -> str | None:
    """Extract the PEM public key from a PEM private key."""
    try:
        private_key = serialization.load_pem_private_key(
            private_key_pem,
            password=None,
            backend=default_backend(),
        )
        return private_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode()
    except Exception:
        return None


@bp.post("/seguridad/ssh/generate")
def ssh_generate():
    """Generate a new RSA 2048 key pair. Stores public key in DB, returns private key once."""
    payload, err = _require_auth()
    if err:
        return err
    user_id = str(payload.get("sub", ""))
    rows = run_query("SELECT id FROM users WHERE id = %s LIMIT 1", (user_id,))
    if not rows:
        return jsonify({"error": "Usuario no encontrado"}), 404

    private_key = rsa.generate_private_key(
        public_exponent=65537, key_size=2048, backend=default_backend()
    )
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()

    # Store public key, invalidate all existing device tokens for security
    with db_transaction() as cur:
        cur.execute("UPDATE users SET ssh_public_key = %s WHERE id = %s", (public_pem, user_id))
        cur.execute("DELETE FROM device_tokens WHERE user_id = %s", (user_id,))

    return jsonify({"private_key": private_pem}), 200

@bp.post("/seguridad/ssh/verify")
def ssh_verify():
    """
    Verify uploaded private key against stored public key.
    On success, issues a long-lived device_token cookie for this device.
    Accepts: multipart file field 'private_key'  OR  JSON {'private_key': '<PEM>'}
    """
    payload, err = _require_auth()
    if err:
        return err
    user_id = str(payload.get("sub", ""))

    # Accept from multipart or JSON
    if request.files.get("private_key"):
        private_key_pem = request.files["private_key"].read(64 * 1024)  # max 64 KB
    elif request.is_json:
        body = request.get_json(silent=True) or {}
        raw = str(body.get("private_key", ""))
        private_key_pem = raw.encode()
    else:
        return jsonify({"error": "Clave privada requerida"}), 400

    if not private_key_pem:
        return jsonify({"error": "Clave privada vacía"}), 400

    rows = run_query(
        "SELECT ssh_public_key FROM users WHERE id = %s LIMIT 1", (user_id,)
    )
    if not rows:
        return jsonify({"error": "Usuario no encontrado"}), 404

    stored_public_pem = str(rows[0]["ssh_public_key"] or "").strip()
    if not stored_public_pem:
        return jsonify({"error": "No tienes clave SSH configurada"}), 400

    derived_public_pem = _extract_public_key_pem(private_key_pem)
    if not derived_public_pem:
        return jsonify({"error": "Clave privada inválida o no se pudo leer"}), 400

    if derived_public_pem.strip() != stored_public_pem:
        return jsonify({"error": "La clave privada no corresponde a tu clave registrada"}), 401

    # Grant device trust
    device_token = secrets.token_urlsafe(48)
    with db_transaction() as cur:
        cur.execute(
            "INSERT INTO device_tokens (user_id, token) VALUES (%s, %s)",
            (user_id, device_token),
        )

    resp = make_response(jsonify({"verified": True}))
    _make_device_cookie(resp, device_token)
    return resp, 200

@bp.post("/seguridad/admin/reset-security/<user_id>")
def admin_reset_security(user_id: str):
    """
    Admin-only: reset 2FA, SSH, and/or KYC for a user so they can reconfigure.
    Requires the calling session to belong to a user with role='admin'.
    """
    payload, err = _require_auth()
    if err:
        return err

    caller_id = str(payload.get("sub", ""))
    caller_rows = run_query("SELECT role FROM users WHERE id = %s LIMIT 1", (caller_id,))
    if not caller_rows or str(caller_rows[0]["role"]) != "admin":
        return jsonify({"error": "Acceso denegado"}), 403

    body = request.get_json(silent=True) or {}
    reset_2fa = bool(body.get("reset_2fa"))
    reset_ssh = bool(body.get("reset_ssh"))
    reset_kyc = bool(body.get("reset_kyc"))

    if not any([reset_2fa, reset_ssh, reset_kyc]):
        return jsonify({"error": "Debes indicar qué resetear"}), 400

    target_rows = run_query("SELECT id FROM users WHERE id = %s LIMIT 1", (user_id,))
    if not target_rows:
        return jsonify({"error": "Usuario no encontrado"}), 404

    with db_transaction() as cur:
        if reset_2fa:
            cur.execute(
                "UPDATE users SET twofa_enabled = FALSE, twofa_secret = NULL WHERE id = %s",
                (user_id,),
            )
        if reset_ssh:
            cur.execute("UPDATE users SET ssh_public_key = NULL WHERE id = %s", (user_id,))
            cur.execute("DELETE FROM device_tokens WHERE user_id = %s", (user_id,))
        if reset_kyc:
            kyc_default = json.dumps({
                "id_document": {"file": None, "status": "pending"},
                "address_document": {"file": None, "status": "pending"},
                "selfie": {"file": None, "status": "pending"},
                "phone_verification": {"status": "pending"},
                "overall_status": "pending",
            })
            cur.execute(
                "UPDATE users SET kyc = %s::jsonb WHERE id = %s",
                (kyc_default, user_id),
            )

    return jsonify({"ok": True, "reset_2fa": reset_2fa, "reset_ssh": reset_ssh, "reset_kyc": reset_kyc}), 200
