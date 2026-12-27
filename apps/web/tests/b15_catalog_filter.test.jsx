import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BasketQueue } from "../src/basket_queue.jsx";
import { moveDown, moveUp, orderedIssueItems, pinTop } from "../src/basket_order.js";
import { catalogQuery, inferQuestionType } from "../src/catalog_search.js";
import { QuestionDesk } from "../src/question_desk.jsx";
import { TeacherPage } from "../src/teacher_page.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-b15" : null) },
    text: async () => JSON.stringify(body),
    blob: async () => new Blob([JSON.stringify(body)], { type: "application/json" }),
  };
}

const bank = [
  {
    question_version_id: "q-tagged",
    subject_id: "math",
    stem: "已标有理数",
    answer_text: "1",
    question_approved: true,
    answer_approved: true,
    retired: false,
    type: "single_choice",
    difficulty: "basic",
    chapter_title: "有理数",
    point_ids: ["kp-1", "kp-2", "kp-3"],
  },
  {
    question_version_id: "q-plain",
    subject_id: "math",
    stem: "未标知识点",
    answer_text: "2",
    question_approved: true,
    answer_approved: true,
    retired: false,
    type: "fill_blank",
    difficulty: "",
    chapter_title: "有理数",
    point_ids: [],
  },
];

const points = {
  points: [
    { point_id: "kp-1", name: "有理数加法", chapter_name: "有理数", subject_id: "math" },
    { point_id: "kp-2", name: "相反数", chapter_name: "有理数", subject_id: "math" },
    { point_id: "kp-3", name: "绝对值", chapter_name: "有理数", subject_id: "math" },
  ],
};

let cleanup = () => {};
let calls = [];

function installFetch(handler) {
  calls = [];
  vi.stubGlobal("fetch", vi.fn((path, options) => {
    const record = { path: String(path), options: options || {} };
    calls.push(record);
    return Promise.resolve(handler(record.path, record.options));
  }));
}

function teacherHandler(path, options) {
  const method = String((options && options.method) || "GET").toUpperCase();
  if (path === "/api/session") {
    return jsonResponse(200, {
      role: "teacher",
      display_name: "teacher-b15",
      csrf_token: "csrf-b15",
      actor_teacher_id: "teacher-b15",
      user_id: "teacher-b15",
      student_ids: ["student-b15"],
      question_version_id: "q-tagged",
      legacy_confirm_enabled: false,
    });
  }
  if (path === "/api/students") {
    return jsonResponse(200, { students: [{ student_id: "student-b15", external_id: "b15-01", name: "合成生", subject_id: "math" }] });
  }
  if (path === "/api/knowledge/points" && method === "GET") return jsonResponse(200, points);
  if (path === "/api/layout/templates") return jsonResponse(200, { templates: [{ template_id: "builtin-default", name: "系统默认 A4", is_default: true }] });
  if (path.split("?")[0] === "/api/practice/papers" && method === "GET") return jsonResponse(200, { count: 0, papers: [] });
  if (path.split("?")[0] === "/api/practice/papers" && method === "POST") {
    return jsonResponse(200, { paper_id: "paper-b15", status: "可打印", file_id: "file-b15", student_id: "student-b15", page_count: 1 });
  }
  if (path.startsWith("/api/catalog?")) {
    const query = new URL(path, "http://127.0.0.1").searchParams;
    const point = query.get("point_id") || "";
    let rows = bank.slice();
    if (point) rows = rows.filter((row) => (row.point_ids || []).includes(point));
    return jsonResponse(200, { items: rows });
  }
  if (path === "/api/catalog") return jsonResponse(200, { items: bank });
  if (path.startsWith("/api/catalog/")) return jsonResponse(200, bank[0]);
  return jsonResponse(404, { code: "not_found", message: "not_found", request_id: "req-b15" });
}

async function settle(predicate) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    if (predicate()) return;
    await act(async () => {
      await Promise.resolve();
    });
  }
  throw new Error(document.body.textContent);
}

function setSelect(select, value) {
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set;
  setter.call(select, value);
  select.dispatchEvent(new Event("change", { bubbles: true }));
}

function setInput(input, value) {
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
  setter.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
}

async function render(node) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(node);
  });
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
}

describe("batch b15 catalog filter and basket order", () => {
  afterEach(() => {
    cleanup();
    cleanup = () => {};
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("builds a point query and hides an unlabeled question", () => {
    expect(catalogQuery({ pointId: "kp-1", chapter: "有理数", questionType: "single_choice", difficulty: "basic" }))
      .toBe("/api/catalog?point_id=kp-1&chapter=%E6%9C%89%E7%90%86%E6%95%B0&question_type=single_choice&difficulty=basic");
    expect(inferQuestionType("证明：综合题")).toBe("composite");
    expect(pinTop(["a", "b", "c"], "c")).toEqual(["c", "a", "b"]);
    expect(moveUp(["a", "b"], "b")).toEqual(["b", "a"]);
    expect(moveDown(["a", "b"], "a")).toEqual(["b", "a"]);
    expect(orderedIssueItems(["b", "a"])).toEqual([
      { question_version_id: "b" },
      { question_version_id: "a" },
    ]);
  });

  it("asks the catalog for the selected point and drops unlabeled questions", async () => {
    installFetch(teacherHandler);
    await render(<TeacherPage />);
    await settle(() => document.body.textContent.includes("已标有理数") && document.body.textContent.includes("未标知识点"));
    expect(document.body.textContent).toContain("有理数加法");
    expect(document.body.textContent).toContain("+1");
    await act(async () => {
      setSelect(document.querySelector("select[name=catalog-point]"), "kp-1");
      setSelect(document.querySelector("select[name=catalog-chapter]"), "有理数");
      setSelect(document.querySelector("select[name=catalog-type]"), "single_choice");
      setSelect(document.querySelector("select[name=catalog-difficulty]"), "basic");
    });
    await settle(() => document.body.textContent.includes("按知识点检索仅展示已标该知识点的已核准题目"));
    expect(document.body.textContent).toContain("已标有理数");
    expect(document.body.textContent).not.toContain("未标知识点");
    const searched = calls.map((row) => row.path).filter((path) => path.startsWith("/api/catalog?"));
    expect(searched.some((path) => path.includes("point_id=kp-1") && path.includes("question_type=single_choice") && path.includes("difficulty=basic"))).toBe(true);
  });

  it("saves a difficulty from the question desk", async () => {
    const seen = [];
    installFetch((path, options) => {
      const method = String((options && options.method) || "GET").toUpperCase();
      if (path.startsWith("/api/catalog/") && method === "GET") {
        return jsonResponse(200, { question_version_id: "q-desk", subject_id: "math", stem: "桌面题干", answer_text: "3", options: [], point_ids: [], difficulty: "" });
      }
      if (path.startsWith("/api/knowledge/points") && method === "GET") return jsonResponse(200, { points: [] });
      if (path === "/api/knowledge/points" && method === "POST") {
        const body = JSON.parse(options.body);
        return jsonResponse(200, body);
      }
      if (path.endsWith("/revise") && method === "PUT") {
        const body = JSON.parse(options.body);
        seen.push(body);
        return jsonResponse(200, { question_version_id: "q-desk", subject_id: "math", stem: body.stem, answer_text: body.answer_text, difficulty: body.difficulty, point_ids: body.point_ids, options: body.options });
      }
      return jsonResponse(404, { code: "not_found", message: "not_found", request_id: "req-b15" });
    });
    const changed = [];
    const created = [];
    await render(
      <QuestionDesk
        item={{ question_version_id: "q-desk", subject_id: "math", stem: "桌面题干", answer_text: "3", difficulty: "" }}
        onPublish={() => {}}
        onChanged={(next) => changed.push(next)}
        onPointCreated={(point) => created.push(point)}
      />,
    );
    await settle(() => document.body.textContent.includes("编辑题目"));
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent.includes("编辑题目")).click();
    });
    await act(async () => {
      setSelect(document.querySelector("select[name=revise-difficulty]"), "medium");
      setInput(document.querySelector("input[name=new-point-name]"), "相反数");
      setInput(document.querySelector("input[name=new-point-chapter]"), "有理数");
    });
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent.includes("保存知识点")).click();
    });
    await settle(() => document.body.textContent.includes("相反数"));
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent === "保存").click();
    });
    await settle(() => seen.length === 1);
    expect(seen[0].difficulty).toBe("medium");
    expect(seen[0].point_ids).toHaveLength(1);
    expect(changed[0].difficulty).toBe("medium");
    expect(changed[0].point_ids).toEqual(seen[0].point_ids);
    expect(created[0].name).toBe("相反数");
  });

  it("issues papers in the basket order after a move", async () => {
    installFetch(teacherHandler);
    await render(<TeacherPage />);
    await settle(() => document.querySelectorAll(".catalog-tree input[type=checkbox]").length === 2);
    const boxes = [...document.querySelectorAll(".catalog-tree input[type=checkbox]")];
    await act(async () => {
      boxes[0].click();
      boxes[1].click();
    });
    await settle(() => document.body.textContent.includes("组卷篮 (2 题)"));
    const down = [...document.querySelectorAll("button[aria-label=下移]")];
    expect(down[0].disabled).toBe(false);
    expect(down[down.length - 1].disabled).toBe(true);
    expect(document.querySelector("button[aria-label=置顶]").disabled).toBe(true);
    await act(async () => {
      down[0].click();
    });
    const issueButton = () => [...document.querySelectorAll("button")].find((item) => item.textContent === "出卷");
    expect(issueButton().disabled).toBe(true);
    expect(document.body.textContent).toContain("勾选学生后就能出卷");
    await act(async () => {
      document.querySelector('[aria-label="发给谁"] input[type="checkbox"]').click();
    });
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent === "出卷").click();
    });
    await settle(() => calls.some((row) => row.path.split("?")[0] === "/api/practice/papers" && String((row.options && row.options.method) || "").toUpperCase() === "POST"));
    const posted = calls.find((row) => row.path.split("?")[0] === "/api/practice/papers" && String((row.options && row.options.method) || "").toUpperCase() === "POST");
    const body = JSON.parse(posted.options.body);
    expect(body.items).toEqual(orderedIssueItems(["q-plain", "q-tagged"]));
  });

  it("moves a basket row to the top", async () => {
    const order = [];
    await render(
      <BasketQueue
        chosen={["q-a", "q-b"]}
        items={[{ question_version_id: "q-a", stem: "甲", type: "solution", difficulty: "hard" }, { question_version_id: "q-b", stem: "乙", type: "single_choice", difficulty: "basic" }]}
        onChange={(next) => order.push(next)}
        onRemove={() => {}}
      />,
    );
    const pin = [...document.querySelectorAll("button[aria-label=置顶]")];
    expect(pin[0].disabled).toBe(true);
    expect(pin[1].disabled).toBe(false);
    await act(async () => {
      pin[1].click();
    });
    expect(order[0]).toEqual(["q-b", "q-a"]);
    expect(orderedIssueItems(order[0])).toEqual([
      { question_version_id: "q-b" },
      { question_version_id: "q-a" },
    ]);
  });
});
