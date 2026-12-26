from flask import Flask, render_template, request, jsonify
from flask_cors import CORS
from jinja2 import FileSystemLoader, ChoiceLoader
import sys
import os
from pathlib import Path

# Agregar el directorio actual al path para importar database
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
secure_user_backend = Path(__file__).resolve().parents[2] / "secure_user" / "backend"
if not secure_user_backend.is_dir():
    secure_user_backend = Path("/app/secure_user/backend")
sys.path.insert(0, str(secure_user_backend))
users_frontend = Path("/app/frontend")
if not users_frontend.is_dir():
    users_frontend = Path(__file__).resolve().parents[2] / "usuarios" / "frontend"

app = Flask(__name__)
CORS(app)

# Importar funciones de API
try:
    from database import login_user, register_user
except ImportError:
    login_user = None
    register_user = None

from secure_user_webserver import security_frontend  # noqa: E402

app.register_blueprint(security_frontend)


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

# Cargar plantillas desde usuarios/frontend
app.jinja_loader = ChoiceLoader([
    FileSystemLoader(str(users_frontend))
])

@app.route("/home")
def home_page():
    return render_template("home.html")

@app.route("/login")
def login_page():
    return render_template("login.html")

@app.route("/register")
def register_page():
    return render_template("register.html")


# ============================================================
# API ENDPOINTS (proxy a login_server.py)
# ============================================================
@app.post("/register")
@app.post("/CriptoBendicion/usuarios/register")
def register_api():
    """Endpoint de registro - proxy o direct implementation"""
    if not register_user:
        return jsonify({"error": "Función de registro no disponible"}), 500
    
    data = request.get_json(silent=True) or {}
    
    fullname = data.get("fullname")
    birthdate = data.get("birthdate")
    country = data.get("country")
    address = data.get("address")
    phone = data.get("phone")
    email = data.get("email")
    password = data.get("password")
    
    try:
        user_id = register_user(fullname, birthdate, country, address, phone, email, password)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    
    if user_id is None:
        return jsonify({"error": "El email ya está registrado"}), 400
    
    return jsonify({"user_id": user_id})


@app.post("/login")
@app.post("/CriptoBendicion/usuarios/login")
def login_api():
    """Endpoint de login - proxy o direct implementation"""
    if not login_user:
        return jsonify({"error": "Función de login no disponible"}), 500
    
    data = request.get_json(silent=True) or {}
    
    email = data.get("email")
    password = data.get("password")
    
    user_id = login_user(email, password)
    
    if user_id:
        return jsonify({"user_id": user_id})
    
    return jsonify({"error": "Credenciales incorrectas"}), 401
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
