"""Verify the standalone IP guard is applied to administrator routes."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "secure_admin" / "backend"
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(ROOT_DIR / "admin" / "backend"))
sys.path.insert(0, str(ROOT_DIR / "kyc" / "backend"))
sys.path.insert(0, str(ROOT_DIR / "token" / "backend"))
sys.path.insert(0, str(ROOT_DIR / "Blockchain" / "bakend"))
sys.path.insert(0, str(ROOT_DIR / "criptografia"))
sys.path.insert(0, str(ROOT_DIR / "p2p" / "backend"))

import admin_server
import admin_webserver
import blockchain_server
import don_server
import don_webserver
import kyc_server
import kyc_webserver
import p2p_server
import p2p_webserver
from secure_admin_config import default_config
from secure_admin_manager import save_config


class AdministratorGuardIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.environment = patch.dict(
            os.environ,
            {
                "SECURE_ADMIN_CONFIG_KEY": Fernet.generate_key().decode("ascii"),
                "SECURE_ADMIN_CONFIG_FILE": str(Path(self.temp_dir.name) / "config.enc"),
                "SECURE_ADMIN_TRUSTED_PROXY_CIDRS": "172.18.0.1/32",
            },
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.addCleanup(self.temp_dir.cleanup)

    def test_external_ip_is_denied_on_each_administrator_surface(self) -> None:
        cases = (
            (admin_webserver.app, "GET", "/CriptoBendicion/admin/login"),
            (admin_server.app, "GET", "/CriptoBendicion/admin_api/users"),
            (kyc_webserver.app, "GET", "/kyc/admin"),
            (kyc_server.app, "GET", "/admin/requests"),
            (don_webserver.app, "GET", "/don/admin"),
            (don_server.app, "POST", "/don/add"),
            (blockchain_server.app, "POST", "/mint"),
            (blockchain_server.app, "POST", "/initialize_supply"),
            (p2p_webserver.app, "GET", "/p2p/disputas"),
            (p2p_webserver.app, "GET", "/p2p/panel-disputas"),
            (p2p_server.app, "GET", "/disputes"),
            (p2p_server.app, "POST", "/orders/test/dispute/resolve"),
        )

        for app, method, path in cases:
            with self.subTest(path=path):
                response = app.test_client().open(
                    path,
                    method=method,
                    environ_overrides={"REMOTE_ADDR": "83.59.71.196"},
                )
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.get_json()["guard"], "ip")

    def test_admin_api_enforces_allowlisted_email_from_database_identity(self) -> None:
        config = default_config()
        config["guards"]["email"] = {
            "enabled": True,
            "allowed_emails": ["authorized@example.com"],
        }
        save_config(config)

        client = admin_server.app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = "admin-id"

        cases = (
            ("authorized@example.com", 200, True),
            ("not-authorized@example.com", 403, False),
        )
        for email, expected_status, expected_allowed in cases:
            with self.subTest(email=email), patch(
                "admin_server.is_admin", return_value=True
            ), patch(
                "admin_server.get_user_by_id",
                return_value={"email": email, "role": "admin"},
            ):
                response = client.get(
                    "/CriptoBendicion/admin_api/guards/email/check",
                    environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
                )

            self.assertEqual(response.status_code, expected_status)
            self.assertEqual(response.get_json()["guard"], "email")
            self.assertEqual(response.get_json()["allowed"], expected_allowed)


if __name__ == "__main__":
    unittest.main()
