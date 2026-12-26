"""Compatibility and authentication-flow tests for Secure User."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "secure_user" / "backend"
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(ROOT_DIR / "usuarios" / "backend"))

import secure_user_2fa
import secure_user_credentials
import secure_user_database
import secure_user_manager
import secure_user_oauth
import secure_user_server
import secure_user_session
import secure_user_verify
import secure_user_webserver
import usuarios_webserver


class SecureUserApiTests(unittest.TestCase):
    def test_manager_facade_exports_shared_backend_helpers(self) -> None:
        self.assertIs(secure_user_manager.run_query, secure_user_database.run_query)
        self.assertIs(secure_user_manager._verify_totp, secure_user_credentials._verify_totp)
        self.assertIs(secure_user_manager._require_auth, secure_user_session._require_auth)
        self.assertIs(
            secure_user_manager._exchange_google_code,
            secure_user_oauth._exchange_google_code,
        )

    def test_oauth_http_calls_are_available_through_manager(self) -> None:
        token_response = Mock()
        token_response.json.return_value = {"access_token": "google-token"}
        info_response = Mock()
        info_response.json.return_value = {"id": "google-1"}
        with patch(
            "secure_user_oauth.google_requests.post",
            return_value=token_response,
        ) as post, patch(
            "secure_user_oauth.google_requests.get",
            return_value=info_response,
        ) as get:
            access_token = secure_user_manager._exchange_google_code("code")
            profile = secure_user_manager._fetch_google_userinfo(access_token)

        self.assertEqual(access_token, "google-token")
        self.assertEqual(profile, {"id": "google-1"})
        self.assertEqual(post.call_args.kwargs["timeout"], 10)
        self.assertEqual(get.call_args.kwargs["headers"]["Authorization"], "Bearer google-token")

    def test_existing_authentication_routes_keep_their_paths_and_methods(self) -> None:
        routes = {
            (rule.rule, method)
            for rule in secure_user_server.app.url_map.iter_rules()
            for method in rule.methods - {"HEAD", "OPTIONS"}
        }
        expected = {
            ("/seguridad/login", "POST"),
            ("/seguridad/me", "GET"),
            ("/seguridad/refresh", "POST"),
            ("/seguridad/logout", "POST"),
            ("/seguridad/profile/complete", "POST"),
            ("/seguridad/2fa/status", "GET"),
            ("/seguridad/2fa/setup", "POST"),
            ("/seguridad/2fa/enable", "POST"),
            ("/seguridad/2fa/disable", "POST"),
            ("/seguridad/ssh/status", "GET"),
            ("/seguridad/ssh/generate", "POST"),
            ("/seguridad/ssh/verify", "POST"),
            ("/seguridad/admin/reset-security/<user_id>", "POST"),
            ("/seguridad/auth/google", "GET"),
            ("/seguridad/auth/google/callback", "GET"),
        }

        self.assertTrue(expected.issubset(routes))

    def test_login_requires_totp_before_issuing_session(self) -> None:
        client = secure_user_server.app.test_client()
        with patch(
            "secure_user_verify._lookup_user",
            return_value={
                "id": "user-1",
                "fullname": "Test",
                "email": "user@example.com",
                "role": "user",
                "twofa_enabled": True,
            },
        ), patch(
            "secure_user_verify._verify_password_and_upgrade_if_needed",
            return_value=True,
        ):
            response = client.post(
                "/seguridad/login",
                json={"email": "user@example.com", "password": "valid-password"},
            )

        self.assertEqual(response.status_code, 401)
        self.assertTrue(response.get_json()["requires_2fa"])
        self.assertNotIn("session_token", response.headers.get("Set-Cookie", ""))

    def test_unauthenticated_status_routes_remain_protected(self) -> None:
        client = secure_user_server.app.test_client()

        twofa_status = client.get("/seguridad/2fa/status")
        ssh_status = client.get("/seguridad/ssh/status")
        profile_status = client.get("/seguridad/me")

        self.assertEqual(twofa_status.status_code, 401)
        self.assertEqual(ssh_status.status_code, 401)
        self.assertEqual(profile_status.status_code, 401)

    def test_secure_user_assets_and_security_pages_are_available(self) -> None:
        client = secure_user_webserver.app.test_client()
        shared_web_client = usuarios_webserver.app.test_client()

        twofa_page = client.get("/verificacion")
        ssh_page = client.get("/ssh")
        session_script = client.get("/secure_user_session.js")
        access_script = client.get("/secure_user_access.js")
        guard_script = client.get("/guard_user.js")
        vendor_script = client.get("/vendor/elliptic.min.js")
        crypto_vendor_script = client.get("/vendor/crypto-js.min.js")
        unknown_script = client.get("/not-allowed.js")
        removed_legacy_guard = client.get("/seguridad/guard.js")
        shared_twofa_page = shared_web_client.get("/verificacion")
        shared_ssh_page = shared_web_client.get("/ssh")

        self.assertEqual(twofa_page.status_code, 200)
        self.assertEqual(ssh_page.status_code, 200)
        self.assertEqual(session_script.status_code, 200)
        self.assertEqual(access_script.status_code, 200)
        self.assertEqual(guard_script.status_code, 200)
        self.assertEqual(vendor_script.status_code, 200)
        self.assertEqual(crypto_vendor_script.status_code, 200)
        self.assertEqual(unknown_script.status_code, 404)
        self.assertEqual(removed_legacy_guard.status_code, 404)
        self.assertEqual(shared_twofa_page.status_code, 200)
        self.assertEqual(shared_ssh_page.status_code, 200)
        self.assertIn(b"Verificaci", twofa_page.data)
        self.assertIn(b"Clave SSH", ssh_page.data)
        self.assertIn(b"SECURE_USER_GUARD", guard_script.data)
        for response in (
            twofa_page,
            ssh_page,
            session_script,
            access_script,
            guard_script,
            vendor_script,
            crypto_vendor_script,
            unknown_script,
            removed_legacy_guard,
            shared_twofa_page,
            shared_ssh_page,
        ):
            response.close()

    def test_2fa_enable_rejects_invalid_totp_without_database_write(self) -> None:
        client = secure_user_server.app.test_client()
        with patch(
            "secure_user_2fa._require_auth",
            return_value=({"sub": "user-1"}, None),
        ), patch(
            "secure_user_2fa._lookup_user_by_id",
            return_value={"twofa_secret": "secret", "email": "user@example.com"},
        ), patch("secure_user_2fa._verify_totp", return_value=False), patch(
            "secure_user_2fa.db_transaction"
        ) as transaction:
            response = client.post(
                "/seguridad/2fa/enable",
                json={"code": "000000"},
            )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "Código inválido")
        transaction.assert_not_called()


if __name__ == "__main__":
    unittest.main()
