/** Session cookie calls. The page sends the CSRF header. It does not choose the teacher. */

import { clearComposeDrafts } from "./compose_draft.js";
import { errorText } from "./error_text.js";

const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);

let session = null;
let lastAccount = "";
const listeners = new Set();
let unauthenticated = () => {};
let routePath = "/";

export function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function getSession() {
  return session;
}

/** Who was signed in last, also after the session expired. */
export function lastAccountKey() {
  return accountKey(session) || lastAccount;
}

export function notePath(path) {
  routePath = path;
}

export function bindUnauthenticated(handler) {
  unauthenticated = handler;
}

/** An expired session keeps the compose draft. The next login clears it when the account differs. */
export function dropSession() {
  lastAccount = accountKey(session) || lastAccount;
  session = null;
  publish();
}

export async function login(username, secret) {
  const { body } = await request("/api/login", {
    method: "POST",
    body: JSON.stringify({ username, secret }),
  });
  remember(body);
  return body;
}

export async function logout() {
  const result = await request("/api/logout", { method: "POST", body: "{}" });
  clearComposeDrafts(browserStorage());
  dropSession();
  return result;
}

export async function loadSession() {
  try {
    const { body } = await request("/api/session");
    remember(body);
    return body;
  } catch (reason) {
    if (reason && reason.status === 401) {
      dropSession();
      return null;
    }
    throw reason;
  }
}

export async function call(path, options) {
  const { body } = await request(path, options || {});
  return body;
}

export async function callWithId(path, options) {
  return request(path, options || {});
}

async function request(path, options) {
  const method = String((options && options.method) || "GET").toUpperCase();
  const headers = {
    "Content-Type": "application/json",
    Accept: "application/json",
    ...((options && options.headers) || {}),
  };
  if (UNSAFE.has(method) && session && session.csrf_token && path !== "/api/login") {
    headers["X-K12-CSRF"] = session.csrf_token;
  }
  const response = await send(path, { ...options, method, headers });
  const text = await response.text();
  const body = readJson(text, response.status);
  if (!response.ok) {
    const error = new Error(errorText(body.code, body.message, response.status));
    error.code = body.code || "refused";
    error.status = response.status;
    error.request_id = body.request_id || response.headers.get("X-Request-Id") || "";
    error.body = body;
    if (response.status === 401 && path !== "/api/login" && routePath !== "/login" && !routePath.startsWith("/share")) {
      dropSession();
      unauthenticated();
    }
    throw error;
  }
  return {
    body,
    requestId: response.headers.get("X-Request-Id") || "",
  };
}

async function send(path, options) {
  try {
    return await fetch(path, options);
  } catch (reason) {
    if (reason && reason.name === "AbortError") throw reason;
    const error = new Error(errorText("network", ""));
    error.code = "network";
    error.status = 0;
    error.cause = reason;
    throw error;
  }
}

function readJson(text, status) {
  if (!text) return {};
  try {
    return JSON.parse(text);
  } catch (reason) {
    const error = new Error("服务器返回的内容无法识别，请稍后再试");
    error.code = "refused";
    error.status = status;
    error.cause = reason;
    throw error;
  }
}

function remember(body) {
  const previous = accountKey(session) || lastAccount;
  const next = accountKey(body);
  if (previous && previous !== next) clearComposeDrafts(browserStorage());
  session = body;
  publish();
}

export function accountKey(body) {
  if (!body) return "";
  return String(body.user_id || body.username || "");
}

function browserStorage() {
  if (typeof sessionStorage === "undefined") return null;
  return sessionStorage;
}

function publish() {
  for (const listener of listeners) listener();
}
