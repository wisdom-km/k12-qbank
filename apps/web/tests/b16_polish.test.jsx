import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AdminPage } from "../src/admin_page.jsx";
import { invalidateAcademicCache } from "../src/academic_subjects.js";
import { dropSession } from "../src/auth.js";
import { applyBranding, DEFAULT_BRAND } from "../src/branding.js";
import { GradePage } from "../src/grade_page.jsx";
import { GradePhotos } from "../src/grade_photos.jsx";
import { resetAdminView } from "../src/nav_state.js";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-b16" : null) },
    text: async () => JSON.stringify(body),
  };
}

const brand = { org_name: "番茄教育", org_slogan: "合成标语", has_logo: false, logo_url: null, updated_at: "2026-12-06T00:00:00Z" };
const teacher = { role: "teacher", display_name: "teacher-b16", csrf_token: "csrf-b16", user_id: "teacher-b16" };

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
  return host;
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

function setValue(node, value) {
  const proto = node.tagName === "SELECT" ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
  setter.call(node, value);
  node.dispatchEvent(new Event(node.tagName === "SELECT" ? "change" : "input", { bubbles: true }));
}

describe("b16 polish", () => {
  beforeEach(() => {
    dropSession();
    resetAdminView();
    invalidateAcademicCache();
    applyBranding(DEFAULT_BRAND);
    window.localStorage.clear();
    window.sessionStorage.clear();
    cleanup = () => {};
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    resetAdminView();
    invalidateAcademicCache();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("keeps the login title, remembered username, and copyright", async () => {
    installFetch((path, options) => {
      if (path === "/api/branding") return jsonResponse(200, brand);
      if (path === "/api/login") {
        const body = JSON.parse(options.body);
        expect(body).toEqual({ username: "teacher-b16", secret: "b16-pass1" });
        return jsonResponse(401, { code: "invalid_credentials", message: "invalid_credentials" });
      }
      if (path === "/api/session") return jsonResponse(200, teacher);
      return jsonResponse(200, {});
    });
    await renderAt("/login");
    await settle(() => document.querySelector("h1") && document.querySelector("h1").textContent === "番茄教育");
    expect(document.querySelector('input[name="org-name"]')).toBeNull();
    expect(document.body.textContent).not.toContain("软件出品公司");
    expect(document.body.textContent).toContain("机构账号登录 · 请输入机构分配的账号与密码");
    expect(document.body.textContent).toContain("Copyright © 2025-2026 Harbin Guangshu Technology Development Co., Ltd. All rights reserved.");
    const form = document.querySelector("form");
    expect(form.getAttribute("autocomplete")).toBe("on");
    expect(form.getAttribute("method")).toBe("post");
    const username = document.querySelector('input[name="username"]');
    const password = document.querySelector('input[name="password"]');
    expect(username.getAttribute("autocomplete")).toBe("username");
    expect(password.getAttribute("autocomplete")).toBe("current-password");
    await act(async () => {
      setValue(username, "teacher-b16");
      setValue(password, "b16-pass1");
      document.querySelector("#remember-account").click();
    });
    await act(async () => {
      form.requestSubmit();
    });
    await settle(() => window.localStorage.getItem("k12_remembered_username") === "teacher-b16");
    const stored = JSON.stringify(window.localStorage) + JSON.stringify(window.sessionStorage) + document.cookie;
    expect(stored).not.toContain("b16-pass1");
    expect(window.localStorage.getItem("k12_remembered_username")).toBe("teacher-b16");
  });

  it("uses one zoom glyph and a flex frame", async () => {
    URL.createObjectURL = vi.fn(() => "blob:photo-b16");
    URL.revokeObjectURL = vi.fn();
    installFetch(async () => ({
      ok: true,
      status: 200,
      blob: async () => new Blob([Uint8Array.from([1, 2, 3])], { type: "image/jpeg" }),
      headers: { get: () => null },
      text: async () => "",
    }));
    const host = await renderNode(
      <MemoryRouter>
        <GradePage paperId="paper-b16" call={async (path) => (String(path).includes("/intake") ? { pages: [{ page_no: 1, received: true, intake_id: "in-1" }] } : { items: [], confirmed: 0, total: 0, done: false })} />
      </MemoryRouter>,
    );
    await settle(() => host.querySelector("[data-photo-frame]"));
    const main = host.querySelector("main");
    expect(main.className).toContain("lg:grid-cols-[minmax(0,1fr)_minmax(340px,420px)]");
    expect(main.className).toContain("min-w-0");
    expect(host.querySelector("aside").className).toContain("break-words");
    const frame = host.querySelector("[data-photo-frame]");
    expect(frame.className).toContain("flex-1");
    expect(frame.className).toContain("min-h-0");
    expect(frame.className).not.toContain("75vh");
    expect(frame.parentElement.className).toContain("flex-1");
    const bar = host.querySelector('[aria-label="缩放"]');
    const minus = bar.querySelector('[aria-label="缩小"]');
    const plus = bar.querySelector('[aria-label="放大"]');
    expect(minus.textContent.trim()).toBe("");
    expect(plus.textContent.trim()).toBe("");
    expect(minus.textContent).not.toContain("-");
    expect(plus.textContent).not.toContain("+");
    expect(bar.querySelector("div").textContent.trim()).toBe("100%");
    expect(bar.textContent).toContain("适应页面");
    expect(bar.textContent).toContain("还原");
    expect(bar.textContent).toContain("全屏");
    expect(bar.textContent).toContain("框选开关");
  });

  it("toggles archived students from the list title and leaves no slot", async () => {
    const rows = [
      { student_id: "stu-live", external_id: "202601", name: "在读甲", grade: "七年级", subject_id: "math", status: "active", confirmed_items: 1, wrong_items: 0, error_rate: 0, paper_count: 1 },
      { student_id: "stu-gone", external_id: "202602", name: "归档乙", grade: "七年级", subject_id: "math", status: "archived", confirmed_items: 0, wrong_items: 0, error_rate: null, paper_count: 0 },
    ];
    installFetch((path) => {
      if (path === "/api/session") return jsonResponse(200, teacher);
      if (path === "/api/branding") return jsonResponse(200, brand);
      if (path === "/api/practice/students/summary") return jsonResponse(200, { students: rows });
      if (path.includes("/history")) {
        return jsonResponse(200, {
          student: rows[0],
          summary: { confirmed_items: 1, correct_items: 1, wrong_items: 0, error_rate: 0, confirmed_papers: 1, total_papers: 1, top_weak_lesson: null },
          weak_groups: [],
          wrong_questions: [],
          papers: [],
        });
      }
      if (path.startsWith("/api/students")) return jsonResponse(200, { students: [] });
      if (path === "/api/institution/academic") return jsonResponse(200, { enabled_subjects: [{ id: "math", label: "数学" }], max_grade_code: 12, role: "teacher" });
      return jsonResponse(200, {});
    });
    await renderAt("/students");
    await settle(() => document.body.textContent.includes("在读甲"));
    const list = document.querySelector('[aria-label="授权学生列表"]');
    expect(list.textContent).toContain("含已归档");
    expect(list.textContent).toContain("在读甲");
    expect(list.textContent).not.toContain("归档乙");
    expect(document.getElementById("roster-tools-slot")).toBeNull();
    expect(document.body.textContent).not.toContain("查看已休学");
    const toggle = list.querySelector("button");
    expect(toggle.getAttribute("aria-pressed")).toBe("false");
    await act(async () => {
      toggle.click();
    });
    expect(list.textContent).toContain("归档乙");
    expect(list.querySelector("button").getAttribute("aria-pressed")).toBe("true");
    expect(document.getElementById("roster-tools-slot")).toBeNull();
  });

  it("opens nine admin workflows and grants several subjects", async () => {
    const teachers = [{ user_id: "teacher-1", username: "teacher-one", status: "active" }];
    const students = [{ student_id: "student-1", external_id: "S001", name: "合成生", grade: "初一", class_name: "1班", subject_id: "math", status: "active" }];
    installFetch((path, options) => {
      const method = String((options && options.method) || "GET").toUpperCase();
      if (path === "/api/admin/teachers") return jsonResponse(200, { teachers });
      if (path === "/api/admin/students") return jsonResponse(200, { students });
      if (path === "/api/admin/grants" && method === "POST") {
        return jsonResponse(200, {
          granted: [
            { grant_id: "g-math", teacher_id: "teacher-1", student_id: "student-1", subject_id: "math", revoked: false },
            { grant_id: "g-chinese", teacher_id: "teacher-1", student_id: "student-1", subject_id: "chinese", revoked: false },
          ],
          skipped: [],
        });
      }
      if (path === "/api/admin/grants") return jsonResponse(200, { grants: [] });
      if (path === "/api/admin/audit") return jsonResponse(200, { events: [] });
      if (path === "/api/admin/errors") return jsonResponse(200, { errors: [] });
      if (path === "/api/session") return jsonResponse(200, { role: "admin", user_id: "admin-b16", display_name: "admin-b16", csrf_token: "csrf-b16" });
      if (path === "/api/account/sessions") return jsonResponse(200, { sessions: [] });
      if (path === "/api/branding") return jsonResponse(200, brand);
      if (path === "/api/ai/status") return jsonResponse(200, { configured: false, provider: "mock", model: "", daily_limit: 1, used_today: 0, confidence_threshold: 0.6, key_managed_by: "unconfigured" });
      if (path === "/api/admin/ai/slots") return jsonResponse(200, slotsDoc());
      if (path === "/api/institution/academic") return jsonResponse(200, { enabled_subjects: [{ id: "math", label: "数学" }, { id: "chinese", label: "语文" }], max_grade_code: 12 });
      if (path.startsWith("/api/students")) return jsonResponse(200, { students });
      return jsonResponse(200, {});
    });
    const host = await renderNode(<AdminPage />);
    await settle(() => host.querySelector('[aria-label="管理工作流"]'));
    const nav = host.querySelector('[aria-label="管理工作流"]');
    const labels = ["机构品牌与校历", "教师与学生授权", "共享 AI 接口", "整书导入", "卷面模板画布", "逐题排版复核", "AI 识别率对账", "会话与审计", "常规与外观"];
    expect([...nav.querySelectorAll("button")].map((item) => item.textContent.trim())).toEqual(labels);
    expect(host.textContent).not.toContain("全部模块");
    expect(host.querySelector('[aria-label="设置二级菜单"]')).toBeNull();
    expect(host.querySelector("h1").textContent).toBe("机构品牌与校历");
    await act(async () => {
      [...nav.querySelectorAll("button")].find((item) => item.textContent.trim() === "共享 AI 接口").click();
    });
    await settle(() => host.querySelector("[data-ai-slots]"));
    const slots = host.querySelector("[data-ai-slots]");
    expect(slots.className).toContain("md:grid-cols-2");
    expect(slots.className).toContain("xl:grid-cols-2");
    expect(slots.children).toHaveLength(4);
    expect(slots.children[0].getAttribute("data-slot")).toBe("vision_grading");
    expect(slots.textContent).not.toContain("加密密钥");
    const status = host.querySelector("[data-key-status]");
    expect(slots.contains(status)).toBe(false);
    expect(status.textContent).toContain("加密密钥");
    expect(status.textContent).toContain("已就绪");
    await act(async () => {
      [...nav.querySelectorAll("button")].find((item) => item.textContent.trim() === "教师与学生授权").click();
    });
    await settle(() => host.querySelector('[aria-label="授权学科 数学"]'));
    const grantShell = host.querySelector('[role="group"][aria-label="授权学科"]');
    const createShell = host.querySelector('[role="group"][aria-label="入学学科"]');
    expect(grantShell.className).toContain("bg-light-surface-container-low");
    expect(grantShell.className).toContain("border-light-outline-variant");
    expect(createShell.className).toBe(grantShell.className);
    await act(async () => {
      setValue(host.querySelector("[name=grant-teacher]"), "teacher-1");
      setValue(host.querySelector("[name=grant-student]"), "student-1");
      host.querySelector('[aria-label="授权学科 数学"]').click();
    });
    await act(async () => {
      host.querySelector('[aria-label="授权学科 语文"]').click();
    });
    expect(host.textContent).toContain("已选 2 科");
    await act(async () => {
      [...host.querySelectorAll("button")].find((item) => item.textContent.trim() === "授权").click();
    });
    await settle(() => host.textContent.includes("已授权 2 科"));
    const posted = fetch.mock.calls.find((item) => item[0] === "/api/admin/grants" && item[1] && String(item[1].method).toUpperCase() === "POST");
    expect(JSON.parse(posted[1].body)).toEqual({
      teacher_id: "teacher-1",
      student_id: "student-1",
      subject_id: "math",
      subject_ids: ["math", "chinese"],
    });
  });
});

function slotsDoc() {
  const names = [
    ["vision_grading", "多模态识别与批改", "independent"],
    ["text_analysis", "学情分析与报告文本", "inherit_primary"],
    ["question_import", "整书与题目结构化入库", "inherit_primary"],
    ["tutor_chat", "错题讲解与助教对话", "inherit_primary"],
  ];
  return {
    key_encryption_ready: true,
    key_encryption_mode: "configured",
    key_encryption_message: "密钥已配置",
    slots: names.map(([slot_key, title, key_mode]) => ({
      slot_key,
      title,
      enabled: false,
      provider: "openai_compatible",
      base_url: "",
      model_name: "",
      key_mode,
      key_mode_locked: slot_key === "vision_grading",
      api_key_hint: "",
      has_key: false,
      timeout_sec: 30,
      confidence_threshold: null,
      source: "unset",
      ready: false,
      updated_by: "",
      updated_at: "2026-12-06T00:00:00Z",
    })),
  };
}
