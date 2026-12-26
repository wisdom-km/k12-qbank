/** One key per intent. The server gives the same answer to the same key, so a repeated click is harmless. */

export function freshKey() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  return "op-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
}
