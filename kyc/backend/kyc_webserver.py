"""Web server for KYC frontend pages."""

from pathlib import Path
import sys

from flask import Flask, render_template, request, send_file
from flask_cors import CORS
from jinja2 import ChoiceLoader, FileSystemLoader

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

app.jinja_loader = ChoiceLoader([
    FileSystemLoader("/app/kyc/fronttend"),
])


@app.route("/kyc")
@app.route("/kyc/")
def kyc_home():
    return render_template("kyc.html")


@app.route("/kyc/estado")
def kyc_estado():
    return render_template("estado_kyc.html")


@app.route("/kyc/aprobado")
def kyc_aprobado():
    return render_template("KYC_aprobado.html")


@app.route("/kyc/rechazado")
@app.route("/kyc/rechzado")
def kyc_rechazado():
    return render_template("kyc_rechzado.html")


@app.route("/kyc/telefono")
def kyc_telefono():
    return render_template("KYCtelefono.html")


@app.route("/kyc/admin")
@require_ip_guard
def admin_kyc_page():
    return render_template("admin_kyc.html")


@app.route("/kyc/seguridad/guard.js")
@app.route("/CriptoBendicion/kyc/seguridad/guard.js")
@app.route("/CriptoBendicion/seguridad/guard.js")
def kyc_security_guard_js():
    return send_file("/app/seguridad/frontend/guard.js", mimetype="application/javascript")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5016, debug=True)
