from flask import Flask, request, jsonify, session, redirect
from flask_cors import CORS
from admin_manager import (
    get_safe_user_by_id,
    get_user_by_id,
    is_admin,
    load_db,
    login_user,
    is_device_trusted,
    reset_user_security,
    save_db,
    update_user_info,
    update_user_password,
)
from functools import wraps
from pathlib import Path
import requests
import json
import sys

secure_admin_path = Path("/secure_admin")
if not secure_admin_path.is_dir():
    secure_admin_path = Path(__file__).resolve().parents[2] / "secure_admin" / "backend"
sys.path.insert(0, str(secure_admin_path))
from secure_admin_guard import (  # noqa: E402
    check_authenticator_guard,
    check_email_guard,
    check_ssh_guard,
    require_ip_guard,
)

app = Flask(__name__)
app.secret_key = "clave-super-secreta-123"
CORS(app, supports_credentials=True)

# URL interna de blockchain API (contenedor a contenedor)
BC_API = "http://blockchain_api:5004"

# ============================================================
#   DECORADOR PARA VERIFICAR ADMIN
# ============================================================
def require_admin(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        user_id = session.get("user_id")
        if not is_admin(user_id):
            return redirect("/CriptoBendicion/admin/login")
        user = get_user_by_id(user_id)
        email_result, email_status = check_email_guard(user.get("email") if user else None)
        if email_status != 200:
            return jsonify(email_result), email_status
        ssh_result, ssh_status = check_ssh_guard(
            bool(user and user.get("ssh_public_key")),
            lambda: is_device_trusted(user_id, request.cookies.get("device_token")),
        )
        if ssh_status != 200:
            return jsonify(ssh_result), ssh_status
        authenticator_result, authenticator_status = check_authenticator_guard(
            bool(user and user.get("twofa_enabled"))
        )
        if authenticator_status != 200:
            return jsonify(authenticator_result), authenticator_status
        return func(*args, **kwargs)
    return require_ip_guard(wrapper)

# ============================================================
#   LISTA DE USUARIOS
# ============================================================
@app.route("/CriptoBendicion/admin_api/users", methods=["GET"])
@require_admin
def admin_users():
    db = load_db()
    return jsonify(db["users"])


@app.get("/CriptoBendicion/admin_api/guards/email/check")
@require_admin
def admin_email_guard_check():
    user = get_user_by_id(session.get("user_id"))
    result, status_code = check_email_guard(user.get("email") if user else None)
    return jsonify(result), status_code


@app.get("/CriptoBendicion/admin_api/guards/ssh/check")
@require_admin
def admin_ssh_guard_check():
    user_id = session.get("user_id")
    user = get_user_by_id(user_id)
    result, status_code = check_ssh_guard(
        bool(user and user.get("ssh_public_key")),
        lambda: is_device_trusted(user_id, request.cookies.get("device_token")),
    )
    return jsonify(result), status_code


@app.get("/CriptoBendicion/admin_api/guards/authenticator/check")
@require_admin
def admin_authenticator_guard_check():
    user = get_user_by_id(session.get("user_id"))
    result, status_code = check_authenticator_guard(
        bool(user and user.get("twofa_enabled"))
    )
    return jsonify(result), status_code


@app.route("/CriptoBendicion/admin_api/users/<user_id>", methods=["GET"])
@require_admin
def admin_user_by_id(user_id):
    user = get_safe_user_by_id(user_id)
    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404
    return jsonify(user)


@app.route("/CriptoBendicion/admin_api/users/<user_id>/password", methods=["PUT"])
@require_admin
def admin_user_password(user_id):
    payload = request.get_json(silent=True) or {}
    new_password = str(payload.get("password", ""))

    try:
        updated = update_user_password(user_id, new_password)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if not updated:
        return jsonify({"error": "Usuario no encontrado"}), 404
    return jsonify({"ok": True, "message": "Contraseña actualizada"})


@app.route("/CriptoBendicion/admin_api/users/<user_id>/info", methods=["PUT"])
@require_admin
def admin_user_info(user_id):
    payload = request.get_json(silent=True) or {}

    try:
        user = update_user_info(user_id, payload)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404
    return jsonify({"ok": True, "user": user})


@app.route("/CriptoBendicion/admin_api/users/<user_id>/reset-security", methods=["POST"])
@require_admin
def admin_user_reset_security(user_id):
    payload = request.get_json(silent=True) or {}
    reset_2fa = bool(payload.get("reset_2fa"))
    reset_ssh = bool(payload.get("reset_ssh"))
    reset_kyc = bool(payload.get("reset_kyc"))

    try:
        reset_user_security(
            user_id=user_id,
            reset_2fa=reset_2fa,
            reset_ssh=reset_ssh,
            reset_kyc=reset_kyc,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify({
        "ok": True,
        "reset_2fa": reset_2fa,
        "reset_ssh": reset_ssh,
        "reset_kyc": reset_kyc,
    })

# ============================================================
#   BLOQUES (desde blockchain real)
# ============================================================
@app.route("/CriptoBendicion/admin_api/blocks", methods=["GET"])
@require_admin
def admin_blocks():
    try:
        res = requests.get(f"{BC_API}/chain", timeout=10)
        res.raise_for_status()
        return jsonify(res.json())
    except Exception as exc:
        return jsonify({"error": f"No se pudo consultar blockchain: {exc}"}), 502

# ============================================================
#   TRANSACCIONES (desde blockchain real)
# ============================================================
@app.route("/CriptoBendicion/admin_api/transactions", methods=["GET"])
@require_admin
def admin_transactions():
    try:
        res = requests.get(f"{BC_API}/chain", timeout=10)
        res.raise_for_status()
        chain = res.json()
        txs = [tx for block in chain for tx in block.get("transactions", [])]
        return jsonify(txs)
    except Exception as exc:
        return jsonify({"error": f"No se pudieron consultar transacciones: {exc}"}), 502

# ============================================================
#   TRANSACCIONES POR WALLET
# ============================================================
@app.route("/CriptoBendicion/admin_api/transactions/<address>", methods=["GET"])
@require_admin
def admin_transactions_by_address(address):
    try:
        res = requests.get(f"{BC_API}/wallet/{address}/history", timeout=10)
        res.raise_for_status()
        return jsonify(res.json())
    except Exception as exc:
        return jsonify({"error": f"No se pudo consultar historial: {exc}"}), 502

# ============================================================
#   INICIAR SERVIDOR
# ============================================================
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5010, debug=True)
