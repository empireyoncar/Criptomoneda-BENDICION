"""Backend entry point for secure_admin."""

from flask import Flask, jsonify

from secure_admin_guard import check_ip_guard

app = Flask(__name__)


@app.get("/health")
def health():
    return jsonify({"service": "secure_admin_api", "status": "ok"}), 200


@app.get("/guards/ip/check")
def check_ip():
    result, status_code = check_ip_guard()
    return jsonify(result), status_code


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5023, debug=False)
