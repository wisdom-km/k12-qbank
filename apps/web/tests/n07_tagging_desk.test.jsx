import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TaggingDesk } from "../src/tagging_desk.jsx";
import { addPoint, fillBlanks, isComplete, visibleRows } from "../src/tagging_state.js";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: () => null },
    text: async () => JSON.stringify(body),
  };
}

function question(id, extra = {}) {
  return { question_version_id: id, stem: "题干 " + id, options: [], answer_text: "", type: "fill_blank", approved: true, lesson_title: "", lesson_order: 0, chapter_title: "", point_ids: [], difficulty: "", ability_key: "", ...extra };
}

function deskBody() {
  return {
    subject_id: "math",
    items: [
      question("q-1"),
      question("q-2", { difficulty: "hard" }),
      question("q-3", { point_ids: ["kp-1"], difficulty: "basic", ability_key: "math_computation" }),
    ],
    points: [{ point_id: "kp-1", name: "绝对值", chapter_name: "有理数" }, { point_id: "kp-2", name: "数轴", chapter_name: "有理数" }],
    abilities: [{ key: "math_computation", label: "数学运算" }, { key: "logical_reasoning", label: "逻辑推理" }],
    suggest_limit: 1,
    save_limit: 200,
    max_points: 3,
  };
}

let root = null;
let calls = [];

async function mount(handler, onBack = () => {}) {
  calls = [];
  vi.stubGlobal("fetch", vi.fn(async (path, options = {}) => {
    const record = { path: String(path), method: options.method || "GET", body: options.body ? JSON.parse(options.body) : null };
    calls.push(record);
    if (record.path.startsWith("/api/institution/academic")) return jsonResponse(200, { enabled_subjects: [{ id: "math", label: "数学" }] });
    if (record.path.startsWith("/api/tagging/questions") && record.method === "GET") return jsonResponse(200, deskBody());
    return handler(record);
  }));
  const host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  await act(async () => root.render(<TaggingDesk onBack={onBack} />));
  await settle();
  return host;
}

async function settle() {
  for (let turn = 0; turn < 8; turn += 1) await act(async () => { await Promise.resolve(); });
}

function button(host, text) {
  return Array.from(host.querySelectorAll("button")).find((node) => node.textContent.includes(text));
}

async function press(node) {
  await act(async () => node.click());
  await settle();
}

async function choose(node, value) {
  await act(async () => {
    node.value = value;
    node.dispatchEvent(new Event("change", { bubbles: true }));
  });
}

afterEach(async () => {
  if (root) await act(async () => root.unmount());
  root = null;
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
});

describe("tagging rules", () => {
  it("needs all three labels and never overwrites a teacher's choice", () => {
    expect(isComplete({ point_ids: ["a"], difficulty: "basic", ability_key: "" })).toBe(false);
    const kept = fillBlanks({ point_ids: ["a"], difficulty: "", ability_key: "x" }, { point_ids: ["b"], difficulty: "hard", ability_key: "y" });
    expect(kept).toEqual({ point_ids: ["a"], difficulty: "hard", ability_key: "x" });
    expect(addPoint({ point_ids: ["a", "b", "c"] }, "d", 3).point_ids).toEqual(["a", "b", "c"]);
    expect(visibleRows(deskBody().items, { onlyOpen: true, query: "q-2", lesson: "" }).map((row) => row.question_version_id)).toEqual(["q-2"]);
  });
});

describe("tagging desk", () => {
  it("keeps the save bar small until rows are ticked, and can undo everything", async () => {
    const host = await mount(() => jsonResponse(500, {}));
    expect(host.querySelector('[aria-label="保存标注"]')).toBeNull();
    await choose(host.querySelector('li [aria-label="难度"]'), "medium");
    expect(host.querySelector('[aria-label="保存标注"]').textContent).toContain("1 道没保存");
    expect(host.querySelector('[aria-label="统一设难度"]')).toBeNull();
    await press(button(host, "全部撤销"));
    expect(host.querySelector('[aria-label="保存标注"]')).toBeNull();
    expect(host.querySelector('li [aria-label="难度"]').value).toBe("");
  });

  it("fills suggestions in batches and saves only after the teacher confirms", async () => {
    const host = await mount((record) => {
      if (record.path === "/api/tagging/suggest") {
        return jsonResponse(200, { source: "model", notice: "", items: record.body.question_version_ids.map((id) => ({ question_version_id: id, point_ids: ["kp-1"], difficulty: "basic", ability_key: "math_computation", reason: "考绝对值" })) });
      }
      return jsonResponse(200, { saved: record.body.items.length });
    });
    expect(host.textContent).toContain("已标全 1 / 3 道");
    await press(button(host, "让系统给建议"));
    expect(calls.filter((row) => row.path === "/api/tagging/suggest").map((row) => row.body.question_version_ids)).toEqual([["q-1"], ["q-2"]]);
    expect(calls.some((row) => row.method === "PUT")).toBe(false);
    expect(host.textContent).toContain("还没有保存");
    expect(host.textContent).toContain("依据：考绝对值");
    await press(button(host, "保存 2 道"));
    const sent = calls.find((row) => row.method === "PUT").body.items;
    expect(sent.find((row) => row.question_version_id === "q-2")).toEqual({ question_version_id: "q-2", point_ids: ["kp-1"], difficulty: "hard", ability_key: "math_computation" });
    expect(host.textContent).toContain("已标全 3 / 3 道");
    expect(host.textContent).toContain("全部标好了");
  });

  it("sets many at once and warns before unsaved labels are dropped", async () => {
    const back = vi.fn();
    const host = await mount(() => jsonResponse(500, {}), back);
    await press(host.querySelector('input[type="checkbox"]'));
    await choose(host.querySelector('[aria-label="统一加知识点"]'), "kp-2");
    await choose(host.querySelector('[aria-label="统一设能力"]'), "logical_reasoning");
    expect(button(host, "保存选中的 2 道")).toBeTruthy();
    await press(button(host, "返回题库"));
    expect(back).not.toHaveBeenCalled();
    expect(host.textContent).toContain("还有 2 道题没有保存");
    await press(button(host, "不保存，离开"));
    expect(back).toHaveBeenCalledTimes(1);
  });

  it("keeps the labels on screen when saving fails", async () => {
    const host = await mount(() => jsonResponse(409, { code: "subject_mismatch", message: "题目和知识点不是同一个学科" }));
    await choose(host.querySelector('li [aria-label="难度"]'), "medium");
    await press(button(host, "保存 1 道"));
    expect(host.querySelector('[role="alert"]').textContent).toContain("不是同一个学科");
    expect(button(host, "保存 1 道")).toBeTruthy();
    expect(host.textContent).toContain("没保存");
  });
});
