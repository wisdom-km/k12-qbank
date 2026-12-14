/** Drop a slow read when a newer filter, page, or account context has already started. */

export function trackRequest(holder) {
  const generation = (holder.generation || 0) + 1;
  if (holder.controller) holder.controller.abort();
  const controller = typeof AbortController === "function" ? new AbortController() : null;
  holder.generation = generation;
  holder.controller = controller;
  return {
    generation,
    signal: controller ? controller.signal : undefined,
    current() {
      return holder.generation === generation;
    },
  };
}

export function isAbortError(reason) {
  return Boolean(reason && (reason.name === "AbortError" || reason.code === 20));
}
