"use strict";

(function () {
  var API = "/CriptoBendicion/secure_user_api";
  var meCache = null;

  function redirectTo(path) {
    window.location.href = path;
  }

  function fetchMe() {
    if (meCache) return Promise.resolve(meCache);
    return fetch(API + "/me", {
      method: "GET",
      credentials: "include",
    })
      .then(function (response) {
        if (!response.ok) return null;
        return response.json();
      })
      .then(function (data) {
        if (data && data.user_id) {
          meCache = data;
          localStorage.setItem("user_id", data.user_id);
          return data;
        }
        return null;
      })
      .catch(function () {
        return null;
      });
  }

  function requireLogin(options) {
    var config = options || {};
    var loginPath = config.loginPath || "/CriptoBendicion/login";
    var userId = String(localStorage.getItem("user_id") || "").trim();
    if (!userId) {
      redirectTo(loginPath);
      return "";
    }
    fetchMe();
    return userId;
  }

  function requireLoginAsync(options) {
    var config = options || {};
    var loginPath = config.loginPath || "/CriptoBendicion/login";
    return fetchMe().then(function (data) {
      if (!data) {
        localStorage.removeItem("user_id");
        redirectTo(loginPath);
        return "";
      }
      return data.user_id;
    });
  }

  function logout(redirectPath) {
    meCache = null;
    localStorage.removeItem("user_id");
    return fetch(API + "/logout", {
      method: "POST",
      credentials: "include",
    }).finally(function () {
      redirectTo(redirectPath || "/CriptoBendicion/login");
    });
  }

  function login(email, password, otp) {
    meCache = null;
    return fetch(API + "/login", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: email,
        password: password,
        otp: String(otp || "").trim(),
      }),
    }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) {
          var error = new Error(data.error || "Error de autenticación");
          if (data && data.requires_2fa) error.requires2FA = true;
          throw error;
        }
        localStorage.setItem("user_id", data.user_id);
        meCache = data;
        return data;
      });
    });
  }

  function refreshMe() {
    meCache = null;
    return fetchMe();
  }

  window.SECURE_USER_SESSION = {
    fetchMe: fetchMe,
    refreshMe: refreshMe,
    requireLogin: requireLogin,
    requireLoginAsync: requireLoginAsync,
    logout: logout,
    login: login,
  };
})();
