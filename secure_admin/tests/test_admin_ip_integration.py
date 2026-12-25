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


class AdministratorIPGuardIntegrationTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
