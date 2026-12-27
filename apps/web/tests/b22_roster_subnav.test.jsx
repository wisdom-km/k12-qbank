import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { invalidateAcademicCache } from "../src/academic_subjects.js";
import { dropSession } from "../src/auth.js";
import { applyBranding, DEFAULT_BRAND } from "../src/branding.js";
import { AdminRoster } from "../src/admin_roster.jsx";
import { StudentCreateForm } from "../src/student_create_form.jsx";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: () => null },
    text: async () => JSON.stringify(body),
    blob: async () => new Blob(),
  };
}

const brand = { org_name: "番茄教育", org_slogan: "合成标语", has_logo: false, logo_url: null, updated_at: "2026-12-07T00:00:00Z" };
const live = { student_id: "s-live", external_id: "A001", name: "在读甲", class_name: "1班", grade_label: "七年级", status: "active", subject_ids: ["math"] };

let cleanup = () => {};
let activeRows = [live];

function sessionOf(scope, role) {
  return {
    role,
    display_name: "teacher-b22",
    csrf_token: "csrf-b22",
    user_id: "teacher-b22",
    student_roster_scope: scope,
  };
}

function installFetch(scope, role) {
  activeRows = [live];
  const session = sessionOf(scope, role);
  vi.stubGlobal("fetch", vi.fn((path, options) => {
    const url = String(path);
    const method = String((options && options.method) || "GET").toUpperCase();
    if (url === "/api/session") return Promise.resolve(jsonResponse(200, session));
    if (url === "/api/branding") return Promise.resolve(jsonResponse(200, brand));
    if (url === "/api/institution/academic") {
      return Promise.resolve(jsonResponse(200, {
        role,
        student_roster_scope: scope,
        max_grade_code: 9,
        enabled_subjects: ["math"],
      }));
    }
    if (url.split("?")[0] === "/api/practice/papers") return Promise.resolve(jsonResponse(200, { count: 0, papers: [] }));
    if (url === "/api/students?status=active") return Promise.resolve(jsonResponse(200, { students: activeRows }));
    if (url === "/api/students?status=archived") return Promise.resolve(jsonResponse(200, { students: [] }));
    if (url === "/api/students" && method === "POST") {
      const body = JSON.parse(options.body);
      activeRows = activeRows.concat([{
        student_id: "s-new",
        external_id: body.external_id || "AUTO-1",
        name: body.name || "未命名",
        class_name: body.class_name || "",
        grade_label: "七年级",
        status: "active",
        subject_ids: body.subject_ids || [],
      }]);
      return Promise.resolve(jsonResponse(200, { student_id: "s-new" }));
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

async function settle(ready) {
  for (let i = 0; i < 40; i += 1) {
    if (ready()) return;
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  throw new Error(document.body.textContent);
}

function viewTab(text) {
  const list = document.querySelector('[role="tablist"][aria-label="学生名册视图"]');
  return [...list.querySelectorAll('[role="tab"]')].find((item) => item.textContent.trim() === text);
}

function tabNames() {
  const list = document.querySelector('[role="tablist"][aria-label="学生名册视图"]');
  return [...list.querySelectorAll('[role="tab"]')].map((item) => item.textContent.trim());
}

function setValue(input, value) {
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
  setter.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
}

function statusTabCount(text) {
  return [...document.querySelectorAll('[role="tab"]')].filter((item) => item.textContent.includes(text)).length;
}

describe("batch b22 roster subnav and create form", () => {
  beforeEach(() => {
    dropSession();
    applyBranding(DEFAULT_BRAND);
    invalidateAcademicCache();
    window.localStorage.clear();
    cleanup = () => {};
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    dropSession();
    invalidateAcademicCache();
  });

  it("defaults to the list and keeps create and import as exclusive views", async () => {
    installFetch("school", "teacher");
    await renderAt("/roster");
    await settle(() => document.body.textContent.includes("在读甲"));
    const tabs = document.querySelector('[role="tablist"][aria-label="学生名册视图"]');
    expect(tabs).toBeTruthy();
    expect(viewTab("名册列表").getAttribute("aria-selected")).toBe("true");
    expect(document.querySelector('[aria-label="学生姓名"]')).toBeNull();
    expect(document.body.textContent).not.toContain("批量导入名册（Excel / CSV）");
    expect(document.querySelector('[aria-label="在读学生"]')).toBeTruthy();

    await act(async () => {
      viewTab("新增学生").click();
    });
    expect(document.querySelector('[aria-label="学生姓名"]')).toBeTruthy();
    expect(statusTabCount("在读学生")).toBe(0);
    expect(statusTabCount("已休学归档")).toBe(0);
    expect(document.querySelector('[aria-label="搜学号、姓名或班级"]')).toBeNull();
    expect(document.querySelector('ul[aria-label="在读学生"]')).toBeNull();
    expect(document.querySelector('ul[aria-label="已休学学生"]')).toBeNull();
    expect(document.body.textContent).not.toContain("批量导入名册（Excel / CSV）");

    await act(async () => {
      viewTab("名册列表").click();
    });
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === "+ 新增学生").click();
    });
    expect(viewTab("新增学生").getAttribute("aria-selected")).toBe("true");
    expect(document.querySelector('ul[aria-label="在读学生"]')).toBeNull();

    await act(async () => {
      viewTab("批量导入 (Excel / CSV)").click();
    });
    expect(document.body.textContent).toContain("批量导入名册（Excel / CSV）");
    expect(document.querySelector('[aria-label="学生姓名"]')).toBeNull();
    expect(document.querySelector('[aria-label="在读学生"]')).toBeNull();
    expect(statusTabCount("在读学生")).toBe(0);
  });

  it("returns to the list after a student is created", async () => {
    installFetch("school", "teacher");
    await renderAt("/roster");
    await settle(() => document.body.textContent.includes("在读甲"));
    await act(async () => {
      viewTab("新增学生").click();
    });
    await settle(() => document.querySelector('[aria-label="学生姓名"]'));
    await act(async () => {
      setValue(document.querySelector('[aria-label="学生姓名"]'), "新同学");
    });
    const panel = document.querySelector('[aria-label="新增学生"]');
    await act(async () => {
      [...panel.querySelectorAll("button")].find((item) => item.textContent.trim() === "新增学生").click();
    });
    await settle(() => document.body.textContent.includes("学生已新增") && document.body.textContent.includes("新同学"));
    expect(viewTab("名册列表").getAttribute("aria-selected")).toBe("true");
    expect(document.querySelector('[aria-label="在读学生"]').textContent).toContain("新同学");
    expect(document.querySelector('[aria-label="学生姓名"]')).toBeNull();
  });

  it("shows only the tabs each roster scope can use", async () => {
    installFetch("none", "teacher");
    await renderAt("/roster");
    await settle(() => document.querySelector("h1") && document.querySelector("h1").textContent.includes("学生名册"));
    await settle(() => document.body.textContent.includes("没有管理名册的权限"));
    expect(document.querySelector('[role="tablist"]')).toBeNull();
    expect([...document.querySelectorAll("button")].some((item) => item.textContent.trim() === "+ 新增学生")).toBe(false);
    cleanup();
    dropSession();
    invalidateAcademicCache();

    installFetch("own", "teacher");
    await renderAt("/roster");
    await settle(() => tabNames().includes("新增学生"));
    expect(tabNames()).toEqual(["名册列表", "新增学生"]);
    expect(tabNames()).not.toContain("批量导入 (Excel / CSV)");
    cleanup();
    dropSession();
    invalidateAcademicCache();

    installFetch("school", "teacher");
    await renderAt("/roster");
    await settle(() => tabNames().length === 3);
    expect(tabNames()).toEqual(["名册列表", "新增学生", "批量导入 (Excel / CSV)"]);
    cleanup();
    dropSession();
    invalidateAcademicCache();

    installFetch("none", "admin");
    await renderAt("/roster");
    await settle(() => tabNames().length === 3);
    expect(tabNames()).toEqual(["名册列表", "新增学生", "批量导入 (Excel / CSV)"]);
  });

  it("lays the create form out in two columns, three columns, and a full-width subject row", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(jsonResponse(404, { code: "not_found", message: "not_found" }))));
    await renderNode(<StudentCreateForm onCreate={async () => true} submitLabel="新增学生" />);
    await settle(() => document.querySelector('[role="group"][aria-label="入学学科"]'));
    const idInput = document.querySelector('[aria-label="学号"]');
    const idLabel = idInput.closest("label");
    expect(idLabel.parentElement.className).toContain("sm:grid-cols-2");
    expect(idLabel.lastElementChild).toBe(idInput);
    expect([...idLabel.children].some((node) => node.tagName === "SPAN" && node.className.includes("block"))).toBe(false);
    const grade = document.querySelector('[aria-label="入学年级"]');
    expect(grade.closest("label").parentElement.className).toContain("sm:grid-cols-3");
    expect(grade.className).toContain("h-11");
    expect(document.querySelector('[aria-label="班级"]').className).toContain("h-11");
    expect(document.querySelector('[aria-label="入学日期"]').className).toContain("h-11");
    const group = document.querySelector('[role="group"][aria-label="入学学科"]');
    expect(group.className).toContain("w-full");
    expect(group.parentElement.className).toContain("w-full");
    expect(group.parentElement.parentElement.className).toContain("w-full");
    expect(group.querySelectorAll("button")).toHaveLength(7);
    expect([...document.querySelectorAll("button")].some((item) => item.textContent.trim() === "返回名册列表")).toBe(false);
    cleanup();

    await renderNode(<StudentCreateForm onCreate={async () => true} submitLabel="创建学生" onCancel={() => {}} />);
    await settle(() => [...document.querySelectorAll("button")].some((item) => item.textContent.trim() === "返回名册列表"));
    expect([...document.querySelectorAll("button")].some((item) => item.textContent.trim() === "创建学生")).toBe(true);
    cleanup();

    await renderNode(
      <AdminRoster activeRows={[]} archivedRows={[]} onCreate={async () => true} onArchive={() => {}} onSave={() => {}} onReactivate={() => {}} onEvents={() => {}} />,
    );
    await settle(() => [...document.querySelectorAll("button")].some((item) => item.textContent.trim() === "创建学生"));
    expect(document.querySelector('[aria-label="学号"]')).toBeTruthy();
    expect([...document.querySelectorAll("button")].some((item) => item.textContent.trim() === "返回名册列表")).toBe(false);
  });
});
