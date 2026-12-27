import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { TeachingPage } from "../src/teaching_page.jsx";
import { TeachingPresentPage } from "../src/teaching_present_page.jsx";

const COVER = "课堂演示准备中 / 安全封面";

function fresh() {
  return {
    session_id: "tses-1",
    title: "公开课",
    subject_id: "math",
    status: "planned",
    active: true,
    safe_cover: true,
    blank_screen: false,
    current_step_index: 0,
    step_count: 2,
    zoom_percent: 100,
    revealed_step_ids: [],
    revealed_substep_counts: {},
    safe_cover_notice: COVER,
    steps: [
      {
        step_id: "stp-1",
        step_type: "note",
        title: "引入",
        public_content: "公开正文 $a+b$",
        substeps: { items: [], total_substeps: 1 },
        answer_revealed: false,
        answer_text: "",
      },
      {
        step_id: "stp-2",
        step_type: "question",
        title: "例题",
        public_content: "题干正文",
        substeps: { items: [], total_substeps: 0 },
        answer_revealed: false,
        answer_text: "",
      },
    ],
  };
}

function apply(state, patch) {
  const next = {
    ...state,
    ...patch,
    steps: state.steps.map((step) => ({ ...step, substeps: { ...step.substeps, items: [] } })),
    revealed_step_ids: patch.revealed_step_ids || state.revealed_step_ids,
    revealed_substep_counts: patch.revealed_substep_counts || state.revealed_substep_counts,
  };
  const counts = next.revealed_substep_counts || {};
  next.steps = next.steps.map((step) => {
    const shown = counts[step.step_id] || 0;
    const items = shown > 0 && step.step_id === "stp-1" ? ["第一步公开"] : [];
    const revealed = (next.revealed_step_ids || []).includes(step.step_id) && step.step_type === "question";
    return {
      ...step,
      substeps: { items, total_substeps: step.substeps.total_substeps },
      answer_revealed: revealed,
      answer_text: revealed ? "答案正文" : "",
    };
  });
  return next;
}

describe("m06b classroom presentation", () => {
  let cleanup = () => {};
  let fullscreen = null;

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    document.body.innerHTML = "";
    Object.defineProperty(document, "fullscreenElement", { configurable: true, get: () => fullscreen });
  });

  it("keeps the safe cover until the teacher continues", async () => {
    const state = fresh();
    const seen = [];
    function call(path, options) {
      const method = (options && options.method) || "GET";
      seen.push({ path, method, body: options && options.body });
      if (method === "PUT") return Promise.resolve(apply(state, JSON.parse(options.body)));
      return Promise.resolve(state);
    }
    mount(call, () => {}, (fn) => {
      cleanup = fn;
    });
    await settle(() => document.body.textContent.includes("公开课"));
    expect(document.getElementById("present-cover")).toBeTruthy();
    expect(document.body.textContent).toContain(COVER);
    expect(document.body.textContent).not.toContain("公开正文");
    expect(document.body.textContent).not.toContain("题干正文");
    await act(async () => {
      document.getElementById("present-enter").click();
    });
    await settle(() => document.getElementById("present-slide"));
    expect(document.body.textContent).toContain("公开正文");
    expect(document.querySelector(".katex")).toBeTruthy();
    expect(seen.some((item) => item.method === "PUT" && item.body.includes("\"safe_cover\":false"))).toBe(true);
  });

  it("returns to the safe cover on refresh and on a failed request", async () => {
    const open = apply(fresh(), { safe_cover: false });
    let fail = false;
    function call() {
      if (fail) return Promise.reject(new Error("offline"));
      return Promise.resolve(open);
    }
    function show(nav) {
      mount(call, nav || (() => {}), (fn) => {
        cleanup = fn;
      });
    }
    show();
    await settle(() => document.body.textContent.includes("公开课"));
    expect(document.body.textContent).not.toContain("公开正文");
    await act(async () => {
      document.getElementById("present-enter").click();
    });
    await settle(() => document.body.textContent.includes("公开正文"));
    await act(async () => {
      cleanup();
    });
    show();
    await settle(() => document.getElementById("present-cover"));
    expect(document.body.textContent).not.toContain("公开正文");
    await act(async () => {
      document.getElementById("present-enter").click();
    });
    await settle(() => document.body.textContent.includes("公开正文"));
    fail = true;
    await act(async () => {
      document.getElementById("present-next").click();
    });
    await settle(() => document.getElementById("present-cover"));
    expect(document.body.textContent).toContain(COVER);
    expect(document.body.textContent).not.toContain("公开正文");
    expect(document.body.textContent).not.toContain("题干正文");
  });

  it("pages, expands, reveals, zooms, and blanks without leaving on escape", async () => {
    let state = apply(fresh(), { safe_cover: false });
    const gone = [];
    function call(path, options) {
      const method = (options && options.method) || "GET";
      if (method === "PUT") state = apply(state, JSON.parse(options.body));
      if (method === "POST" && path.endsWith("/stop")) gone.push(JSON.parse(options.body));
      return Promise.resolve(state);
    }
    const navigate = (path) => gone.push(path);
    mount(call, navigate, (fn) => {
      cleanup = fn;
    });
    await settle(() => document.getElementById("present-enter"));
    await act(async () => {
      document.getElementById("present-enter").click();
    });
    await settle(() => document.getElementById("present-progress"));
    expect(document.getElementById("present-progress").textContent).toBe("1 / 2");
    await act(async () => {
      document.getElementById("present-next").click();
    });
    await settle(() => document.getElementById("present-progress").textContent === "2 / 2");
    expect(document.body.textContent).toContain("题干正文");
    await act(async () => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowLeft" }));
    });
    await settle(() => document.getElementById("present-progress").textContent === "1 / 2");
    await act(async () => {
      document.getElementById("present-substep").click();
    });
    await settle(() => document.body.textContent.includes("第一步公开"));
    await act(async () => {
      document.getElementById("present-next").click();
    });
    await settle(() => document.body.textContent.includes("题干正文"));
    expect(document.body.textContent).not.toContain("答案正文");
    await act(async () => {
      document.getElementById("present-answer").click();
    });
    await settle(() => document.body.textContent.includes("答案正文"));
    await act(async () => {
      document.getElementById("present-zoom-150").click();
    });
    await settle(() => document.getElementById("present-slide").getAttribute("data-zoom") === "150");
    await act(async () => {
      document.getElementById("present-blank").click();
    });
    await settle(() => document.getElementById("present-black"));
    expect(document.body.textContent).not.toContain("题干正文");
    expect(document.body.textContent).not.toContain("答案正文");
    await act(async () => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "b" }));
    });
    await settle(() => document.getElementById("present-slide"));
    let exited = 0;
    const screen = document.createElement("div");
    Object.defineProperty(document, "fullscreenElement", { configurable: true, get: () => screen });
    document.exitFullscreen = () => {
      exited += 1;
      return Promise.resolve();
    };
    await act(async () => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    });
    expect(exited).toBe(1);
    expect(gone).toEqual([]);
    expect(document.getElementById("present-slide")).toBeTruthy();
    await act(async () => {
      document.getElementById("present-stop").click();
    });
    expect(document.getElementById("present-stop-dialog")).toBeTruthy();
    await act(async () => {
      document.getElementById("present-stop-cancel").click();
    });
    expect(document.getElementById("present-stop-dialog")).toBeFalsy();
    expect(gone).toEqual([]);
    expect(document.getElementById("present-slide")).toBeTruthy();
    await act(async () => {
      document.getElementById("present-stop").click();
    });
    await act(async () => {
      document.getElementById("present-stop-confirm").click();
    });
    await settle(() => gone.length === 2);
    expect(gone[0]).toEqual({ confirmed: true });
    expect(gone[1]).toBe("/teaching?session=tses-1");
  });

  it("starts the presentation from the teaching desk", async () => {
    const log = [];
    const gone = [];
    const session = {
      session_id: "tses-9",
      course_id: "tcrs-9",
      title: "第1节",
      planned_steps: [{ step_id: "stp-1", title: "引入" }],
      taught_step_ids: [],
      summary: "",
    };
    function call(path, options) {
      const method = (options && options.method) || "GET";
      log.push({ path, method, body: options && options.body });
      if (path.startsWith("/api/students")) return Promise.resolve({ students: [] });
      if (path.startsWith("/api/catalog")) return Promise.resolve({ items: [] });
      if (path.startsWith("/api/practice/teaching/plans")) return Promise.resolve({ plans: [] });
      if (path.startsWith("/api/practice/teaching/courses")) {
        return Promise.resolve({ courses: [{ course_id: "tcrs-9", title: "小班", student_ids: [] }] });
      }
      if (path.startsWith("/api/practice/teaching/sessions?")) return Promise.resolve({ sessions: [session] });
      if (path.endsWith("/presentation/start")) return Promise.resolve({ active: true });
      return Promise.resolve({});
    }
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    cleanup = () => act(() => root.unmount());
    window.history.replaceState(null, "", "/teaching?view=sessions");
    await act(async () => {
      root.render(<TeachingPage call={call} navigate={(path) => gone.push(path)} />);
    });
    await settle(() => document.querySelector('#session-course option[value="tcrs-9"]'));
    await act(async () => {
      setSelect(document.getElementById("session-course"), "tcrs-9");
    });
    await settle(() => document.getElementById("session-pick"));
    await act(async () => {
      setSelect(document.getElementById("session-pick"), "tses-9");
    });
    await act(async () => {
      document.getElementById("start-present").click();
    });
    await settle(() => gone.length === 1);
    expect(log.some((item) => item.method === "POST" && item.path.endsWith("/presentation/start"))).toBe(true);
    expect(gone[0]).toBe("/teaching/sessions/tses-9/present");
  });
});

function mount(call, navigate, setCleanup) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  setCleanup(() => act(() => root.unmount()));
  act(() => {
    root.render(<TeachingPresentPage sessionId="tses-1" call={call} navigate={navigate} />);
  });
}

async function settle(ready) {
  for (let i = 0; i < 20; i += 1) {
    if (ready()) return;
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  throw new Error(document.body.textContent);
}

function clickText(text) {
  const node = [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === text);
  if (!node) throw new Error("missing " + text);
  return node;
}

function setSelect(node, value) {
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set;
  setter.call(node, value);
  node.dispatchEvent(new Event("change", { bubbles: true }));
}
