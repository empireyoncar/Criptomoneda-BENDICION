"use strict";

(function () {
  var session = window.SECURE_USER_SESSION;

  if (!session) {
    throw new Error("secure_user_session.js debe cargarse antes de secure_user_access.js");
  }

  function normalizeId(value) {
    return String(value || "").trim().toLowerCase();
  }

  function requireAdmin(options) {
    var config = options || {};
    var adminLoginPath = config.adminLoginPath || "/CriptoBendicion/admin/login";
    var userLoginPath = config.userLoginPath || "/CriptoBendicion/login";
    var allowedAdminIds = (
      config.allowedAdminIds || [
        "1ef26f78-e300-46f7-afca-d620376b8b90",
        "jonatan Antonio Salazar Gil",
      ]
    ).map(normalizeId);

    var userId = session.requireLogin({ loginPath: userLoginPath });
    if (!userId) return "";
    if (!allowedAdminIds.includes(normalizeId(userId))) {
      window.location.href = adminLoginPath;
      return "";
    }
    return userId;
  }

  function requireAdminAsync(options) {
    var config = options || {};
    var adminLoginPath = config.adminLoginPath || "/CriptoBendicion/admin/login";
    var userLoginPath = config.userLoginPath || "/CriptoBendicion/login";
    var allowedAdminIds = (
      config.allowedAdminIds || [
        "1ef26f78-e300-46f7-afca-d620376b8b90",
        "jonatan Antonio Salazar Gil",
      ]
    ).map(normalizeId);

    return session.requireLoginAsync({ loginPath: userLoginPath }).then(function (userId) {
      if (!userId) return "";
      if (!allowedAdminIds.includes(normalizeId(userId))) {
        window.location.href = adminLoginPath;
        return "";
      }
      return userId;
    });
  }

  function requireActivatedAsync(options) {
    var config = options || {};
    var loginPath = config.loginPath || "/CriptoBendicion/login";
    var sshPath = config.sshPath || "/CriptoBendicion/ssh";

    return session.refreshMe().then(function (data) {
      if (!data) {
        localStorage.removeItem("user_id");
        window.location.href = loginPath;
        return "";
      }
      if (data.ssh_configured && !data.device_trusted) {
        var currentPath = window.location.pathname + window.location.search;
        window.location.href = sshPath + "?next=" + encodeURIComponent(currentPath);
        return "";
      }
      return data.user_id;
    });
  }

  window.SECURE_USER_ACCESS = {
    requireAdmin: requireAdmin,
    requireAdminAsync: requireAdminAsync,
    requireActivatedAsync: requireActivatedAsync,
  };
})();
