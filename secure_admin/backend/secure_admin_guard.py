"""Common fail-closed guard decision helpers."""

from __future__ import annotations

from collections.abc import Mapping
import ipaddress
from typing import Any

from flask import current_app, request

from secure_admin_config import get_trusted_proxy_cidrs
from secure_admin_manager import load_config


def all_guards_pass(results: Mapping[str, object]) -> bool:
    """Approve only a non-empty set of explicit, successful guard results."""
    return bool(results) and all(result is True for result in results.values())


def _client_ip() -> str | None:
    peer_value = request.remote_addr or ""
    try:
        peer = ipaddress.ip_address(peer_value)
        trusted_proxies = tuple(
            ipaddress.ip_network(cidr, strict=False)
            for cidr in get_trusted_proxy_cidrs()
        )
    except ValueError as exc:
        raise RuntimeError("Invalid client or trusted-proxy IP configuration") from exc

    peer_is_trusted = any(
        peer.version == network.version and peer in network
        for network in trusted_proxies
    )
    forwarded_ip = request.headers.get("X-Real-IP", "").strip()
    has_forwarded_headers = bool(
        forwarded_ip or request.headers.get("X-Forwarded-For", "").strip()
    )
    if has_forwarded_headers and not peer_is_trusted:
        return None
    if peer_is_trusted:
        if not forwarded_ip:
            return None
        try:
            return str(ipaddress.ip_address(forwarded_ip))
        except ValueError:
            return None
    return str(peer)


def check_ip_guard() -> tuple[dict[str, Any], int]:
    try:
        config = load_config()
        guards = config.get("guards")
        ip_settings = guards.get("ip") if isinstance(guards, dict) else None
        if not isinstance(ip_settings, dict) or type(ip_settings.get("enabled")) is not bool:
            raise RuntimeError("Encrypted secure_admin config has invalid IP guard settings")

        enabled = ip_settings["enabled"]
        if not enabled:
            return {"guard": "ip", "enabled": False, "allowed": True}, 200

        cidrs = ip_settings.get("allowed_cidrs")
        if not isinstance(cidrs, list) or not all(isinstance(item, str) for item in cidrs):
            raise RuntimeError("Encrypted secure_admin config has invalid allowed_cidrs")
        allowed_networks = tuple(ipaddress.ip_network(cidr, strict=False) for cidr in cidrs)
        client_ip = _client_ip()
        client_address = ipaddress.ip_address(client_ip) if client_ip is not None else None
        allowed = client_address is not None and any(
            client_address.version == network.version and client_address in network
            for network in allowed_networks
        )
    except (OSError, RuntimeError, ValueError) as exc:
        current_app.logger.error("Secure admin IP guard is not configured correctly: %s", exc)
        return {
            "guard": "ip",
            "enabled": True,
            "allowed": False,
            "error": "No se pudo verificar la política de red",
        }, 503

    return {
        "guard": "ip",
        "enabled": True,
        "allowed": allowed,
        "error": None if allowed else "Acceso permitido solo desde una red interna autorizada",
    }, 200 if allowed else 403
