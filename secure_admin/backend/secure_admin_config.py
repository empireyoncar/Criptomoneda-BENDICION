"""Runtime settings for the secure_admin module."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any


DEFAULT_ALLOWED_CIDRS = (
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
)


def default_config() -> dict[str, Any]:
    return {
        "guards": {
            "ip": {
                "enabled": True,
                "allowed_cidrs": list(DEFAULT_ALLOWED_CIDRS),
            },
            "email": {
                "enabled": False,
                "allowed_emails": [],
            },
            "ssh": {
                "enabled": False,
            },
            "authenticator": {
                "enabled": False,
            },
        }
    }


def get_config_file() -> Path:
    return Path(os.getenv("SECURE_ADMIN_CONFIG_FILE", "/data/secure_admin/config.enc"))


def get_config_key() -> str:
    key = os.getenv("SECURE_ADMIN_CONFIG_KEY", "").strip()
    if not key:
        raise RuntimeError("SECURE_ADMIN_CONFIG_KEY must be configured outside the repository")
    return key


def get_trusted_proxy_cidrs() -> tuple[str, ...]:
    value = os.getenv("SECURE_ADMIN_TRUSTED_PROXY_CIDRS", "")
    return tuple(cidr.strip() for cidr in value.split(",") if cidr.strip())
