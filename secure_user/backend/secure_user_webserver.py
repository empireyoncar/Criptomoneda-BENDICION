"""Secure User static assets and shared 2FA/SSH pages."""

from pathlib import Path

from flask import Blueprint, Flask, abort, render_template, send_from_directory
from flask_cors import CORS


security_frontend = Blueprint("secure_user_frontend", __name__)
FRONTEND_FILES = {
    "secure_user_session.js",
    "secure_user_access.js",
    "guard_user.js",
}
VENDOR_FILES = {"elliptic.min.js", "crypto-js.min.js"}
ROOT_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIR = Path("/app/secure_user/frontend")
if not FRONTEND_DIR.is_dir():
    FRONTEND_DIR = ROOT_DIR / "secure_user" / "frontend"
USERS_FRONTEND_DIR = Path("/app/frontend")
if not USERS_FRONTEND_DIR.is_dir():
    USERS_FRONTEND_DIR = ROOT_DIR / "usuarios" / "frontend"


@security_frontend.get("/verificacion")
def verification_2fa_page():
    return render_template("verificacion.html")


@security_frontend.get("/ssh")
def ssh_page():
    return render_template("ssh.html")


app = Flask(
    __name__,
    template_folder=str(USERS_FRONTEND_DIR),
)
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


app.register_blueprint(security_frontend)


@app.get("/<filename>")
def secure_user_script(filename):
    if filename not in FRONTEND_FILES:
        abort(404)
    return send_from_directory(FRONTEND_DIR, filename, mimetype="application/javascript")


@app.get("/vendor/<path:filename>")
def secure_user_vendor_script(filename):
    if filename not in VENDOR_FILES:
        abort(404)
    return send_from_directory(
        FRONTEND_DIR / "vendor",
        filename,
        mimetype="application/javascript",
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5021, debug=False)
