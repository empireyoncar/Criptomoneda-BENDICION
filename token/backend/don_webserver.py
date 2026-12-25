from pathlib import Path
import sys

import requests
from flask import Flask, render_template, request, redirect, send_file
from flask_cors import CORS
from jinja2 import FileSystemLoader, ChoiceLoader

secure_admin_path = Path("/secure_admin")
if not secure_admin_path.is_dir():
    secure_admin_path = Path(__file__).resolve().parents[2] / "secure_admin" / "backend"
sys.path.insert(0, str(secure_admin_path))
from secure_admin_guard import require_ip_guard  # noqa: E402

app = Flask(__name__)
CORS(app)


@app.after_request
def set_security_headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; "
        "font-src 'self' data: https:; "
        "connect-src 'self' https: http: ws: wss:; "
        "object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response

# ============================================================
# Cargar plantillas desde token/frontend
# ============================================================
app.jinja_loader = ChoiceLoader([
    FileSystemLoader("/app/token/frontend")
])

# ============================================================
# 1. Dashboard DON
# ============================================================
@app.route("/don/dashboard")
def don_dashboard():
    return render_template("dashboard_don.html")

# ============================================================
# 2. Panel del Usuario DON
# ============================================================
@app.route("/don/panel")
def don_panel():
    return render_template("panel_don.html")

# verificacion de admin central
def verificar_admin_central():
    cookie = request.cookies.get("session")

    if not cookie:
        return None

    try:
        respuesta = requests.get(
            "http://admin_web:5011/CriptoBendicion/admin/session",
            cookies={"session": cookie},
            timeout=3,
            allow_redirects=False
        )

        if respuesta.status_code != 200:
            return None

        datos = respuesta.json()

        if datos.get("is_admin") is True:
            return datos.get("user_id")

    except (requests.RequestException, ValueError):
        return None

    return None
    
@app.route("/don/admin")
@require_ip_guard
def don_admin():
    # Comprobar sesión administrativa
    admin_user_id = verificar_admin_central()

    if not admin_user_id:
        return redirect(
            "http://192.168.1.250:5011/CriptoBendicion/admin/login"
        )

    return render_template(
        "admin_don.html",
        admin_user_id=admin_user_id
    )

@app.route("/don/admin/history")
@require_ip_guard
def don_admin_history():
    return render_template("admin_don_history.html")

@app.route("/don/seguridad/guard.js")
@app.route("/CriptoBendicion/don/seguridad/guard.js")
@app.route("/CriptoBendicion/seguridad/guard.js")
def don_security_guard_js():
    return send_file("/app/seguridad/frontend/guard.js", mimetype="application/javascript")


# ============================================================
# Servidor
# ============================================================
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5009, debug=True)
