/** Shared institution brand. A failed read keeps the default mark and names. */

import { getSession } from "./auth.js";

export const DEFAULT_BRAND = {
  org_name: "番茄教育",
  org_slogan: "专注精准教学与学情成长",
  has_logo: false,
  logo_url: null,
  updated_at: "",
};

let current = { ...DEFAULT_BRAND };
const listeners = new Set();

export function subscribeBranding(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function getBranding() {
  return current;
}

export function applyBranding(next) {
  const row = next && typeof next === "object" ? next : {};
  const orgName = typeof row.org_name === "string" && row.org_name.trim() ? row.org_name : DEFAULT_BRAND.org_name;
  const orgSlogan = typeof row.org_slogan === "string" ? row.org_slogan : DEFAULT_BRAND.org_slogan;
  current = {
    org_name: orgName,
    org_slogan: orgSlogan,
    has_logo: Boolean(row.has_logo && row.logo_url),
    logo_url: typeof row.logo_url === "string" && row.logo_url ? row.logo_url : null,
    updated_at: typeof row.updated_at === "string" ? row.updated_at : "",
  };
  for (const listener of listeners) listener();
  return current;
}

export async function loadBranding() {
  try {
    const response = await fetch("/api/branding", { headers: { Accept: "application/json" } });
    if (!response.ok) return getBranding();
    const text = await response.text();
    const body = text ? JSON.parse(text) : {};
    return applyBranding(body);
  } catch (reason) {
    return getBranding();
  }
}

export async function saveBranding(orgName, orgSlogan) {
  const { call } = await import("./auth.js");
  const body = await call("/api/admin/branding", {
    method: "PUT",
    body: JSON.stringify({ org_name: orgName, org_slogan: orgSlogan }),
  });
  return applyBranding(body);
}

export async function uploadLogo(bytes, mime) {
  return sendLogo("PUT", bytes, mime);
}

export async function resetLogo() {
  const { call } = await import("./auth.js");
  const body = await call("/api/admin/branding/logo", { method: "DELETE" });
  return applyBranding(body);
}

async function sendLogo(method, bytes, mime) {
  const session = getSession();
  const headers = { Accept: "application/json", "Content-Type": mime };
  if (session && session.csrf_token) headers["X-K12-CSRF"] = session.csrf_token;
  const response = await fetch("/api/admin/branding/logo", { method, headers, body: bytes });
  const text = await response.text();
  let body = {};
  try {
    body = text ? JSON.parse(text) : {};
  } catch (reason) {
    const error = new Error("响应不是 JSON");
    error.code = "refused";
    throw error;
  }
  if (!response.ok) {
    const error = new Error(body.message || "请求被拒绝");
    error.code = body.code || "refused";
    throw error;
  }
  return applyBranding(body);
}
