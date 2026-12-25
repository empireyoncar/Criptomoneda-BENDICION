"""Backend entry point for secure_admin."""

import ipaddress

from flask import Flask, current_app, jsonify, request

from secure_admin_config import default_config
from secure_admin_guard import (
    check_ip_guard,
    require_internal_management_access,
)
from secure_admin_manager import load_config, save_config

app = Flask(__name__)

_DEFAULT_GUARDS = default_config()["guards"]


def _normalize_guard_settings(
    guards: object,
    validate_for_save: bool = True,
) -> dict[str, dict[str, object]]:
    if not isinstance(guards, dict) or set(guards) != set(_DEFAULT_GUARDS):
        raise ValueError("Se requiere la configuración de los cuatro guards")

    normalized: dict[str, dict[str, object]] = {}
    for name, defaults in _DEFAULT_GUARDS.items():
        setting = guards.get(name)
        if not isinstance(setting, dict) or type(setting.get("enabled")) is not bool:
            raise ValueError(f"Configuración inválida para el guard {name}")

        result: dict[str, object] = {"enabled": setting["enabled"]}
        if name == "ip":
            cidrs = setting.get("allowed_cidrs")
            if not isinstance(cidrs, list):
                raise ValueError("La lista de redes IP debe ser una lista")
            normalized_cidrs: list[str] = []
            for cidr in cidrs:
                if not isinstance(cidr, str):
                    raise ValueError("Cada red IP debe ser una cadena no vacía")
                cidr_value = cidr.strip()
                if not cidr_value:
                    if validate_for_save:
                        raise ValueError("Cada red IP debe ser una cadena no vacía")
                    continue
                if not validate_for_save:
                    if cidr_value not in normalized_cidrs:
                        normalized_cidrs.append(cidr_value)
                    continue
                try:
                    value = str(ipaddress.ip_network(cidr_value, strict=False))
                except ValueError as exc:
                    raise ValueError(f"Red IP inválida: {cidr}") from exc
                if value not in normalized_cidrs:
                    normalized_cidrs.append(value)
            if validate_for_save and setting["enabled"] and not normalized_cidrs:
                raise ValueError("Añade al menos una red IP antes de activar este guard")
            result["allowed_cidrs"] = normalized_cidrs
        elif name == "email":
            emails = setting.get("allowed_emails")
            if not isinstance(emails, list):
                raise ValueError("La lista de correos debe ser una lista")
            normalized_emails: list[str] = []
            for email in emails:
                if not isinstance(email, str):
                    raise ValueError("Cada correo debe ser una cadena no vacía")
                if not email.strip():
                    if validate_for_save:
                        raise ValueError("Cada correo debe ser una cadena no vacía")
                    continue
                value = email.strip().casefold()
                if value not in normalized_emails:
                    normalized_emails.append(value)
            if validate_for_save and setting["enabled"] and not normalized_emails:
                raise ValueError("Añade al menos un correo antes de activar este guard")
            result["allowed_emails"] = normalized_emails
        elif set(setting) != {"enabled"}:
            raise ValueError(f"Configuración inválida para el guard {name}")

        normalized[name] = result
    return normalized


def _current_guard_settings() -> dict[str, dict[str, object]]:
    config = load_config()
    guards = config.get("guards")
    if not isinstance(guards, dict):
        raise ValueError("La configuración cifrada de guards es inválida")

    merged = {}
    for name, defaults in _DEFAULT_GUARDS.items():
        existing = guards.get(name, defaults)
        if not isinstance(existing, dict):
            raise ValueError(f"Configuración inválida para el guard {name}")
        setting = dict(defaults)
        setting.update(existing)
        merged[name] = setting
    return _normalize_guard_settings(merged, validate_for_save=False)


@app.get("/health")
def health():
    return jsonify({"service": "secure_admin_api", "status": "ok"}), 200


@app.get("/guards/ip/check")
def check_ip():
    result, status_code = check_ip_guard()
    return jsonify(result), status_code


@app.get("/config/guards")
@require_internal_management_access
def get_guard_settings():
    try:
        guards = _current_guard_settings()
    except (OSError, RuntimeError, ValueError) as exc:
        current_app.logger.error("Could not load Secure Admin guard settings: %s", exc)
        return jsonify({"error": "No se pudo leer la configuración de seguridad"}), 503
    return jsonify({"guards": guards}), 200


@app.put("/config/guards")
@require_internal_management_access
def update_guard_settings():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) != {"guards"}:
        return jsonify({"error": "Solicitud de configuración inválida"}), 400
    try:
        normalized = _normalize_guard_settings(payload["guards"])
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    try:
        config = load_config()
        guards = config.get("guards")
        if guards is None:
            guards = {}
        if not isinstance(guards, dict):
            raise ValueError("La configuración cifrada de guards es inválida")
        for name, setting in normalized.items():
            existing = guards.get(name)
            merged = dict(existing) if isinstance(existing, dict) else {}
            merged.update(setting)
            guards[name] = merged
        config["guards"] = guards
        save_config(config)
    except (OSError, RuntimeError, ValueError) as exc:
        current_app.logger.error("Could not save Secure Admin guard settings: %s", exc)
        return jsonify({"error": "No se pudo guardar la configuración cifrada"}), 503

    return jsonify({"ok": True, "guards": normalized}), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5023, debug=False)
