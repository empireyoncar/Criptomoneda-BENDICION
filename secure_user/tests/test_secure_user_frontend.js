"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const frontendDir = path.resolve(__dirname, "..", "frontend");
const scripts = [
  "secure_user_session.js",
  "secure_user_access.js",
  "guard_user.js",
];

function createGuard(fetchMock) {
  const values = new Map();
  const window = {
    location: {
      href: "",
      pathname: "/wallet",
      search: "?tab=1",
    },
  };
  const localStorage = {
    getItem: (key) => values.get(key) || null,
    setItem: (key, value) => values.set(key, String(value)),
    removeItem: (key) => values.delete(key),
  };
  const context = vm.createContext({ window, localStorage, fetch: fetchMock });

  scripts.forEach((script) => {
    vm.runInContext(
      fs.readFileSync(path.join(frontendDir, script), "utf8"),
      context,
      { filename: script },
    );
  });

  return { guard: window.SECURE_USER_GUARD, localStorage, window };
}

function jsonResponse(data, ok = true) {
  return {
    ok,
    json: () => Promise.resolve(data),
  };
}

test("login posts TOTP and stores the authenticated user", async () => {
  let request;
  const { guard, localStorage } = createGuard((url, options) => {
    request = { url, options };
    return Promise.resolve(jsonResponse({ user_id: "user-1" }));
  });

  await guard.login("user@example.com", "password", "123456");

  assert.equal(request.url, "/CriptoBendicion/secure_user_api/login");
  assert.deepEqual(JSON.parse(request.options.body), {
    email: "user@example.com",
    password: "password",
    otp: "123456",
  });
  assert.equal(localStorage.getItem("user_id"), "user-1");
});

test("admin navigation rejects a non-admin account", async () => {
  const { guard, window } = createGuard(() =>
    Promise.resolve(jsonResponse({ user_id: "user-1" })),
  );

  assert.equal(await guard.requireAdminAsync(), "");
  assert.equal(window.location.href, "/CriptoBendicion/admin/login");
});

test("untrusted SSH device is redirected with the current destination", async () => {
  const { guard, window } = createGuard(() =>
    Promise.resolve(
      jsonResponse({
        user_id: "user-1",
        ssh_configured: true,
        device_trusted: false,
      }),
    ),
  );

  assert.equal(await guard.requireActivatedAsync(), "");
  assert.equal(
    window.location.href,
    "/CriptoBendicion/ssh?next=%2Fwallet%3Ftab%3D1",
  );
});
