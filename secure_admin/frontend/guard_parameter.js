"use strict";

const settingsForm = document.getElementById("settingsForm");
const message = document.getElementById("message");
const saveButton = document.getElementById("saveButton");
const internalStatus = document.getElementById("internalStatus");
let currentGuards;

function showMessage(text, isError) {
  message.textContent = text;
  message.style.color = isError ? "#ff6b6b" : "#7bd88f";
}

function linesFrom(text) {
  return text
    .split(/\r?\n/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function readForm() {
  return {
    ip: {
      enabled: document.getElementById("ipEnabled").checked,
      allowed_cidrs: linesFrom(document.getElementById("allowedCidrs").value),
    },
    email: {
      enabled: document.getElementById("emailEnabled").checked,
      allowed_emails: linesFrom(document.getElementById("allowedEmails").value),
    },
    ssh: {
      enabled: document.getElementById("sshEnabled").checked,
    },
    authenticator: {
      enabled: document.getElementById("authenticatorEnabled").checked,
    },
  };
}

function populateForm(guards) {
  document.getElementById("ipEnabled").checked = guards.ip.enabled;
  document.getElementById("allowedCidrs").value =
    guards.ip.allowed_cidrs.join("\n");
  document.getElementById("emailEnabled").checked = guards.email.enabled;
  document.getElementById("allowedEmails").value =
    guards.email.allowed_emails.join("\n");
  document.getElementById("sshEnabled").checked = guards.ssh.enabled;
  document.getElementById("authenticatorEnabled").checked =
    guards.authenticator.enabled;
}

document.addEventListener("DOMContentLoaded", async () => {
  try {
    const response = await fetch(
      "/CriptoBendicion/secure_admin_api/config/guards",
      { cache: "no-store" },
    );
    const result = await response.json();
    if (!response.ok || !result.guards) {
      throw new Error(result.error || "No se pudo cargar la configuración.");
    }
    currentGuards = result.guards;
    populateForm(currentGuards);
    internalStatus.textContent = "Acceso desde una red interna confirmado.";
    settingsForm.hidden = false;
  } catch (error) {
    internalStatus.textContent = "No se pudo cargar la configuración.";
    showMessage(error.message, true);
  }
});

settingsForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const guards = readForm();
  const disablingGuard = Object.keys(guards).some(
    (name) => currentGuards[name].enabled && !guards[name].enabled,
  );
  if (
    disablingGuard &&
    !window.confirm("Vas a desactivar uno o más guards. ¿Deseas continuar?")
  ) {
    return;
  }

  saveButton.disabled = true;
  showMessage("Guardando configuración cifrada...", false);
  try {
    const response = await fetch(
      "/CriptoBendicion/secure_admin_api/config/guards",
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({ guards }),
      },
    );
    const result = await response.json();
    if (!response.ok || result.ok !== true) {
      throw new Error(result.error || "No se pudo guardar la configuración.");
    }
    currentGuards = result.guards;
    populateForm(currentGuards);
    showMessage("Configuración guardada cifrada.", false);
  } catch (error) {
    showMessage(error.message, true);
  } finally {
    saveButton.disabled = false;
  }
});
