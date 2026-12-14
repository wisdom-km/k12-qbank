import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { applyBranding, DEFAULT_BRAND } from "../src/branding.js";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-stu" : null) },
    text: async () => JSON.stringify(body),
  };
}

const session = { role: "teacher", display_name: "teacher-b2", csrf_token: "csrf-b2", user_id: "teacher-b2" };
const brand = { org_name: "合成机构", org_slogan: "合成标语", has_logo: false, logo_url: null, updated_at: "2026-12-05T00:00:00Z" };

const students = [
  { student_id: "stu-a", external_id: "202601", name: "合成甲", grade: "七年级", subject_id: "math", status: "active", confirmed_items: 4, wrong_items: 1, error_rate: 0.25, paper_count: 2 },
  { student_id: "stu-b", external_id: "202602", name: "", grade: "八年级", subject_id: "math", status: "active", confirmed_items: 0, wrong_items: 0, error_rate: null, paper_count: 0 },
];

function historyFor(studentId) {
  if (studentId === "stu-b") {
    return {
      student: { student_id: "stu-b", external_id: "202602", name: "", grade: "八年级", subject_id: "math", status: "active" },
      summary: { confirmed_items: 0, correct_items: 0, wrong_items: 0, error_rate: null, confirmed_papers: 0, total_papers: 0, top_weak_lesson: null },
      weak_groups: [],
      wrong_questions: [],
      papers: [],
    };
  }
  return {
    student: { student_id: "stu-a", external_id: "202601", name: "合成甲", grade: "七年级", subject_id: "math", status: "active" },
    summary: { confirmed_items: 4, correct_items: 3, wrong_items: 1, error_rate: 0.25, confirmed_papers: 1, total_papers: 2, top_weak_lesson: "有理数" },
    weak_groups: [{
      group_key: "book-b2|有理数",
      book_id: "book-b2",
      lesson_title: "有理数",
      total_confirmed: 2,
      wrong_count: 1,
      error_rate: 0.5,
      wrong_question_version_ids: ["q-live"],
      similar_question_version_ids: ["q-sim-1", "q-sim-2", "q-sim-3", "q-sim-4"],
    }],
    wrong_questions: [{
      paper_id: "paper-aaaa1111",
      paper_short_code: "paper-aa",
      issued_on: "2026-12-01",
      order_no: 1,
      question_version_id: "q-live",
      question_type: "fill",
      book_id: "book-b2",
      lesson_title: "有理数",
      stem: "$\\frac{1}{2}$",
      standard_answer: "1/2",
      verdict: "incorrect",
      corrected_transcription: "",
      comment: "合成评语",
      decided_at: "2026-12-01T00:00:00Z",
      retired: false,
      can_retry: true,
    }],
    papers: [{
      paper_id: "paper-aaaa1111",
      short_code: "paper-aa",
      issued_on: "2026-12-01",
      status: "可打印",
      item_count: 2,
      confirmed_count: 1,
      correct_count: 0,
      wrong_count: 1,
      done: false,
      source_paper_id: "",
      file_id: "file-b2",
    }],
  };
}

let posts = [];
let cleanup = () => {};

function installFetch(studentsBody) {
  posts = [];
  vi.stubGlobal("fetch", vi.fn((path, options) => {
    const method = String((options && options.method) || "GET").toUpperCase();
    const url = String(path);
    if (url === "/api/session") return Promise.resolve(jsonResponse(200, session));
    if (url === "/api/branding") return Promise.resolve(jsonResponse(200, brand));
    if (url === "/api/practice/students/summary") return Promise.resolve(jsonResponse(200, studentsBody));
    if (url.startsWith("/api/practice/students/") && url.endsWith("/history")) {
      const id = url.split("/")[4];
      return Promise.resolve(jsonResponse(200, historyFor(id)));
    }
    if (method === "POST" && url.split("?")[0] === "/api/practice/papers") {
      posts.push(JSON.parse(options.body));
      return Promise.resolve(jsonResponse(200, { paper_id: "paper-new-b2", status: "可打印", file_id: "file-new", source_paper_id: "" }));
    }
    if (method === "POST" && url === "/api/practice/papers/paper-new-b2/handout") {
      posts.push({ handout: true });
      return Promise.resolve(jsonResponse(200, { paper_id: "paper-new-b2", status: "已发放", file_id: "file-new" }));
    }
    return Promise.resolve(jsonResponse(404, { code: "not_found", message: "not_found" }));
  }));
}

async function renderAt(path) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>,
    );
  });
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
}

async function settle(ready) {
  for (let i = 0; i < 30; i += 1) {
    if (ready()) return;
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  throw new Error(document.body.textContent);
}

function buttonNamed(text) {
  return [...document.querySelectorAll("button")].find((item) => item.textContent.includes(text));
}

describe("student history", () => {
  beforeEach(() => {
    dropSession();
    applyBranding(DEFAULT_BRAND);
    window.localStorage.clear();
    cleanup = () => {};
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("filters the roster, switches students, and formats a stem", async () => {
    installFetch({ students });
    await renderAt("/students");
    await settle(() => document.body.textContent.includes("202601 · 合成甲"));
    const nav = [...document.querySelectorAll("a")].find((item) => item.textContent.includes("学生学情"));
    expect(nav.className).toContain("bg-light-primary");
    expect(document.body.textContent).toContain("1/2");
    expect(document.body.textContent).not.toContain("\\frac");
    expect(document.body.textContent).toContain("合成评语");
    expect(document.body.textContent).toContain("25.0%");
    const search = document.querySelector("[aria-label=搜学号或姓名]");
    await act(async () => {
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
      setter.call(search, "202602");
      search.dispatchEvent(new Event("input", { bubbles: true }));
    });
    const roster = [...document.querySelectorAll("aside button")].map((item) => item.textContent).join("");
    expect(roster).not.toContain("合成甲");
    expect(roster).toContain("202602");
    await act(async () => {
      const select = document.querySelector("[aria-label=切换学生]");
      const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set;
      setter.call(select, "stu-b");
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await settle(() => document.body.textContent.includes("暂无已确认错题"));
    expect(document.body.textContent).toContain("202602");
    expect(document.body.textContent).toContain("暂无有效数据");
  });

  it("issues the checked wrong item and hands the new paper out", async () => {
    installFetch({ students });
    await renderAt("/students/stu-a");
    await settle(() => document.body.textContent.includes("生成错题再练卷"));
    const box = document.querySelector("input[type=checkbox]");
    await act(async () => {
      box.click();
    });
    await settle(() => document.body.textContent.includes("已选 1 题"));
    await act(async () => {
      buttonNamed("生成错题再练卷").click();
    });
    await settle(() => document.body.textContent.includes("正式发放"));
    expect(document.body.textContent).toContain("打开 PDF");
    expect(posts[0].student_id).toBe("stu-a");
    expect(posts[0].items).toEqual([{ question_version_id: "q-live" }]);
    expect(JSON.stringify(posts[0])).not.toContain("合成甲");
    await act(async () => {
      buttonNamed("正式发放").click();
    });
    await settle(() => document.body.textContent.includes("已发放"));
    expect(posts.some((item) => item.handout)).toBe(true);
  });

  it("shows an empty roster without a blank page", async () => {
    installFetch({ students: [] });
    await renderAt("/students");
    await settle(() => document.body.textContent.includes("去题库与组卷"));
    expect(document.body.textContent).toContain("还没有可查看的学生");
    expect(document.body.textContent).toContain("授权学生列表 (0)");
  });
});
