import { beforeAll } from "vitest";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

/** jsdom has no dialogs. A test that checks the refusal stubs its own answer. */
if (typeof window !== "undefined") window.confirm = () => true;

/** Pages load lazily in the browser. Tests resolve them after each file has set up its own mocks. */
beforeAll(async () => {
  const { preloadPages } = await import("../src/routes.jsx");
  await preloadPages();
});
