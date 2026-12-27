import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { invalidateAcademicCache } from "../src/academic_subjects.js";
import { dropSession } from "../src/auth.js";
import { applyBranding, DEFAULT_BRAND } from "../src/branding.js";
import { AdminPage } from "../src/admin_page.jsx";
import { resetAdminView } from "../src/nav_state.js";
import { AppRoutes } from "../src/routes.jsx";

const CARD_TITLE = "甲甲标准卡标题";
const STUDENT_NAME = "stu-m07c-a";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-m07c" : null) },
    text: async () => JSON.stringify(body),
  };
}

const teachers = [{ user_id: "teacher-1", username: "teacher-one", status: "active" }];
const students = [{
  student_id: "student-1",
  external_id: "m07c-a",
  name: "学生甲",
  grade: "初一",
  class_name: "1班",
  subject_id: "math",
  status: "active",
}];

let account = { student_id: "student-1", issued: false, user_id: "", username: "", status: "" };
let grant = {
  student_id: "stu-a",
  subject_id: "math",
  allow_mistakes: true,
  allow_mistake_answers: false,
  allow_mistake_images: false,
  allow_reports: true,
  allow_boards: false,
  daily_card_limit: 10,
  daily_minutes_target: 20,
};
let cleanup = () => {};
let sessionMode = "student";

const studentSession = {
  role: "student",
  display_name: STUDENT_NAME,
  user_id: "user-m07c-a",
  csrf_token: "csrf-student",
  student_id: "stu-a",
  student_ids: [],
};

function installAdminFetch() {
  account = { student_id: "student-1", issued: false, user_id: "", username: "", status: "" };
  vi.stubGlobal("fetch", vi.fn((path, options) => {
    const url = String(path);
    const method = String((options && options.method) || "GET").toUpperCase();
    if (url === "/api/admin/teachers") return Promise.resolve(jsonResponse(200, { teachers }));
    if (url === "/api/admin/students") return Promise.resolve(jsonResponse(200, { students }));
    if (url === "/api/admin/grants") return Promise.resolve(jsonResponse(200, { grants: [] }));
    if (url === "/api/admin/audit") return Promise.resolve(jsonResponse(200, { events: [] }));
    if (url === "/api/admin/errors") return Promise.resolve(jsonResponse(200, { errors: [] }));
    if (url === "/api/session") {
      return Promise.resolve(jsonResponse(200, { role: "admin", user_id: "admin-m07c", display_name: "admin-m07c", csrf_token: "csrf-admin" }));
    }
    if (url === "/api/account/sessions") return Promise.resolve(jsonResponse(200, { sessions: [] }));
    if (url === "/api/branding") return Promise.resolve(jsonResponse(200, { org_name: "番茄教育", org_slogan: "", has_logo: false, logo_url: null }));
    if (url.startsWith("/api/students")) return Promise.resolve(jsonResponse(200, { students }));
    if (url === "/api/admin/students/student-1/account" && method === "GET") return Promise.resolve(jsonResponse(200, account));
    if (url === "/api/admin/students/student-1/account" && method === "POST") {
      const body = JSON.parse(options.body);
      account = { student_id: "student-1", issued: true, user_id: "user-m07c-a", username: body.login_name || "m07c-a", status: "active", role: "student" };
      return Promise.resolve(jsonResponse(200, account));
    }
    if (url === "/api/admin/students/student-1/account/reset-password") {
      account = { ...account, issued: true, status: "active" };
      return Promise.resolve(jsonResponse(200, account));
    }
    if (url === "/api/admin/students/student-1/account/status") {
      const body = JSON.parse(options.body);
      account = { ...account, issued: true, status: body.status };
      return Promise.resolve(jsonResponse(200, account));
    }
    return Promise.resolve(jsonResponse(200, {}));
  }));
}

function installTeacherFetch() {
  grant = {
    student_id: "stu-a",
    subject_id: "math",
    allow_mistakes: true,
    allow_mistake_answers: false,
    allow_mistake_images: false,
    allow_reports: true,
    allow_boards: false,
    daily_card_limit: 10,
    daily_minutes_target: 20,
  };
  vi.stubGlobal("fetch", vi.fn((path, options) => {
    const url = String(path);
    const method = String((options && options.method) || "GET").toUpperCase();
    if (url === "/api/session") {
      return Promise.resolve(jsonResponse(200, { role: "teacher", display_name: "teacher-m07c", user_id: "teacher-m07c", csrf_token: "csrf-teacher", student_ids: ["stu-a"] }));
    }
    if (url === "/api/branding") return Promise.resolve(jsonResponse(200, { org_name: "番茄教育", org_slogan: "", has_logo: false, logo_url: null }));
    if (url === "/api/practice/students/summary") {
      return Promise.resolve(jsonResponse(200, { students: [{ student_id: "stu-a", external_id: "m07c-a", name: "学生甲", grade: "七年级", subject_id: "math", status: "active", confirmed_items: 0, wrong_items: 0, error_rate: null, paper_count: 0 }] }));
    }
    if (url.endsWith("/history")) {
      return Promise.resolve(jsonResponse(200, {
        student: { student_id: "stu-a", external_id: "m07c-a", name: "学生甲", grade: "七年级", subject_id: "math", status: "active" },
        summary: { confirmed_items: 0, correct_items: 0, wrong_items: 0, error_rate: null, confirmed_papers: 0, total_papers: 0, top_weak_lesson: null },
        weak_groups: [],
        wrong_questions: [],
        papers: [],
      }));
    }
    if (url.indexOf("/portal-grants") >= 0 && method === "GET") return Promise.resolve(jsonResponse(200, grant));
    if (url.indexOf("/portal-grants") >= 0 && method === "PUT") {
      grant = { ...grant, ...JSON.parse(options.body) };
      return Promise.resolve(jsonResponse(200, grant));
    }
    if (url.indexOf("/api/knowledge/cards") >= 0) {
      return Promise.resolve(jsonResponse(200, {
        cards: [
          { card_id: "card-ok", title: CARD_TITLE, status: "approved", scope: "org_standard", subject_id: "math" },
          { card_id: "card-draft", title: "草稿卡不可选", status: "draft", scope: "org_standard", subject_id: "math" },
          { card_id: "card-private", title: "私有卡不可选", status: "approved", scope: "teacher_private", subject_id: "math" },
        ],
      }));
    }
    if (url.indexOf("/review-cards") >= 0 && method === "POST") return Promise.resolve(jsonResponse(200, { record_id: "srev-m07c" }));
    if (url.startsWith("/api/practice/papers")) return Promise.resolve(jsonResponse(200, { papers: [] }));
    return Promise.resolve(jsonResponse(200, { items: [], papers: [], students: [], nav_badges: {} }));
  }));
}

function installStudentFetch() {
  vi.stubGlobal("fetch", vi.fn((path, options) => {
    const url = String(path);
    if (url === "/api/branding") return Promise.resolve(jsonResponse(200, { org_name: "番茄教育", org_slogan: "", has_logo: false, logo_url: null }));
    if (url === "/api/logout") return Promise.resolve(jsonResponse(200, {}));
    if (url === "/api/session") {
      if (sessionMode === "none") return Promise.resolve(jsonResponse(401, { code: "unauthenticated", message: "sign in" }));
      return Promise.resolve(jsonResponse(200, studentSession));
    }
    if (url.indexOf("/api/student/today") >= 0) {
      return Promise.resolve(jsonResponse(200, {
        subject_id: "math",
        assigned_task_count: 1,
        pending_correction_count: 0,
        pending_verification_count: 0,
        due_total: 1,
        estimated_minutes: 20,
        remaining_count: 1,
        daily_card_limit: 10,
        cards: [{ record_id: "rec-m07c", card_id: "card-ok", source_kind: "teacher_task", revision: 1 }],
      }));
    }
    if (url.indexOf("/api/student/") >= 0) return Promise.resolve(jsonResponse(200, { subject_id: "math", cards: [], mistakes: [], open: true, reports: [] }));
    return Promise.resolve(jsonResponse(200, {}));
  }));
}

async function renderNode(node) {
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

async function renderAt(path) {
  await renderNode(
    <MemoryRouter initialEntries={[path]}>
      <AppRoutes />
    </MemoryRouter>,
  );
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

function setValue(node, value) {
  const proto = node.tagName === "SELECT" ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
  setter.call(node, value);
  node.dispatchEvent(new Event(node.tagName === "SELECT" ? "change" : "input", { bubbles: true }));
}

function clickId(id) {
  const node = document.getElementById(id);
  if (!node) throw new Error("missing " + id);
  act(() => node.click());
}

describe("m07c portal admin and shared device", () => {
  beforeEach(() => {
    dropSession();
    resetAdminView();
    invalidateAcademicCache();
    applyBranding(DEFAULT_BRAND);
    sessionMode = "student";
    window.localStorage.clear();
    window.sessionStorage.clear();
    cleanup = () => {};
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    resetAdminView();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("issues, resets, and disables a student login from the admin panel", async () => {
    installAdminFetch();
    await renderNode(<AdminPage />);
    await settle(() => document.body.textContent.includes("教师与学生授权"));
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent.includes("教师与学生授权")).click();
    });
    await act(async () => document.querySelector('[data-people="accounts"]').click());
    await settle(() => document.querySelector('[data-account-manage="student-1"]'));
    await act(async () => document.querySelector('[data-account-manage="student-1"]').click());
    await settle(() => document.body.textContent.includes("未开通"));
    expect(document.body.textContent).toContain("初始密码不会印在纸卷上，请当面交付");
    await act(async () => {
      setValue(document.getElementById("admin-student-login-name"), "");
      setValue(document.getElementById("admin-student-initial-secret"), "Studypass01");
    });
    clickId("admin-student-issue");
    await settle(() => document.body.textContent.includes("已开通活跃"));
    expect(document.getElementById("admin-account-username").textContent).toContain("m07c-a");
    expect(document.body.textContent).not.toContain("Studypass01");
    await act(async () => {
      setValue(document.getElementById("admin-student-reset-secret"), "Studypass02");
    });
    clickId("admin-student-reset");
    await settle(() => document.body.textContent.includes("已撤销该生全部旧会话"));
    expect(document.body.textContent).not.toContain("Studypass02");
    clickId("admin-student-disable");
    await settle(() => document.getElementById("admin-account-status").textContent === "已停用");
    clickId("admin-student-enable");
    await settle(() => document.getElementById("admin-account-status").textContent === "已开通活跃");
  });

  it("saves portal switches and activates an approved standard card", async () => {
    installTeacherFetch();
    await renderAt("/students/stu-a");
    await settle(() => document.getElementById("portal-allow-mistake-answers"));
    expect(document.getElementById("portal-allow-mistake-answers").checked).toBe(false);
    expect(document.getElementById("portal-card").textContent).toContain(CARD_TITLE);
    expect(document.getElementById("portal-card").textContent).not.toContain("草稿卡不可选");
    expect(document.getElementById("portal-card").textContent).not.toContain("私有卡不可选");
    await act(async () => {
      document.getElementById("portal-allow-mistake-answers").click();
    });
    clickId("portal-save");
    await settle(() => document.body.textContent.includes("已保存学生端设置"));
    const saved = fetch.mock.calls.find((item) => String(item[0]).indexOf("/portal-grants") >= 0 && item[1] && item[1].method === "PUT");
    expect(JSON.parse(saved[1].body).allow_mistake_answers).toBe(true);
    await act(async () => {
      setValue(document.getElementById("portal-card"), "card-ok");
    });
    clickId("portal-activate");
    await settle(() => document.body.textContent.includes("已加到学生今天的任务"));
    const activated = fetch.mock.calls.find((item) => String(item[0]).indexOf("/review-cards") >= 0 && item[1] && item[1].method === "POST");
    expect(JSON.parse(activated[1].body).card_id).toBe("card-ok");
  });

  it("returns a signed-out student to login without flashing the previous card", async () => {
    installStudentFetch();
    window.localStorage.setItem("k12_remembered_username", STUDENT_NAME);
    await renderAt("/student");
    await settle(() => document.body.textContent.includes("先在心里想一遍"));
    expect(document.body.textContent).toContain(STUDENT_NAME);
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent === "退出登录").click();
    });
    await settle(() => document.querySelector("#login-username"));
    expect(document.body.textContent).not.toContain("先在心里想一遍");
    expect(document.body.textContent).not.toContain(STUDENT_NAME);
    expect(window.localStorage.getItem("k12_remembered_username")).toBeNull();
    expect(document.querySelector("#login-username").value).toBe("");
    cleanup();
    sessionMode = "none";
    window.sessionStorage.setItem("k12_student_signed_out", "1");
    const seen = [];
    const observer = new MutationObserver(() => {
      seen.push(document.body.textContent);
    });
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
    await renderAt("/student");
    observer.disconnect();
    await settle(() => document.querySelector("#login-username"));
    expect(document.body.textContent).not.toContain("先在心里想一遍");
    expect(document.body.textContent).not.toContain(STUDENT_NAME);
    expect(seen.some((text) => text.includes("先在心里想一遍") || text.includes(STUDENT_NAME))).toBe(false);
  });
});
