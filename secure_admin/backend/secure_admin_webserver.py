"""Frontend entry point for secure_admin."""

from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory

from secure_admin_guard import (
    check_ip_guard,
    require_internal_management_access,
)


FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"
app = Flask(__name__)


@app.get("/health")
def health():
    return jsonify({"service": "secure_admin_web", "status": "ok"}), 200


@app.before_request
def enforce_ip_guard():
    if request.path in {
        "/health",
        "/guard_parameter.html",
        "/guard_parameter.js",
    }:
        return None

    result, status_code = check_ip_guard()
    if status_code != 200:
        return jsonify(result), status_code
    return None


@app.get("/")
def index():
    if not (FRONTEND_DIR / "index.html").is_file():
        abort(404)
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.get("/guard_parameter.html")
@require_internal_management_access
def guard_parameter():
    if not (FRONTEND_DIR / "guard_parameter.html").is_file():
        abort(404)
    return send_from_directory(FRONTEND_DIR, "guard_parameter.html")


@app.get("/guard_parameter.js")
@require_internal_management_access
def guard_parameter_script():
    if not (FRONTEND_DIR / "guard_parameter.js").is_file():
        abort(404)
    return send_from_directory(FRONTEND_DIR, "guard_parameter.js")


@app.get("/<path:filename>")
def frontend_asset(filename: str):
    return send_from_directory(FRONTEND_DIR, filename)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5022, debug=False)
