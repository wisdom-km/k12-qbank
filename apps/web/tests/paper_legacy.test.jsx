import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-test" : null) },
    text: async () => JSON.stringify(body),
  };
}

const teacher = {
  role: "teacher",
  display_name: "teacher-synth",
  csrf_token: "csrf-test",
  actor_teacher_id: "teacher-synth",
  user_id: "teacher-synth",
  student_ids: ["student-synth"],
  question_version_id: "q-v1",
};

const paper = {
  paper_id: "paper-legacy-00112233",
  status: "已发放",
  student_id: "student-synth",
  printed_external_id: "s-01",
};

const pending = [];
let cleanup = () => {};

function installFetch(handler) {
  pending.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      (path, options) =>
        new Promise((resolve) => {
          pending.push(() => resolve(handler(String(path), options || {})));
        }),
    ),
  );
}

async function flush() {
  await act(async () => {
    const batch = pending.splice(0, pending.length);
    for (const run of batch) run();
    for (let step = 0; step < 12; step += 1) await Promise.resolve();
  });
}

async function renderHome() {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/"]}>
        <AppRoutes />
      </MemoryRouter>,
    );
  });
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
}

async function settle(predicate) {
  for (let attempt = 0; attempt < 30; attempt += 1) {
    if (predicate()) return;
    await flush();
  }
  throw new Error(document.body.textContent);
}

function handler(session) {
  return (path) => {
    if (path === "/api/session") return jsonResponse(200, session);
    if (path === "/api/catalog") return jsonResponse(200, { items: [] });
    if (path.startsWith("/api/catalog/")) {
      return jsonResponse(200, {
        question_version_id: "q-v1",
        stem: "plain stem",
        answer_text: "2",
        question_approved: false,
        answer_approved: false,
        retired: false,
      });
    }
    if (path.split("?")[0] === "/api/practice/papers") return jsonResponse(200, { count: 1, papers: [paper] });
    if (path === "/api/students") return jsonResponse(200, { students: [] });
    if (path === "/api/layout/templates") return jsonResponse(200, { templates: [] });
    if (path === "/api/practice/papers/" + paper.paper_id + "/intake") return jsonResponse(200, { pages: [] });
    if (path === "/api/practice/papers/" + paper.paper_id + "/attempt") {
      return jsonResponse(409, { code: "attempt_not_current", message: "attempt is not current", request_id: "req-test" });
    }
    return jsonResponse(404, { code: "not_found", message: "not_found", request_id: "req-test" });
  };
}

describe("legacy confirm off", () => {
  beforeEach(() => {
    dropSession();
    cleanup = () => {};
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("opens a past paper without calling attempt", async () => {
    installFetch(handler({ ...teacher, legacy_confirm_enabled: false }));
    await renderHome();
    await settle(() => document.body.textContent.includes(paper.paper_id));
    const button = [...document.querySelectorAll("button")].find((item) => item.textContent.includes(paper.paper_id));
    await act(async () => {
      button.click();
    });
    await settle(() => document.body.textContent.includes("已打开卷 #paper-le"));
    const attemptCall = fetch.mock.calls.find((call) => String(call[0]).includes("/attempt"));
    expect(attemptCall).toBeUndefined();
    expect(document.body.textContent).not.toContain("attempt_not_current");
  });

  it("still loads attempt when the legacy flag is absent", async () => {
    installFetch(handler(teacher));
    await renderHome();
    await settle(() => document.body.textContent.includes(paper.paper_id));
    const button = [...document.querySelectorAll("button")].find((item) => item.textContent.includes(paper.paper_id));
    await act(async () => {
      button.click();
    });
    await settle(() => document.body.textContent.includes("attempt_not_current"));
    expect(fetch.mock.calls.some((call) => String(call[0]).endsWith("/attempt"))).toBe(true);
  });
});
