"""Common fail-closed guard decision helpers."""

from __future__ import annotations

from functools import wraps
import ipaddress
from typing import Any, Callable

from flask import current_app, jsonify, request

from secure_admin_config import DEFAULT_ALLOWED_CIDRS, get_trusted_proxy_cidrs
from secure_admin_manager import load_config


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


def require_ip_guard(func):
    """Apply the IP policy to one route without combining other guard checks."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        result, status_code = check_ip_guard()
        if status_code != 200:
            return jsonify(result), status_code
        return func(*args, **kwargs)

    return wrapper


def check_internal_management_access() -> tuple[dict[str, Any], int]:
    try:
        client_ip = _client_ip()
        client_address = ipaddress.ip_address(client_ip) if client_ip else None
        internal_networks = tuple(
            ipaddress.ip_network(cidr) for cidr in DEFAULT_ALLOWED_CIDRS
        )
        allowed = client_address is not None and any(
            client_address.version == network.version and client_address in network
            for network in internal_networks
        )
    except (RuntimeError, ValueError) as exc:
        current_app.logger.error("Secure admin internal access check failed: %s", exc)
        return {
            "guard": "internal_management",
            "enabled": True,
            "allowed": False,
            "error": "No se pudo verificar el acceso interno",
        }, 503

    return {
        "guard": "internal_management",
        "enabled": True,
        "allowed": allowed,
        "error": None if allowed else "Esta configuración solo está disponible desde una red interna",
    }, 200 if allowed else 403


def require_internal_management_access(func):
    """Keep the management surface private even when the configurable IP guard is off."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        result, status_code = check_internal_management_access()
        if status_code != 200:
            return jsonify(result), status_code
        return func(*args, **kwargs)

    return wrapper


def check_email_guard(email: str | None) -> tuple[dict[str, Any], int]:
    try:
        config = load_config()
        guards = config.get("guards")
        email_settings = guards.get("email") if isinstance(guards, dict) else None
        if email_settings is None:
            return {"guard": "email", "enabled": False, "allowed": True}, 200
        if not isinstance(email_settings, dict) or type(email_settings.get("enabled")) is not bool:
            raise RuntimeError("Encrypted secure_admin config has invalid email guard settings")

        enabled = email_settings["enabled"]
        if not enabled:
            return {"guard": "email", "enabled": False, "allowed": True}, 200

        allowed_emails = email_settings.get("allowed_emails")
        if (
            not isinstance(allowed_emails, list)
            or not allowed_emails
            or not all(isinstance(item, str) and item.strip() for item in allowed_emails)
        ):
            raise RuntimeError("Encrypted secure_admin config has invalid allowed_emails")
        normalized_allowlist = {item.strip().casefold() for item in allowed_emails}
    except (OSError, RuntimeError, ValueError) as exc:
        current_app.logger.error("Secure admin email guard is not configured correctly: %s", exc)
        return {
            "guard": "email",
            "enabled": True,
            "allowed": False,
            "error": "No se pudo verificar la política de correo",
        }, 503

    normalized_email = email.strip().casefold() if isinstance(email, str) else ""
    allowed = bool(normalized_email and normalized_email in normalized_allowlist)
    return {
        "guard": "email",
        "enabled": True,
        "allowed": allowed,
        "error": None if allowed else "El correo no está autorizado para acceder al panel administrativo",
    }, 200 if allowed else 403


def check_ssh_guard(
    key_configured: bool,
    device_trusted: bool | Callable[[], bool],
) -> tuple[dict[str, Any], int]:
    try:
        config = load_config()
        guards = config.get("guards")
        ssh_settings = guards.get("ssh") if isinstance(guards, dict) else None
        if ssh_settings is None:
            return {
                "guard": "ssh",
                "enabled": False,
                "allowed": True,
                "configured": key_configured,
                "device_trusted": None,
            }, 200
        if not isinstance(ssh_settings, dict) or type(ssh_settings.get("enabled")) is not bool:
            raise RuntimeError("Encrypted secure_admin config has invalid SSH guard settings")

        enabled = ssh_settings["enabled"]
        if not enabled:
            return {
                "guard": "ssh",
                "enabled": False,
                "allowed": True,
                "configured": key_configured,
                "device_trusted": None,
            }, 200
    except (OSError, RuntimeError, ValueError) as exc:
        current_app.logger.error("Secure admin SSH guard is not configured correctly: %s", exc)
        return {
            "guard": "ssh",
            "enabled": True,
            "allowed": False,
            "error": "No se pudo verificar la política SSH",
        }, 503

    if not key_configured:
        trusted = False
    elif callable(device_trusted):
        trusted = device_trusted()
    else:
        trusted = bool(device_trusted)
    allowed = key_configured and trusted
    return {
        "guard": "ssh",
        "enabled": True,
        "allowed": allowed,
        "configured": key_configured,
        "device_trusted": trusted,
        "error": (
            None
            if allowed
            else "Configura una clave SSH para la cuenta admin"
            if not key_configured
            else "Verifica este dispositivo con tu clave privada SSH"
        ),
    }, 200 if allowed else 403


def check_authenticator_guard(twofa_enabled: bool) -> tuple[dict[str, Any], int]:
    try:
        config = load_config()
        guards = config.get("guards")
        settings = guards.get("authenticator") if isinstance(guards, dict) else None
        if settings is None:
            return {
                "guard": "authenticator",
                "enabled": False,
                "allowed": True,
                "configured": twofa_enabled,
            }, 200
        if not isinstance(settings, dict) or type(settings.get("enabled")) is not bool:
            raise RuntimeError("Encrypted secure_admin config has invalid authenticator guard settings")

        enabled = settings["enabled"]
        if not enabled:
            return {
                "guard": "authenticator",
                "enabled": False,
                "allowed": True,
                "configured": twofa_enabled,
            }, 200
    except (OSError, RuntimeError, ValueError) as exc:
        current_app.logger.error("Secure admin authenticator guard is not configured correctly: %s", exc)
        return {
            "guard": "authenticator",
            "enabled": True,
            "allowed": False,
            "error": "No se pudo verificar la política del autenticador",
        }, 503

    return {
        "guard": "authenticator",
        "enabled": True,
        "allowed": bool(twofa_enabled),
        "configured": bool(twofa_enabled),
        "error": (
            None
            if twofa_enabled
            else "Activa la verificación 2FA en tu cuenta antes de acceder al panel administrativo"
        ),
    }, 200 if twofa_enabled else 403
