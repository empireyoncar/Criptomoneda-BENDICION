"use strict";

document.addEventListener("DOMContentLoaded", async () => {
  let status = document.getElementById("emailGuardStatus");
  if (!status) {
    status = document.createElement("p");
    status.id = "emailGuardStatus";
    status.setAttribute("role", "status");
    status.style.cssText = "text-align:center;padding:8px;font-weight:bold";
    document.body.prepend(status);
  }

  try {
    const response = await fetch("/CriptoBendicion/admin_api/guards/email/check", {
      credentials: "include",
      cache: "no-store",
    });
    const result = await response.json();
    if (!response.ok || result.allowed !== true) {
      status.textContent = result.error || "Correo no autorizado.";
      return;
    }
    status.textContent = result.enabled
      ? "Correo autorizado para administración."
      : "La verificación por correo está desactivada.";
  } catch {
    status.textContent = "No se pudo verificar la política de correo.";
  }
});
