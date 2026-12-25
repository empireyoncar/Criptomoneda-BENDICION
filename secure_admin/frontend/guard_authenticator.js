"use strict";

document.addEventListener("DOMContentLoaded", async () => {
  let status = document.getElementById("authenticatorGuardStatus");
  if (!status) {
    status = document.createElement("p");
    status.id = "authenticatorGuardStatus";
    status.setAttribute("role", "status");
    status.style.cssText = "text-align:center;padding:8px;font-weight:bold";
    document.body.prepend(status);
  }

  try {
    const response = await fetch(
      "/CriptoBendicion/admin_api/guards/authenticator/check",
      {
        credentials: "include",
        cache: "no-store",
      },
    );
    const result = await response.json();
    if (!response.ok || result.allowed !== true) {
      status.textContent =
        result.error || "No se pudo verificar el estado del autenticador.";
      return;
    }
    status.textContent = result.enabled
      ? "La cuenta tiene la verificación 2FA activada."
      : "La verificación del autenticador está desactivada.";
  } catch {
    status.textContent = "No se pudo verificar la política del autenticador.";
  }
});
