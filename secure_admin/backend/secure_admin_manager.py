"""Encrypted persistence and retrieval for secure_admin settings."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from secure_admin_config import default_config, get_config_file, get_config_key


def _cipher() -> Fernet:
    try:
        return Fernet(get_config_key().encode("ascii"))
    except (UnicodeEncodeError, ValueError) as exc:
        raise RuntimeError("SECURE_ADMIN_CONFIG_KEY is not a valid Fernet key") from exc


def load_config() -> dict[str, Any]:
    path = get_config_file()
    if not path.exists():
        config = default_config()
        save_config(config)
        return config

    encrypted = path.read_bytes()
    try:
        plaintext = _cipher().decrypt(encrypted)
    except InvalidToken as exc:
        raise RuntimeError("Secure admin config cannot be decrypted; check its key and integrity") from exc

    try:
        config = json.loads(plaintext.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("Secure admin config has invalid JSON") from exc

    if not isinstance(config, dict):
        raise RuntimeError("Secure admin config must contain a JSON object")
    return config


def save_config(config: dict[str, Any]) -> None:
    if not isinstance(config, dict):
        raise ValueError("Secure admin config must be a dictionary")

    path = get_config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    encrypted = _cipher().encrypt(
        json.dumps(config, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    )

    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp_file:
            temp_path = Path(temp_file.name)
            temp_file.write(encrypted)
            temp_file.flush()
            os.fsync(temp_file.fileno())
        if os.name != "nt":
            temp_path.chmod(0o600)
        os.replace(temp_path, path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()
