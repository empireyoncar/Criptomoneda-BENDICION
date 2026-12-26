"""Application entry point for the Secure User authentication API."""

from flask import Flask
from flask_cors import CORS

from secure_user_2fa import bp as twofa_blueprint
from secure_user_manager import ALLOWED_ORIGINS
from secure_user_ssh import bp as ssh_blueprint
from secure_user_status import bp as status_blueprint
from secure_user_verify import bp as verify_blueprint

app = Flask(__name__)
CORS(
    app,
    origins=ALLOWED_ORIGINS,
    supports_credentials=True,
    allow_headers=["Content-Type"],
    methods=["GET", "POST", "OPTIONS"],
)
app.register_blueprint(verify_blueprint)
app.register_blueprint(status_blueprint)
app.register_blueprint(twofa_blueprint)
app.register_blueprint(ssh_blueprint)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5020, debug=False)
