import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { GradePage } from "../src/grade_page.jsx";
import { resetAdminView, resetTeacherView } from "../src/nav_state.js";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-u1" : null) },
    text: async () => JSON.stringify(body),
    blob: async () => new Blob([JSON.stringify(body)], { type: "application/json" }),
  };
}

const teacher = {
  role: "teacher",
  display_name: "teacher-u1",
  csrf_token: "csrf-u1",
  actor_teacher_id: "teacher-u1",
  user_id: "teacher-u1",
  student_ids: ["student-u1-a", "student-u1-b"],
  question_version_id: "q-ready",
};

const admin = {
  role: "admin",
  display_name: "admin-u1",
  csrf_token: "csrf-u1",
  actor_teacher_id: "admin-u1",
  user_id: "admin-u1",
  student_ids: [],
  question_version_id: "q-ready",
};

const students = {
  students: [
    { student_id: "student-u1-a", external_id: "u1-01", name: "合成甲", grade: "", subject_id: "math", status: "active" },
    { student_id: "student-u1-b", external_id: "u1-02", name: "", grade: "", subject_id: "math", status: "active" },
  ],
};

const items = [
  {
    question_version_id: "q-ready",
    subject_id: "math",
    stem: "合成题干甲",
    answer_text: "2",
    question_approved: true,
    answer_approved: true,
    retired: false,
    type: "填空",
  },
  {
    question_version_id: "q-draft",
    subject_id: "math",
    stem: "合成题干乙",
    answer_text: "0",
    question_approved: false,
    answer_approved: false,
    retired: false,
    type: "选择",
  },
];

let cleanup = () => {};

function installFetch(handler) {
  vi.stubGlobal("fetch", vi.fn((path, options) => Promise.resolve(handler(String(path), options || {}))));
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
  return host;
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

function buttonIncluding(text) {
  return [...document.querySelectorAll("button")].find((item) => item.textContent.includes(text));
}

function headings() {
  return [...document.querySelectorAll("h2")].map((item) => item.textContent);
}

function setValue(input, value) {
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
  setter.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
  input.dispatchEvent(new Event("change", { bubbles: true }));
}

function teacherRoutes(path) {
  if (path === "/api/session") return jsonResponse(200, teacher);
  if (path === "/api/students") return jsonResponse(200, students);
  if (path === "/api/catalog") return jsonResponse(200, { items });
  if (path.startsWith("/api/catalog/")) return jsonResponse(200, items[0]);
  if (path === "/api/layout/templates") return jsonResponse(200, { templates: [{ template_id: "builtin-default", name: "系统默认 A4", is_default: true }] });
  if (path === "/api/practice/papers") return jsonResponse(200, { count: 0, papers: [] });
  if (String(path).endsWith("/intake")) return jsonResponse(200, { pages: [] });
  return jsonResponse(404, { code: "not_found", message: "not_found", request_id: "req-u1" });
}

function adminRoutes(path) {
  if (path === "/api/session") return jsonResponse(200, admin);
  if (path === "/api/account/sessions") return jsonResponse(200, { sessions: [] });
  if (path === "/api/admin/teachers") return jsonResponse(200, { teachers: [] });
  if (path === "/api/admin/students") return jsonResponse(200, { students: [] });
  if (path === "/api/admin/grants") return jsonResponse(200, { grants: [] });
  if (path === "/api/admin/audit") return jsonResponse(200, { events: [] });
  if (path === "/api/admin/errors") return jsonResponse(200, { errors: [] });
  if (path.startsWith("/api/admin/ai/accuracy")) {
    return jsonResponse(200, { current_threshold: 0.6, available_models: [], runs: { total: 0 }, items: { decided_total: 0 }, thresholds: [] });
  }
  if (path.startsWith("/api/layout")) return jsonResponse(200, { templates: [], items: [] });
  if (path.startsWith("/api/catalog")) return jsonResponse(200, { items: [] });
  return jsonResponse(200, {});
}

describe("apple hig shell", () => {
  beforeEach(() => {
    dropSession();
    resetTeacherView();
    resetAdminView();
    cleanup = () => {};
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    resetTeacherView();
    resetAdminView();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("shows the teacher nav without the admin link", async () => {
    installFetch(teacherRoutes);
    await renderAt("/");
    await settle(() => document.body.textContent.includes("已登录：teacher teacher-u1"));
    expect(document.querySelector('a[href="/admin"]')).toBeNull();
    expect(buttonIncluding("注销").textContent).toBe("注销");
    expect(document.body.textContent).toContain("工作台总览（默认）");
    expect(document.body.textContent).toContain("番茄教育");
    expect(document.body.textContent).toContain("软件出品公司：光束科技有限公司");
  });

  it("shows the admin link only for an admin", async () => {
    installFetch(adminRoutes);
    await renderAt("/admin");
    await settle(() => document.body.textContent.includes("已登录：admin admin-u1"));
    expect(document.querySelector('a[href="/admin"]')).toBeTruthy();
    expect(buttonIncluding("注销").textContent).toBe("注销");
    expect(document.body.textContent).toContain("切换回老师工作台 (/)");
  });

  it("focuses a teacher view and filters the real catalog", async () => {
    installFetch(teacherRoutes);
    await renderAt("/");
    await settle(() => document.querySelectorAll(".catalog-tree input[type=checkbox]").length === 1);
    expect(buttonIncluding("工作台总览（默认）").getAttribute("aria-pressed")).toBe("true");
    expect(buttonIncluding("题库与组卷").getAttribute("aria-pressed")).toBe("false");
    expect(buttonIncluding("收卷与缺页").getAttribute("aria-pressed")).toBe("false");
    expect(document.body.textContent).toContain("拍照或从相册选");
    expect(document.body.textContent).toContain("u1-01 · 合成甲");
    expect(document.body.textContent).toContain("u1-02");
    expect(document.body.textContent).not.toContain("student-u1-b");
    await act(async () => {
      setValue(document.querySelector("input[name=catalog-query]"), "合成题干乙");
    });
    expect(document.querySelector(".catalog-tree").textContent).toContain("合成题干乙");
    expect(document.querySelector(".catalog-tree").textContent).not.toContain("合成题干甲");
    await act(async () => {
      setValue(document.querySelector("input[name=catalog-query]"), "");
      buttonIncluding("待核验").click();
    });
    expect(document.querySelectorAll(".catalog-tree input[type=checkbox]").length).toBe(0);
    await act(async () => {
      buttonIncluding("可出卷").click();
    });
    expect(document.querySelector(".catalog-tree").textContent).toContain("合成题干甲");
    expect(document.querySelector(".catalog-tree").textContent).not.toContain("合成题干乙");
    await act(async () => {
      buttonIncluding("题库与组卷").click();
    });
    expect(buttonIncluding("题库与组卷").getAttribute("aria-pressed")).toBe("true");
    expect(buttonIncluding("工作台总览（默认）").getAttribute("aria-pressed")).toBe("false");
    expect(document.body.textContent).toContain("核验");
    expect(document.body.textContent).not.toContain("拍照或从相册选");
    await act(async () => {
      buttonIncluding("收卷与缺页").click();
    });
    expect(buttonIncluding("收卷与缺页").getAttribute("aria-pressed")).toBe("true");
    expect(buttonIncluding("题库与组卷").getAttribute("aria-pressed")).toBe("false");
    expect(document.body.textContent).toContain("已收照片数");
    expect(document.querySelector("input[name=catalog-query]")).toBeNull();
  });

  it("focuses one admin module and keeps its controls", async () => {
    installFetch(adminRoutes);
    await renderAt("/admin");
    await settle(() => headings().includes("整书导入") && headings().includes("卷面模板") && headings().includes("逐题排版复核台"));
    await act(async () => {
      buttonIncluding("卷面模板画布").click();
    });
    expect(headings()).toContain("卷面模板");
    expect(document.querySelector("input[name=template-name]")).toBeTruthy();
    expect(headings()).not.toContain("整书导入");
    expect(headings()).not.toContain("逐题排版复核台");
    await act(async () => {
      buttonIncluding("逐题排版复核").click();
    });
    expect(headings()).toContain("逐题排版复核台");
    expect(document.querySelector("select[name=layout-question]")).toBeTruthy();
    expect(headings()).not.toContain("卷面模板");
    await act(async () => {
      buttonIncluding("全部模块").click();
    });
    expect(headings()).toContain("整书导入");
    expect(headings()).toContain("卷面模板");
  });
});

function reviewBody(extra) {
  return {
    paper_id: "paper-u1",
    student_id: "student-u1-a",
    threshold: 0.6,
    confirmed: 0,
    total: 1,
    correct: 0,
    done: false,
    mismatch_pages: [],
    items: [
      {
        order_no: 1,
        question_type: "fill_blank",
        stem: "合成题干甲",
        standard_answer: "2",
        page_no: 1,
        intake_status: "received",
        stale: false,
        suggestion: {
          run_id: "run-u1",
          transcription: "2",
          confidence: 0.91,
          verdict: "correct",
          reason: "一致",
          judged_by: "local",
          unreadable: false,
          needs_review: false,
        },
        decision: null,
      },
    ],
    ...extra,
  };
}

async function renderGrade(call) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(
      <MemoryRouter>
        <GradePage paperId="paper-u1" call={call} />
      </MemoryRouter>,
    );
  });
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
  return host;
}

describe("grade photo column", () => {
  beforeEach(() => {
    cleanup = () => {};
    URL.createObjectURL = vi.fn(() => "blob:photo-u1");
    URL.revokeObjectURL = vi.fn();
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("shows the intake photo and still grades when the photo is missing", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: true,
        status: 200,
        blob: async () => new Blob([Uint8Array.from([1, 2, 3])], { type: "image/jpeg" }),
      })),
    );
    const pages = [
      { page_no: 1, received: true, intake_id: "in-1", uploaded_at: "2026-12-04T01:02:00Z" },
      { page_no: 2, received: true, intake_id: "in-2", uploaded_at: "2026-12-04T01:03:00Z" },
    ];
    const host = await renderGrade(async (path) => {
      if (String(path).endsWith("/intake")) return { pages };
      if (String(path) === "/api/students") return students;
      return reviewBody();
    });
    await settle(() => host.querySelector("img"));
    expect(host.textContent).toContain("u1-01 · 合成甲");
    expect(host.querySelector("img").getAttribute("alt")).toContain("第 1 页");
    const zoom = host.querySelector('[aria-label="放大原图"]');
    await act(async () => {
      zoom.click();
    });
    expect(host.querySelector('[aria-label="还原原图"]')).toBeTruthy();
    await act(async () => {
      buttonIncluding("第 2 页").click();
    });
    await settle(() => host.querySelector("img").getAttribute("alt").includes("第 2 页"));
    cleanup();
    const empty = await renderGrade(async (path) => {
      if (String(path).endsWith("/intake")) return { pages: [] };
      if (String(path) === "/api/students") return { students: [] };
      return reviewBody();
    });
    await settle(() => empty.textContent.includes("这张卷还没有收卷照片，可以先手评。"));
    expect([...empty.querySelectorAll("button")].some((item) => item.textContent === "采用")).toBe(true);
    cleanup();
    const archived = await renderGrade(async (path) => {
      if (String(path).endsWith("/intake")) {
        const error = new Error("archived");
        error.status = 410;
        throw error;
      }
      return reviewBody();
    });
    await settle(() => archived.textContent.includes("收卷原图已归档，仍可手评。"));
    expect([...archived.querySelectorAll("button")].some((item) => item.textContent === "采用")).toBe(true);
  });

  it("names the student from the paper list when review omits student id", async () => {
    const calls = [];
    const review = reviewBody();
    delete review.student_id;
    const host = await renderGrade(async (path) => {
      const url = String(path);
      calls.push(url);
      if (url === "/api/practice/papers") {
        return {
          papers: [{ paper_id: "paper-u1", student_id: "student-u1-a", printed_external_id: "u1-01" }],
        };
      }
      if (url === "/api/students") return students;
      if (url.endsWith("/intake")) return { pages: [] };
      return review;
    });
    await settle(() => host.textContent.includes("u1-01 · 合成甲"));
    expect(host.textContent).not.toContain("student-u1-a");
    expect(calls.filter((url) => url === "/api/students")).toHaveLength(1);
    const adopt = [...host.querySelectorAll("button")].find((item) => item.textContent === "采用");
    await act(async () => {
      adopt.click();
    });
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(calls.filter((url) => url === "/api/students")).toHaveLength(1);
    expect(host.textContent).toContain("u1-01 · 合成甲");
  });
});
