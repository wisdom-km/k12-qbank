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
  if (path.split("?")[0] === "/api/practice/papers") return jsonResponse(200, { count: 0, papers: [] });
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
    await settle(() => document.body.textContent.includes("退出登录"));
    expect(document.querySelector('a[href="/admin"]')).toBeNull();
    expect(buttonIncluding("退出登录").textContent).toBe("退出登录");
    expect(document.body.textContent).toContain("AI 批改台");
    expect(document.body.textContent).not.toContain("工作台总览");
    expect(document.body.textContent).toContain("番茄教育");
    expect(document.body.textContent).not.toContain("软件出品公司");
  });

  it("shows the admin link only for an admin", async () => {
    installFetch(adminRoutes);
    await renderAt("/admin");
    await settle(() => document.body.textContent.includes("退出登录"));
    expect(document.body.textContent).toContain("机构配置与治理");
    expect(document.body.textContent).toContain("返回老师工作台");
    expect(document.body.textContent).not.toContain("题库与组卷");
    expect(buttonIncluding("退出登录").textContent).toBe("退出登录");
    expect(document.body.textContent).not.toContain("切换回老师工作台");
    expect(document.querySelector('[data-account-menu] a[href="/settings"]')).toBeNull();
  });

  it("filters the catalog and keeps intake on its own route", async () => {
    installFetch(teacherRoutes);
    await renderAt("/");
    await settle(() => document.querySelectorAll(".catalog-tree input[type=checkbox]").length === 1);
    const primary = [...document.querySelectorAll('nav[aria-label="主导航"] a')].map((item) => item.textContent);
    expect(primary.some((text) => text.includes("题库与组卷"))).toBe(true);
    expect(primary.some((text) => text.includes("收卷与缺页"))).toBe(true);
    expect(primary.some((text) => text.includes("AI 批改台"))).toBe(true);
    expect(primary.some((text) => text.includes("学生学情"))).toBe(true);
    expect(primary.some((text) => text.includes("学习报告"))).toBe(true);
    expect(primary.some((text) => text.includes("知识库"))).toBe(true);
    expect(primary.some((text) => text.includes("备课与课次"))).toBe(true);
    expect(primary.some((text) => text.includes("错题中心"))).toBe(true);
    expect(primary.some((text) => text.includes("今日待办"))).toBe(true);
    expect(primary).toHaveLength(9);
    expect(document.querySelector('nav[aria-label="主导航"] a[href="/"]').getAttribute("aria-current")).toBe("page");
    expect(document.body.textContent).not.toContain("工作台总览");
    expect(document.body.textContent).not.toContain("拍照或从相册选");
    expect(document.body.textContent).toContain("组卷篮");
    expect(document.body.textContent).toContain("原题核验");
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
      [...document.querySelectorAll("button")].find((item) => item.textContent.includes("点击核验")).click();
    });
    expect(document.body.textContent).toContain("核准并发布");
    await act(async () => {
      buttonIncluding("可出卷").click();
    });
    expect(document.querySelector(".catalog-tree").textContent).toContain("合成题干甲");
    expect(document.querySelector(".catalog-tree").textContent).not.toContain("合成题干乙");
    await act(async () => {
      document.querySelector('a[href="/intake"]').click();
    });
    await settle(() => document.body.textContent.includes("收卷与缺页追踪"));
    expect(document.querySelector('a[href="/intake"]').getAttribute("aria-current")).toBe("page");
    expect(document.body.textContent).toContain("已收照片数");
    expect(document.querySelector("input[name=catalog-query]")).toBeNull();
  });

  it("focuses one admin module and keeps its controls", async () => {
    installFetch(adminRoutes);
    await renderAt("/admin");
    await settle(() => document.body.textContent.includes("机构品牌与校历"));
    expect(buttonIncluding("全部模块")).toBeUndefined();
    await act(async () => {
      buttonIncluding("整书导入").click();
    });
    await settle(() => headings().includes("整书导入") && !headings().includes("卷面模板"));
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
    expect(buttonIncluding("全部模块")).toBeUndefined();
    expect(headings()).toContain("逐题排版复核台");
    expect(headings()).not.toContain("整书导入");
    expect(headings()).not.toContain("卷面模板");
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
    const zoom = host.querySelector('[aria-label="放大"]');
    await act(async () => {
      zoom.click();
    });
    expect(host.textContent).toContain("150%");
    expect(host.querySelector("[data-photo-frame]").className).toContain("overflow-x-scroll");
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
    await settle(() => empty.textContent.includes("这张卷还没有收卷照片，请先收卷拍照后再批改。"));
    expect([...empty.querySelectorAll("button")].some((item) => item.textContent === "确认采纳")).toBe(true);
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
    expect([...archived.querySelectorAll("button")].some((item) => item.textContent === "确认采纳")).toBe(true);
  });

  it("names the student from the paper list when review omits student id", async () => {
    const calls = [];
    const review = reviewBody();
    delete review.student_id;
    const host = await renderGrade(async (path) => {
      const url = String(path);
      calls.push(url);
      if (url.split("?")[0] === "/api/practice/papers") {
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
    const adopt = [...host.querySelectorAll("button")].find((item) => item.textContent === "确认采纳");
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

describe("u3 stitch parity", () => {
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

  it("opens the grading desk, keeps confirmed cards quiet, and switches papers", async () => {
    installFetch((path) => {
      const url = String(path);
      if (url === "/api/session") return jsonResponse(200, teacher);
      if (url === "/api/students") return jsonResponse(200, students);
      if (url === "/api/catalog") return jsonResponse(200, { items });
      if (url.startsWith("/api/catalog/")) return jsonResponse(200, items[0]);
      if (url.startsWith("/api/layout")) return jsonResponse(200, { templates: [] });
      if (url.split("?")[0] === "/api/practice/papers") {
        return jsonResponse(200, {
          papers: [
            { paper_id: "paper-photo", status: "已发放", issued_on: "2026-12-02", student_id: "student-u1-a", printed_external_id: "u1-01", page_count: 1, has_received: true, recheck_count: 0 },
            { paper_id: "paper-plain", status: "已发放", issued_on: "2026-12-01", student_id: "student-u1-a", printed_external_id: "u1-01", page_count: 1, has_received: true, recheck_count: 0 },
          ],
          nav_badges: { grading_ready_papers: 2, intake_missing_papers: 0, recheck_papers: 0 },
        });
      }
      if (url.endsWith("/papers/paper-photo/intake")) {
        return jsonResponse(200, { page_count: 1, pages: [{ page_no: 1, received: true, intake_id: "in-photo" }] });
      }
      if (url.endsWith("/intake")) return jsonResponse(200, { page_count: 1, pages: [{ page_no: 1, received: false }] });
      if (url.endsWith("/review")) {
        return jsonResponse(200, {
          paper_id: "paper-photo",
          student_id: "student-u1-a",
          threshold: 0.6,
          confirmed: 1,
          total: 2,
          correct: 1,
          done: false,
          mismatch_pages: [],
          items: [
            {
              order_no: 1,
              question_type: "fill_blank",
              stem: "已确认题干",
              standard_answer: "2",
              page_no: 1,
              intake_status: "received",
              stale: false,
              suggestion: { verdict: "correct", confidence: 0.9, judged_by: "local", transcription: "2", needs_review: false },
              decision: { verdict: "correct", source: "adopted", comment: "" },
            },
            {
              order_no: 2,
              question_type: "fill_blank",
              stem: "待确认题干",
              standard_answer: "3",
              page_no: 1,
              intake_status: "received",
              stale: false,
              suggestion: { verdict: "incorrect", confidence: 0.4, judged_by: "local", transcription: "9", needs_review: true },
              decision: null,
            },
          ],
        });
      }
      return jsonResponse(200, {});
    });
    await renderAt("/");
    await settle(() => {
      const link = document.querySelector('nav[aria-label="主导航"] a[href="/grading"]');
      return Boolean(link && link.textContent.includes("2"));
    });
    const tabs = [...document.querySelectorAll('nav[aria-label="快捷导航"] a')].map((item) => item.textContent);
    expect(tabs).toEqual(["今日", "题库", "收卷", "批改", "学情"]);
    await act(async () => {
      document.querySelector('nav[aria-label="主导航"] a[href="/grading"]').click();
    });
    await settle(() => document.body.textContent.includes("老师已确认 · 对") && document.body.textContent.includes("待确认题干"));
    expect(document.querySelector('nav[aria-label="主导航"] a[href="/grading"]').getAttribute("aria-current")).toBe("page");
    const pending = [...document.querySelectorAll("ol li")].find((item) => item.textContent.includes("第 2 题"));
    expect(pending.className).toContain("needs-review");
    expect(pending.querySelector("article").className).toContain("border-2");
    const confirmed = [...document.querySelectorAll("ol li")].find((item) => item.textContent.includes("第 1 题"));
    expect([...confirmed.querySelectorAll("button")].some((item) => item.textContent === "确认采纳")).toBe(false);
    await act(async () => {
      [...confirmed.querySelectorAll("button")].find((item) => item.textContent === "修改").click();
    });
    expect(confirmed.querySelector('[aria-label="结论"]')).toBeTruthy();
    const picker = document.querySelector('[aria-label="切换纸卷"]');
    expect(picker).toBeTruthy();
    const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set;
    await act(async () => {
      setter.call(picker, "paper-plain");
      picker.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await settle(() => document.querySelector('section[aria-label="收卷原图"] .font-mono').textContent === "#paper-pl");
  });
});
