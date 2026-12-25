"use strict";

document.addEventListener("DOMContentLoaded", async () => {
  let status = document.getElementById("ipGuardStatus");
  if (!status) {
    status = document.createElement("p");
    status.id = "ipGuardStatus";
    status.setAttribute("role", "status");
    status.style.cssText = "text-align:center;padding:8px;font-weight:bold";
    document.body.prepend(status);
  }

  try {
    const response = await fetch("/CriptoBendicion/secure_admin_api/guards/ip/check", {
      credentials: "include",
      cache: "no-store",
    });
    const result = await response.json();
    if (!response.ok || result.allowed !== true) {
      status.textContent = result.error || "Acceso denegado por la política de red.";
      return;
    }
    status.textContent = result.enabled
      ? "Acceso desde una red autorizada."
      : "La verificación de IP está desactivada.";
  } catch {
    status.textContent = "No se pudo verificar la política de red.";
  }
});
