import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { invalidateAcademicCache } from "../src/academic_subjects.js";
import { applyBranding, DEFAULT_BRAND } from "../src/branding.js";
import { GradePhotos } from "../src/grade_photos.jsx";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-b11" : null) },
    text: async () => JSON.stringify(body),
  };
}

const session = { role: "teacher", display_name: "teacher-b11", csrf_token: "csrf-b11", user_id: "teacher-b11" };
const brand = { org_name: "合成机构", org_slogan: "合成标语", has_logo: false, logo_url: null, updated_at: "2026-12-06T00:00:00Z" };

let cleanup = () => {};
let reportCalls = [];

function historyBody() {
  return {
    student: { student_id: "stu-a", external_id: "ext-b11", name: "合成甲", grade: "七年级", subject_id: "math", status: "active" },
    summary: { confirmed_items: 14, correct_items: 10, wrong_items: 4, error_rate: 0.25, confirmed_papers: 0, total_papers: 2, top_weak_lesson: "有理数" },
    knowledge_points: [],
    weak_groups: [{
      group_key: "book|有理数",
      lesson_title: "有理数",
      total_confirmed: 4,
      wrong_count: 2,
      error_rate: 0.5,
      wrong_question_version_ids: ["q-live"],
      similar_question_version_ids: ["q-sim"],
    }],
    wrong_questions: [{
      paper_id: "paper-b11",
      paper_short_code: "b11",
      order_no: 1,
      question_version_id: "q-live",
      lesson_title: "有理数",
      stem: "245 \\text{g}",
      standard_answer: "245",
      verdict: "incorrect",
      can_retry: true,
      retired: false,
    }],
    papers: [
      { paper_id: "paper-b11", short_code: "b11", item_count: 4, confirmed_count: 2, done: false, status: "批改中" },
      { paper_id: "paper-b12", short_code: "b12", item_count: 2, confirmed_count: 0, done: false, status: "已发放" },
    ],
  };
}

function reportStudent(id) {
  return {
    student_id: id,
    external_id: id === "stu-b" ? "ext-b" : "ext-a",
    name: id === "stu-b" ? "合成乙" : "合成甲",
    grade: "七年级",
    class_name: "1班",
    latest_score: null,
    delta: null,
    teacher_rating: null,
    record_count: 0,
  };
}

function reportBody(studentId, subject) {
  return {
    student: {
      student_id: studentId,
      external_id: studentId === "stu-b" ? "ext-b" : "ext-a",
      name: studentId === "stu-b" ? "合成乙" : "合成甲",
      grade: "七年级",
      class_name: "1班",
      subject_id: subject,
    },
    subject_id: subject,
    trajectory: [],
    summary: { latest_score: null, first_score: null, delta: null, confirmed_items: 0, record_count: 0 },
    abilities: { source: "empty", dimensions: [] },
    review: { teacher_rating: null, strengths: "", weaknesses: "", suggestions: "", updated_at: null },
    auto_summary: { strengths: "", weaknesses: "", suggestions: "" },
    available_terms: [],
    prerequisites: [],
    weak_points: [],
  };
}

function installFetch(mode) {
  reportCalls = [];
  vi.stubGlobal("fetch", vi.fn(async (path) => {
    const url = String(path);
    if (url === "/api/session") return jsonResponse(200, session);
    if (url === "/api/branding") return jsonResponse(200, brand);
    if (url === "/api/ai/status") return jsonResponse(200, { configured: false });
    if (url === "/api/practice/students/summary") {
      return jsonResponse(200, { students: [{ student_id: "stu-a", external_id: "ext-b11", name: "合成甲", grade: "七年级", confirmed_items: 14, wrong_items: 4, error_rate: 0.25 }] });
    }
    if (url.endsWith("/history")) return jsonResponse(200, historyBody());
    if (url.startsWith("/api/practice/analytics/class")) {
      return jsonResponse(200, {
        filters: { groups: [{ key: "全部", label: "全部", student_count: 1 }], dates: [], batches: [] },
        summary: { active_students: 1, confirmed_items: 4, avg_score: 80, max_score: 80, min_score: 80, pass_rate: 100 },
        mastery_overview: { avg_mastery: 50, mastered_pct: 0, basic_pct: 0, weak_pct: 100 },
        distribution: [],
        lessons: [{ group_key: "book|有理数", lesson_title: "有理数", mastery_rate: 50 }],
        focus_students: [],
      });
    }
    if (url.startsWith("/api/practice/reports/students")) {
      const subject = new URL(url, "http://local").searchParams.get("subject_id");
      if (mode === "empty-chinese" && subject === "chinese") return jsonResponse(200, { subject_id: subject, students: [] });
      if (mode === "switch-first" && subject === "chinese") return jsonResponse(200, { subject_id: subject, students: [reportStudent("stu-b")] });
      return jsonResponse(200, { subject_id: subject || "math", students: [reportStudent("stu-a"), reportStudent("stu-b")] });
    }
    if (url.includes("/report?")) {
      reportCalls.push(url);
      const subject = new URL(url, "http://local").searchParams.get("subject_id");
      const studentId = decodeURIComponent(url.split("/students/")[1].split("/")[0]);
      if (mode === "denied" && subject === "physics") {
        return jsonResponse(403, { code: "permission_denied", message: "permission_denied", request_id: "req-b11" });
      }
      return jsonResponse(200, reportBody(studentId, subject));
    }
    return jsonResponse(404, { code: "not_found", message: "not_found" });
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
  for (let i = 0; i < 40; i += 1) {
    if (ready()) return;
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  throw new Error(document.body.textContent);
}

function clickNamed(text) {
  const node = [...document.querySelectorAll("button, a")].find((item) => item.textContent.trim() === text);
  if (!node) throw new Error("missing " + text);
  node.click();
}

describe("batch b11 polish", () => {
  beforeEach(() => {
    dropSession();
    applyBranding(DEFAULT_BRAND);
    invalidateAcademicCache();
    window.localStorage.clear();
    cleanup = () => {};
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    invalidateAcademicCache();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("keeps knowledge mastery on the current student", async () => {
    installFetch("history");
    await renderAt("/students/stu-a");
    await settle(() => document.body.textContent.includes("全部批完纸卷"));
    expect(document.body.textContent).toContain("另有 1 份批改中");
    expect(document.body.textContent).toContain("历史纸卷档案");
    const tab = [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === "知识点掌握");
    expect(tab).toBeTruthy();
    expect([...document.querySelectorAll("a")].some((item) => item.getAttribute("href") === "/analytics#knowledge-mastery" && item.textContent.trim() === "知识点掌握")).toBe(false);
    await act(async () => {
      tab.click();
    });
    expect(tab.getAttribute("aria-current")).toBe("page");
    expect(document.body.textContent).toContain("暂无知识点打标数据");
    expect(document.body.textContent).toContain("有理数");
    expect(document.body.textContent).toContain("245 g");
    expect(document.body.textContent).not.toContain("班级平均正确率");
    expect(document.body.textContent).not.toContain("历史纸卷档案");
    await act(async () => {
      clickNamed("学生个人视图");
    });
    expect(document.body.textContent).toContain("历史纸卷档案");
    expect(document.body.textContent).toContain("全部批完纸卷");
  });

  it("focuses class knowledge mastery without leaving analytics", async () => {
    installFetch("class");
    await renderAt("/analytics");
    await settle(() => document.body.textContent.includes("班级平均完全正确率"));
    const tab = [...document.querySelectorAll("a")].find((item) => item.textContent.trim() === "知识点掌握");
    expect(tab.getAttribute("href")).toBe("/analytics#knowledge-mastery");
    await act(async () => {
      tab.click();
    });
    await settle(() => document.body.textContent.includes("班级课时与知识点掌握"));
    expect(document.body.textContent).not.toContain("班级平均正确率");
    expect([...document.querySelectorAll("a")].find((item) => item.textContent.trim() === "知识点掌握").getAttribute("aria-current")).toBe("page");
    await act(async () => {
      clickNamed("班级学情");
    });
    await settle(() => document.body.textContent.includes("班级平均完全正确率"));
  });

  it("shows an empty subject card instead of permission_denied", async () => {
    installFetch("empty-chinese");
    await renderAt("/reports/stu-a");
    await settle(() => document.body.textContent.includes("阶段性学习报告"));
    await act(async () => {
      clickNamed("语文");
    });
    await settle(() => document.body.textContent.includes("当前学科暂无已授权学生或学习数据"));
    expect(document.body.textContent).not.toContain("permission_denied");
    expect(document.querySelector('[role="alert"]')).toBeNull();
    expect([...document.querySelectorAll("button")].some((item) => item.textContent.includes("导出 PDF"))).toBe(false);
    expect([...document.querySelectorAll("button")].some((item) => item.textContent.trim() === "编辑评价")).toBe(false);
    expect(reportCalls.some((url) => url.includes("subject_id=chinese"))).toBe(false);
  });

  it("moves to the first authorized student instead of requesting the old report", async () => {
    installFetch("switch-first");
    await renderAt("/reports/stu-a");
    await settle(() => document.body.textContent.includes("ext-a · 合成甲"));
    await act(async () => {
      clickNamed("语文");
    });
    await settle(() => document.body.textContent.includes("语文 · 阶段测试成绩趋势折线图"));
    expect(document.body.textContent).not.toContain("permission_denied");
    expect(reportCalls.some((url) => url.includes("/stu-a/") && url.includes("subject_id=chinese"))).toBe(false);
    expect(reportCalls.some((url) => url.includes("/stu-b/") && url.includes("subject_id=chinese"))).toBe(true);
  });

  it("maps a direct 403 report to a friendly card", async () => {
    installFetch("denied");
    await renderAt("/reports/stu-a");
    await settle(() => document.body.textContent.includes("阶段性学习报告"));
    await act(async () => {
      clickNamed("物理");
    });
    await settle(() => document.body.textContent.includes("暂未开通该生此学科权限或暂无数据"));
    expect(document.body.textContent).not.toContain("permission_denied");
    expect(document.querySelector('[role="alert"]')).toBeNull();
  });

  it("keeps the intake photo at its natural ratio and aligns the zoom control", async () => {
    URL.createObjectURL = vi.fn(() => "blob:photo-b11");
    URL.revokeObjectURL = vi.fn();
    vi.stubGlobal("fetch", vi.fn(async () => ({
      ok: true,
      status: 200,
      blob: async () => new Blob([Uint8Array.from([1, 2, 3])], { type: "image/jpeg" }),
    })));
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    await act(async () => {
      root.render(
        <GradePhotos
          paperId="paper-b11"
          call={async () => ({ pages: [{ page_no: 1, received: true, intake_id: "in-1" }] })}
        />,
      );
    });
    cleanup = () => {
      act(() => root.unmount());
      host.remove();
    };
    await settle(() => host.querySelector("img"));
    const image = host.querySelector("img");
    expect(image.className).toContain("object-contain");
    expect(image.className).toContain("max-h-full");
    expect(image.className).not.toContain("75vh");
    expect(image.className).toContain("w-auto");
    expect(image.className).toContain("h-auto");
    const frame = image.parentElement;
    expect(frame.className).toContain("items-center");
    expect(frame.className).toContain("justify-center");
    expect(frame.className).not.toContain("items-stretch");
    const zoom = host.querySelector('[aria-label="放大"]');
    const page = [...host.querySelectorAll("button")].find((item) => item.textContent.trim() === "第 1 页");
    expect(zoom.className).not.toContain("h-10");
    expect(zoom.textContent.trim()).toBe("");
    expect(page.className).toContain("h-10");
    expect(zoom.parentElement.className).toContain("items-center");
    expect(host.querySelector("[data-photo-frame]").className).toContain("flex-1");
  });

  it("hides the desktop settings nav item and keeps it in the account menu", async () => {
    installFetch("shell");
    await renderAt("/");
    await settle(() => document.body.textContent.includes("退出登录"));
    const more = document.querySelector('nav[aria-label="更多"]');
    const settings = [...more.querySelectorAll("a")].find((item) => item.textContent.includes("设置"));
    expect(settings.closest("div").className).toContain("lg:hidden");
    expect(document.querySelector('[data-account-menu] a[href="/settings"]').textContent).toContain("设置");
    expect(document.querySelector('[aria-label="系统设置"]')).toBeNull();
  });
});
