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
import secure_admin_server as secure_admin_api_server
import secure_admin_webserver as secure_admin_web
from secure_admin_config import default_config
from secure_admin_manager import load_config, save_config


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

    def test_admin_api_ssh_guard_checks_registered_key_and_device_cookie(self) -> None:
        config = default_config()
        config["guards"]["ssh"]["enabled"] = True
        save_config(config)

        client = admin_server.app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = "admin-id"

        with patch("admin_server.is_admin", return_value=True), patch(
            "admin_server.get_user_by_id",
            return_value={
                "email": "admin@example.com",
                "role": "admin",
                "ssh_public_key": True,
            },
        ), patch("admin_server.is_device_trusted", return_value=False):
            denied = client.get(
                "/CriptoBendicion/admin_api/guards/ssh/check",
                environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
            )

        self.assertEqual(denied.status_code, 403)
        self.assertEqual(denied.get_json()["guard"], "ssh")
        self.assertFalse(denied.get_json()["allowed"])

        with patch("admin_server.is_admin", return_value=True), patch(
            "admin_server.get_user_by_id",
            return_value={
                "email": "admin@example.com",
                "role": "admin",
                "ssh_public_key": True,
            },
        ), patch("admin_server.is_device_trusted", return_value=True):
            allowed = client.get(
                "/CriptoBendicion/admin_api/guards/ssh/check",
                environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
            )

        self.assertEqual(allowed.status_code, 200)
        self.assertTrue(allowed.get_json()["allowed"])

    def test_admin_ssh_status_is_json_serializable_when_guard_is_disabled(self) -> None:
        client = admin_server.app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = "admin-id"

        with patch("admin_server.is_admin", return_value=True), patch(
            "admin_server.get_user_by_id",
            return_value={
                "email": "admin@example.com",
                "role": "admin",
                "ssh_public_key": False,
            },
        ), patch("admin_server.is_device_trusted") as device_lookup:
            response = client.get(
                "/CriptoBendicion/admin_api/guards/ssh/check",
                environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.get_json()["enabled"])
        self.assertTrue(response.get_json()["allowed"])
        self.assertIsNone(response.get_json()["device_trusted"])
        device_lookup.assert_not_called()

    def test_admin_authenticator_guard_enforces_2fa_activation_on_api_and_login(self) -> None:
        config = default_config()
        config["guards"]["authenticator"]["enabled"] = True
        save_config(config)

        api_client = admin_server.app.test_client()
        with api_client.session_transaction() as session:
            session["user_id"] = "admin-id"

        with patch("admin_server.is_admin", return_value=True), patch(
            "admin_server.get_user_by_id",
            return_value={
                "email": "admin@example.com",
                "role": "admin",
                "twofa_enabled": False,
            },
        ):
            denied_api = api_client.get(
                "/CriptoBendicion/admin_api/guards/authenticator/check",
                environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
            )

        self.assertEqual(denied_api.status_code, 403)
        self.assertEqual(denied_api.get_json()["guard"], "authenticator")
        self.assertFalse(denied_api.get_json()["configured"])

        login_client = admin_webserver.app.test_client()
        with patch("admin_webserver.login_user", return_value="admin-id"), patch(
            "admin_webserver.is_admin", return_value=True
        ), patch(
            "admin_webserver.get_user_by_id",
            return_value={
                "email": "admin@example.com",
                "role": "admin",
                "twofa_enabled": False,
            },
        ):
            denied_login = login_client.post(
                "/CriptoBendicion/admin_login",
                json={"email": "admin@example.com", "password": "password"},
                environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
            )

        self.assertEqual(denied_login.status_code, 403)
        self.assertEqual(denied_login.get_json()["guard"], "authenticator")
        with login_client.session_transaction() as session:
            self.assertNotIn("user_id", session)

        with patch("admin_webserver.login_user", return_value="admin-id"), patch(
            "admin_webserver.is_admin", return_value=True
        ), patch(
            "admin_webserver.get_user_by_id",
            return_value={
                "email": "admin@example.com",
                "role": "admin",
                "twofa_enabled": True,
            },
        ):
            allowed_login = login_client.post(
                "/CriptoBendicion/admin_login",
                json={"email": "admin@example.com", "password": "password"},
                environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
            )

        self.assertEqual(allowed_login.status_code, 200)

    def test_parameter_console_uses_fixed_internal_policy(self) -> None:
        config = default_config()
        config["guards"]["ip"]["allowed_cidrs"] = ["10.0.0.0/8"]
        save_config(config)

        web_client = secure_admin_web.app.test_client()
        api_client = secure_admin_api_server.app.test_client()
        private_page = web_client.get(
            "/guard_parameter.html",
            environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
        )
        private_api = api_client.get(
            "/config/guards",
            environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
        )
        public_page = web_client.get(
            "/guard_parameter.html",
            environ_overrides={"REMOTE_ADDR": "8.8.8.8"},
        )
        self.assertEqual(private_page.status_code, 200)
        self.assertEqual(private_api.status_code, 200)
        private_page.close()

        config["guards"]["ip"]["enabled"] = False
        save_config(config)
        public_page_after_disable = web_client.get(
            "/guard_parameter.html",
            environ_overrides={"REMOTE_ADDR": "8.8.8.8"},
        )
        public_api = api_client.get(
            "/config/guards",
            environ_overrides={"REMOTE_ADDR": "8.8.8.8"},
        )
        spoofed_api = api_client.get(
            "/config/guards",
            headers={"X-Real-IP": "192.168.1.199"},
            environ_overrides={"REMOTE_ADDR": "8.8.8.8"},
        )

        self.assertEqual(public_page.status_code, 403)
        self.assertEqual(public_page_after_disable.status_code, 403)
        self.assertEqual(public_api.status_code, 403)
        self.assertEqual(spoofed_api.status_code, 403)
        self.assertEqual(
            public_api.get_json()["guard"],
            "internal_management",
        )

    def test_parameter_api_validates_and_encrypts_guard_settings(self) -> None:
        broken_config = default_config()
        broken_config["guards"]["email"] = {
            "enabled": True,
            "allowed_emails": [],
        }
        save_config(broken_config)

        client = secure_admin_api_server.app.test_client()
        loaded = client.get(
            "/config/guards",
            environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
        )
        self.assertEqual(loaded.status_code, 200)
        self.assertEqual(
            loaded.get_json()["guards"]["email"]["allowed_emails"],
            [],
        )

        submitted = default_config()["guards"]
        submitted["ip"]["allowed_cidrs"] = [
            "192.168.1.199/24",
            "192.168.1.0/24",
        ]
        submitted["email"] = {
            "enabled": True,
            "allowed_emails": [" Admin@Example.com "],
        }

        response = client.put(
            "/config/guards",
            json={"guards": submitted},
            environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
        )

        self.assertEqual(response.status_code, 200)
        persisted = load_config()["guards"]
        self.assertEqual(
            persisted["ip"]["allowed_cidrs"],
            ["192.168.1.0/24"],
        )
        self.assertEqual(
            persisted["email"]["allowed_emails"],
            ["admin@example.com"],
        )

        config_path = Path(os.environ["SECURE_ADMIN_CONFIG_FILE"])
        self.assertNotIn(b"admin@example.com", config_path.read_bytes())

        invalid = default_config()["guards"]
        invalid["email"]["enabled"] = True
        invalid["email"]["allowed_emails"] = []
        rejected = client.put(
            "/config/guards",
            json={"guards": invalid},
            environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
        )
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(
            load_config()["guards"]["email"]["allowed_emails"],
            ["admin@example.com"],
        )


if __name__ == "__main__":
    unittest.main()
