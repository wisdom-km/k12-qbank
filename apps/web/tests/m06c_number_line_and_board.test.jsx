import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { NumberLineWidget } from "../src/number_line_widget.jsx";
import { TeachingPage } from "../src/teaching_page.jsx";
import { TeachingPresentPage } from "../src/teaching_present_page.jsx";

const COVER = "课堂演示准备中 / 安全封面";
const NOTICE = "板书默认不进入机构共享库，预览确认后方可自行分享";

let cleanup = () => {};

describe("m06c number line and board", () => {
  afterEach(() => {
    cleanup();
    cleanup = () => {};
    document.body.innerHTML = "";
  });

  it("clamps the number line, updates the distance, and resets", async () => {
    mount((host, root) => {
      root.render(<NumberLineWidget />);
    });
    expect(document.getElementById("number-line-widget").getAttribute("data-a")).toBe("-3");
    expect(document.getElementById("number-line-widget").getAttribute("data-b")).toBe("2");
    expect(document.getElementById("number-line-static").textContent).toContain("默认点 a = -3、点 b = 2");
    expect(document.getElementById("number-line-static").textContent).toContain("范围 [-10, 10]");
    expect(document.getElementById("number-line-static").textContent).toContain("步进 0.5");
    expect(document.getElementById("number-line-readout").textContent).toContain("|a| = 3");
    expect(document.getElementById("number-line-readout").textContent).toContain("|a - b| = 5");
    expect(document.getElementById("number-line-reset").textContent).toBe("复位默认");
    expect(document.querySelector("#number-line-widget .katex")).toBeTruthy();
    await act(async () => {
      setValue(document.getElementById("number-line-a"), "12");
    });
    await settle(() => document.getElementById("number-line-readout").textContent.includes("点 a = 10"));
    expect(document.getElementById("number-line-readout").textContent).toContain("|a| = 10");
    expect(document.getElementById("number-line-readout").textContent).toContain("|a - b| = 8");
    await act(async () => {
      setValue(document.getElementById("number-line-b"), "-12");
    });
    await settle(() => document.getElementById("number-line-readout").textContent.includes("点 b = -10"));
    expect(document.getElementById("number-line-widget").getAttribute("data-a")).toBe("10");
    expect(document.getElementById("number-line-widget").getAttribute("data-b")).toBe("-10");
    await act(async () => {
      document.getElementById("number-line-reset").click();
    });
    expect(document.getElementById("number-line-widget").getAttribute("data-a")).toBe("-3");
    expect(document.getElementById("number-line-widget").getAttribute("data-b")).toBe("2");
    expect(document.getElementById("number-line-readout").textContent).toContain("|a| = 3");
    expect(document.getElementById("number-line-readout").textContent).toContain("|a - b| = 5");
  });

  it("draws on the temporary board and saves, and skips answers on notes", async () => {
    const puts = [];
    let state = fresh();
    function call(path, options) {
      const method = (options && options.method) || "GET";
      if (path.endsWith("/board")) {
        if (method === "PUT") {
          const body = JSON.parse(options.body);
          puts.push(body);
          return Promise.resolve({ ...body, status: "draft", shared_to_org_standard: false, stroke_count: body.strokes.length });
        }
        return Promise.resolve({ status: "cleared", strokes: [], board_note: "", shared_to_org_standard: false });
      }
      if (method === "PUT") state = apply(state, JSON.parse(options.body));
      return Promise.resolve(state);
    }
    mount((host, root) => {
      root.render(<TeachingPresentPage sessionId="tses-m06c" call={call} navigate={() => {}} />);
    });
    await settle(() => document.getElementById("present-enter"));
    expect(document.getElementById("present-number-line")).toBeFalsy();
    await act(async () => {
      document.getElementById("present-enter").click();
    });
    await settle(() => document.getElementById("present-number-line"));
    expect(document.getElementById("present-answer").disabled).toBe(true);
    expect(document.getElementById("present-answer").textContent).toBe("无需答案揭示");
    await act(async () => {
      document.getElementById("present-next").click();
    });
    await settle(() => document.getElementById("present-answer").textContent === "揭示答案");
    expect(document.getElementById("present-answer").disabled).toBe(false);
    await act(async () => {
      document.getElementById("present-number-line").click();
    });
    await settle(() => document.getElementById("number-line-readout"));
    expect(document.getElementById("number-line-readout").textContent).toContain("点 a = -3");
    await act(async () => {
      document.getElementById("number-line-a-inc").click();
    });
    expect(document.getElementById("number-line-readout").textContent).toContain("|a| = 2.5");
    expect(document.getElementById("number-line-readout").textContent).toContain("|a - b| = 4.5");
    await act(async () => {
      document.getElementById("present-whiteboard").click();
    });
    await settle(() => document.getElementById("board-surface"));
    const surface = document.getElementById("board-surface");
    surface.getBoundingClientRect = () => ({ left: 0, top: 0, width: 1000, height: 600, right: 1000, bottom: 600 });
    await act(async () => {
      surface.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, clientX: 100, clientY: 80, pointerId: 1 }));
      surface.dispatchEvent(new PointerEvent("pointermove", { bubbles: true, clientX: 160, clientY: 120, pointerId: 1 }));
      surface.dispatchEvent(new PointerEvent("pointerup", { bubbles: true, clientX: 160, clientY: 120, pointerId: 1 }));
    });
    await act(async () => {
      setValue(document.getElementById("board-note"), "临时一句");
    });
    window.history.replaceState(null, "", "/teaching?view=sessions");
    await act(async () => {
      document.getElementById("present-board-save").click();
    });
    await settle(() => puts.length > 0);
    const saved = puts[puts.length - 1];
    expect(saved.board_note).toBe("临时一句");
    expect(saved.strokes.length).toBe(1);
    expect(saved.strokes[0].tool).toBe("pen");
    expect(saved.strokes[0].points.length).toBeGreaterThan(1);
  });

  it("keeps, adds, previews, and clears the after-class board", async () => {
    const posts = [];
    let board = {
      status: "draft",
      strokes: [{ tool: "pen", color: "#111827", width: 3, points: [{ x: 1, y: 2 }] }],
      board_note: "课后一句",
      stroke_count: 1,
      target_plan_id: "",
      shared_to_org_standard: false,
    };
    const session = {
      session_id: "tses-m06c",
      course_id: "tcrs-m06c",
      title: "第1节",
      planned_steps: [{ step_id: "stp-1", title: "引入" }],
      taught_step_ids: [],
      summary: "",
    };
    function call(path, options) {
      const method = (options && options.method) || "GET";
      if (path.endsWith("/board/resolve") && method === "POST") {
        const action = JSON.parse(options.body).action;
        posts.push(action);
        if (action === "keep") board = { ...board, status: "kept" };
        if (action === "add_to_plan") board = { ...board, status: "added_to_plan", shared_org_plan_unchanged: true };
        if (action === "share_preview") {
          board = { ...board, preview: "课后一句", notice: NOTICE, shared_org_plan_unchanged: true };
        }
        if (action === "clear") {
          board = { status: "cleared", strokes: [], board_note: "", stroke_count: 0, shared_to_org_standard: false };
        }
        return Promise.resolve({ ...board });
      }
      if (path.endsWith("/board")) return Promise.resolve({ ...board });
      if (path.startsWith("/api/students")) return Promise.resolve({ students: [] });
      if (path.startsWith("/api/catalog")) return Promise.resolve({ items: [] });
      if (path.startsWith("/api/practice/teaching/plans")) return Promise.resolve({ plans: [] });
      if (path.startsWith("/api/practice/teaching/courses")) {
        return Promise.resolve({ courses: [{ course_id: "tcrs-m06c", title: "小班", student_ids: [] }] });
      }
      if (path.startsWith("/api/practice/teaching/sessions?")) return Promise.resolve({ sessions: [session] });
      return Promise.resolve({});
    }
    mount((host, root) => {
      root.render(<TeachingPage call={call} navigate={() => {}} />);
    });
    await settle(() => document.querySelector('#session-course option[value="tcrs-m06c"]'));
    await act(async () => {
      setSelect(document.getElementById("session-course"), "tcrs-m06c");
    });
    await settle(() => document.getElementById("session-pick"));
    await act(async () => {
      setSelect(document.getElementById("session-pick"), "tses-m06c");
    });
    await settle(() => document.getElementById("board-recovery"));
    expect(document.getElementById("board-recovery").textContent).toContain("课后板书恢复");
    expect(document.getElementById("board-recovery").textContent).toContain("板书默认不进入机构共享库");
    expect(document.getElementById("board-recovery-status").textContent).toContain("暂存");
    expect(document.getElementById("board-recovery-status").textContent).toContain("1 笔");
    expect(document.getElementById("board-recovery-note").textContent).toContain("课后一句");
    await act(async () => {
      document.getElementById("board-keep").click();
    });
    await settle(() => document.getElementById("board-recovery-status").textContent.includes("已保留"));
    await act(async () => {
      document.getElementById("board-add-plan").click();
    });
    await settle(() => document.getElementById("board-recovery-status").textContent.includes("已加入本课"));
    await act(async () => {
      document.getElementById("board-share").click();
    });
    await settle(() => document.getElementById("board-share-result"));
    expect(document.getElementById("board-share-result").textContent).toContain(NOTICE);
    expect(document.getElementById("board-share-result").textContent).toContain("课后一句");
    await act(async () => {
      document.getElementById("board-clear").click();
    });
    await settle(() => !document.getElementById("board-recovery"));
    expect(posts).toEqual(["keep", "add_to_plan", "share_preview", "clear"]);
  });
});

function fresh() {
  return {
    session_id: "tses-m06c",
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
        substeps: { items: [], total_substeps: 0 },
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
  return {
    ...state,
    ...patch,
    steps: state.steps,
    revealed_step_ids: patch.revealed_step_ids || state.revealed_step_ids,
    revealed_substep_counts: patch.revealed_substep_counts || state.revealed_substep_counts,
  };
}

function mount(render) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  cleanup = () => act(() => root.unmount());
  act(() => {
    render(host, root);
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

function setValue(node, value) {
  const proto = node instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
  setter.call(node, value);
  node.dispatchEvent(new Event("input", { bubbles: true }));
  node.dispatchEvent(new Event("change", { bubbles: true }));
}

function clickText(text) {
  const node = [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === text);
  if (!node) throw new Error("missing " + text);
  return node;
}

function setSelect(node, value) {
  const setter = Object.getOwnPropertyDescriptor(window.HTMLSelectElement.prototype, "value").set;
  setter.call(node, value);
  node.dispatchEvent(new Event("change", { bubbles: true }));
}
