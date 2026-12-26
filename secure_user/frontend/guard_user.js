"use strict";

(function () {
  var session = window.SECURE_USER_SESSION;
  var access = window.SECURE_USER_ACCESS;

  if (!session || !access) {
    throw new Error(
      "Carga secure_user_session.js y secure_user_access.js antes de guard_user.js",
    );
  }

  var api = Object.assign({}, session, access, { me: session.fetchMe });
  window.SECURE_USER_GUARD = api;
})();
