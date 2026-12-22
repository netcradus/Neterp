(function (global) {
 "use strict";

 var cachedBoot = null;

 function getBootContext() {
  if (cachedBoot) return cachedBoot;
  var el = document.getElementById("netryx-boot");
  if (!el) {
   cachedBoot = null;
   return null;
  }
  try {
   cachedBoot = JSON.parse(el.textContent || "null");
  } catch (err) {
   console.error("Failed to parse Netryx boot context:", err);
   cachedBoot = null;
  }
  return cachedBoot;
 }

 function parseFrappeError(payload, fallback) {
  if (!payload) return fallback;
  if (payload._server_messages) {
   try {
    var msgs = JSON.parse(payload._server_messages);
    if (Array.isArray(msgs) && msgs.length) {
     var first = typeof msgs[0] === "string" ? JSON.parse(msgs[0]) : msgs[0];
     if (first && first.message) return first.message;
    }
   } catch (_e) {
    // Fallback below if _server_messages is not nested JSON.
   }
  }
  if (payload.exception) {
   var parts = String(payload.exception).split(":");
   if (parts.length > 1) return parts.slice(1).join(":").trim();
  }
  return fallback;
 }

 function request(method, endpoint, data) {
  var headers = {
   Accept: "application/json"
  };

  var url = endpoint;
  var options = {
   method: method,
   credentials: "same-origin",
   cache: "no-store",
   headers: headers
  };

  if (method === "GET") {
   if (data && typeof data === "object") {
    var qs = new URLSearchParams();
    Object.keys(data).forEach(function (key) {
     if (data[key] !== undefined && data[key] !== null && data[key] !== "") {
      qs.append(key, String(data[key]));
     }
    });
    var queryString = qs.toString();
    if (queryString) {
     url += (url.indexOf("?") === -1 ? "?" : "&") + queryString;
    }
   }
  } else {
   headers["Content-Type"] = "application/json";
   if (global.frappe && global.frappe.csrf_token) {
    headers["X-Frappe-CSRF-Token"] = global.frappe.csrf_token;
   }
   options.body = JSON.stringify(data || {});
  }

  return fetch(url, options).then(function (response) {
   return response.text().then(function (text) {
    var payload = null;
    if (text) {
     try {
      payload = JSON.parse(text);
     } catch (_e) {
      payload = null;
     }
    }

    if (response.status === 401) {
     window.location.href = "/login?redirect-to=" + encodeURIComponent(window.location.pathname);
     throw new Error("Session expired. Redirecting to login.");
    }

    if (!response.ok) {
     var err = new Error(parseFrappeError(payload, "Request failed (" + response.status + ")"));
     err.status = response.status;
     err.payload = payload;
     throw err;
    }

    return payload && Object.prototype.hasOwnProperty.call(payload, "message")
     ? payload.message
     : payload;
   });
  });
 }

 function get(methodPath, params) {
  return request("GET", "/api/method/" + methodPath, params);
 }

 function post(methodPath, body) {
  return request("POST", "/api/method/" + methodPath, body);
 }

 function logout() {
  return post("logout", {}).finally(function () {
   window.location.href = "/login";
  });
 }

 global.NetryxApi = {
  getBootContext: getBootContext,
  get: get,
  post: post,
  logout: logout
 };
})(window);
