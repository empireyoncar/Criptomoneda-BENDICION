"""Foundation tests for secure_admin configuration and service entry points."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet
from flask import Flask

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

import secure_admin_manager
from secure_admin_config import default_config
from secure_admin_guard import (
    check_authenticator_guard,
    check_email_guard,
    check_ssh_guard,
    require_ip_guard,
)
from secure_admin_server import app as api_app
from secure_admin_webserver import app as web_app


class SecureAdminFoundationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_file = Path(self.temp_dir.name) / "config.enc"
        self.environment = patch.dict(
            os.environ,
            {
                "SECURE_ADMIN_CONFIG_KEY": Fernet.generate_key().decode("ascii"),
                "SECURE_ADMIN_CONFIG_FILE": str(self.config_file),
                "SECURE_ADMIN_TRUSTED_PROXY_CIDRS": "172.18.0.1/32",
            },
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.addCleanup(self.temp_dir.cleanup)

    def test_encrypted_config_round_trip_and_ciphertext_at_rest(self) -> None:
        config_key = Fernet.generate_key().decode("ascii")
        with tempfile.TemporaryDirectory() as temp_dir:
            config_file = Path(temp_dir) / "config.enc"
            with patch.dict(
                os.environ,
                {
                    "SECURE_ADMIN_CONFIG_KEY": config_key,
                    "SECURE_ADMIN_CONFIG_FILE": str(config_file),
                },
            ):
                settings = {"guards": {"ip": {"enabled": True}}}
                secure_admin_manager.save_config(settings)

                self.assertEqual(secure_admin_manager.load_config(), settings)
                self.assertNotIn(b'"enabled"', config_file.read_bytes())

    def test_missing_config_is_initialized_encrypted_with_internal_ip_guard(self) -> None:
        self.assertEqual(secure_admin_manager.load_config(), default_config())
        self.assertTrue(self.config_file.is_file())
        self.assertNotIn(b'"allowed_cidrs"', self.config_file.read_bytes())

    def test_email_guard_compares_allowlisted_addresses_case_insensitively(self) -> None:
        config = default_config()
        config["guards"]["email"] = {
            "enabled": True,
            "allowed_emails": ["Admin@Example.com"],
        }
        secure_admin_manager.save_config(config)

        allowed, allowed_status = check_email_guard(" admin@example.COM ")
        denied, denied_status = check_email_guard("other@example.com")

        self.assertEqual(allowed_status, 200)
        self.assertTrue(allowed["allowed"])
        self.assertEqual(denied_status, 403)
        self.assertFalse(denied["allowed"])

    def test_missing_email_guard_settings_are_disabled_for_existing_configs(self) -> None:
        secure_admin_manager.save_config({"guards": {"ip": {"enabled": True}}})

        result, status_code = check_email_guard("admin@example.com")

        self.assertEqual(status_code, 200)
        self.assertFalse(result["enabled"])
        self.assertTrue(result["allowed"])

    def test_ssh_guard_requires_configured_key_and_trusted_device_when_enabled(self) -> None:
        config = default_config()
        config["guards"]["ssh"]["enabled"] = True
        secure_admin_manager.save_config(config)

        unconfigured, unconfigured_status = check_ssh_guard(False, True)
        untrusted, untrusted_status = check_ssh_guard(True, False)
        trusted, trusted_status = check_ssh_guard(True, True)

        self.assertEqual(unconfigured_status, 403)
        self.assertFalse(unconfigured["allowed"])
        self.assertEqual(untrusted_status, 403)
        self.assertFalse(untrusted["allowed"])
        self.assertEqual(trusted_status, 200)
        self.assertTrue(trusted["allowed"])

    def test_disabled_ssh_guard_does_not_query_device_trust(self) -> None:
        config = default_config()
        secure_admin_manager.save_config(config)

        result, status_code = check_ssh_guard(False, lambda: self.fail("unexpected device lookup"))

        self.assertEqual(status_code, 200)
        self.assertFalse(result["enabled"])
        self.assertTrue(result["allowed"])

    def test_authenticator_guard_requires_2fa_activation_only_when_enabled(self) -> None:
        secure_admin_manager.save_config({"guards": {"ip": {"enabled": True}}})
        legacy_result, legacy_status = check_authenticator_guard(False)

        self.assertEqual(legacy_status, 200)
        self.assertFalse(legacy_result["enabled"])

        config = default_config()
        config["guards"]["authenticator"]["enabled"] = True
        secure_admin_manager.save_config(config)

        unconfigured, unconfigured_status = check_authenticator_guard(False)
        configured, configured_status = check_authenticator_guard(True)

        self.assertEqual(unconfigured_status, 403)
        self.assertFalse(unconfigured["allowed"])
        self.assertEqual(configured_status, 200)
        self.assertTrue(configured["allowed"])

    def test_config_without_encryption_key_fails_explicitly(self) -> None:
        with patch.dict(os.environ, {"SECURE_ADMIN_CONFIG_KEY": ""}):
            with self.assertRaisesRegex(RuntimeError, "SECURE_ADMIN_CONFIG_KEY"):
                secure_admin_manager._cipher()

    def test_ip_guard_decorator_protects_each_route_independently(self) -> None:
        app = Flask(__name__)

        @app.get("/admin")
        @require_ip_guard
        def admin_page():
            return "admin page"

        client = app.test_client()
        allowed = client.get(
            "/admin",
            environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
        )
        denied = client.get(
            "/admin",
            environ_overrides={"REMOTE_ADDR": "8.8.8.8"},
        )

        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(denied.get_json()["guard"], "ip")

    def test_ip_guard_allows_private_and_denies_public_ip(self) -> None:
        client = api_app.test_client()
        private_response = client.get(
            "/guards/ip/check",
            environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
        )
        public_response = client.get(
            "/guards/ip/check",
            environ_overrides={"REMOTE_ADDR": "8.8.8.8"},
        )

        self.assertEqual(private_response.status_code, 200)
        self.assertTrue(private_response.get_json()["allowed"])
        self.assertEqual(public_response.status_code, 403)
        self.assertFalse(public_response.get_json()["allowed"])

    def test_ip_guard_accepts_forwarded_ip_only_from_trusted_proxy(self) -> None:
        response = api_app.test_client().get(
            "/guards/ip/check",
            headers={
                "X-Real-IP": "192.168.1.199",
                "X-Forwarded-For": "192.168.1.199",
            },
            environ_overrides={"REMOTE_ADDR": "172.18.0.1"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["allowed"])

    def test_ip_guard_rejects_spoofed_forwarded_ip_from_untrusted_peer(self) -> None:
        response = api_app.test_client().get(
            "/guards/ip/check",
            headers={"X-Real-IP": "192.168.1.199"},
            environ_overrides={"REMOTE_ADDR": "8.8.8.8"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(response.get_json()["allowed"])

    def test_frontend_is_denied_server_side_for_public_ip(self) -> None:
        response = web_app.test_client().get(
            "/",
            environ_overrides={"REMOTE_ADDR": "8.8.8.8"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(response.get_json()["allowed"])

    def test_ip_toggle_can_disable_ip_policy(self) -> None:
        config = default_config()
        config["guards"]["ip"]["enabled"] = False
        secure_admin_manager.save_config(config)
        response = api_app.test_client().get(
            "/guards/ip/check",
            environ_overrides={"REMOTE_ADDR": "8.8.8.8"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["allowed"])
        self.assertFalse(response.get_json()["enabled"])

    def test_service_health_endpoints(self) -> None:
        api_response = api_app.test_client().get("/health")
        web_client = web_app.test_client()
        web_health_response = web_client.get(
            "/health",
            environ_overrides={"REMOTE_ADDR": "8.8.8.8"},
        )
        index_response = web_client.get(
            "/",
            environ_overrides={"REMOTE_ADDR": "192.168.1.199"},
        )
        try:
            self.assertEqual(api_response.status_code, 200)
            self.assertEqual(web_health_response.status_code, 200)
            self.assertEqual(index_response.status_code, 200)
        finally:
            api_response.close()
            web_health_response.close()
            index_response.close()


if __name__ == "__main__":
    unittest.main()
