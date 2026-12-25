"use strict";

document.addEventListener("DOMContentLoaded", async () => {
  let status = document.getElementById("sshGuardStatus");
  if (!status) {
    status = document.createElement("p");
    status.id = "sshGuardStatus";
    status.setAttribute("role", "status");
    status.style.cssText = "text-align:center;padding:8px;font-weight:bold";
    document.body.prepend(status);
  }

  try {
    const response = await fetch("/CriptoBendicion/admin_api/guards/ssh/check", {
      credentials: "include",
      cache: "no-store",
    });
    const result = await response.json();
    if (!response.ok || result.allowed !== true) {
      status.textContent = result.error || "No se pudo verificar la clave SSH.";
      return;
    }
    status.textContent = result.enabled
      ? "Clave SSH configurada y dispositivo verificado."
      : "La verificación SSH está desactivada.";
  } catch {
    status.textContent = "No se pudo verificar la política SSH.";
  }
});
