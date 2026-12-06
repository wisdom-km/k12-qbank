import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AdminPage } from "../src/admin_page.jsx";
import { dropSession } from "../src/auth.js";
import { resetAdminView } from "../src/nav_state.js";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-admin" : null) },
    text: async () => JSON.stringify(body),
  };
}

const teachers = [{ user_id: "teacher-1", username: "teacher-one", status: "active" }];
const students = [{
  student_id: "student-1",
  external_id: "S001",
  name: "合成生",
  grade: "初一",
  class_name: "1班",
  subject_id: "math",
  status: "active",
}];

let cleanup = () => {};

function installFetch() {
  vi.stubGlobal("fetch", vi.fn((path) => {
    const url = String(path);
    if (url === "/api/admin/teachers") return Promise.resolve(jsonResponse(200, { teachers }));
    if (url === "/api/admin/students") return Promise.resolve(jsonResponse(200, { students }));
    if (url === "/api/admin/grants") {
      return Promise.resolve(jsonResponse(200, {
        grants: [{ grant_id: "g-1", teacher_id: "teacher-1", student_id: "student-1", subject_id: "math", revoked: false }],
      }));
    }
    if (url === "/api/admin/audit") {
      return Promise.resolve(jsonResponse(200, {
        events: [
          { request_id: "r-ok", action: "login", outcome: "ok", occurred_at: "t1" },
          { request_id: "r-err", action: "grant_teacher", outcome: "err", occurred_at: "t2" },
        ],
      }));
    }
    if (url === "/api/admin/errors") return Promise.resolve(jsonResponse(200, { errors: [] }));
    if (url === "/api/session") {
      return Promise.resolve(jsonResponse(200, { role: "admin", user_id: "admin-set", display_name: "admin-set", csrf_token: "csrf-admin" }));
    }
    if (url === "/api/account/sessions") return Promise.resolve(jsonResponse(200, { sessions: [] }));
    if (url === "/api/branding") return Promise.resolve(jsonResponse(200, { org_name: "合成机构", org_slogan: "", has_logo: false, logo_url: null }));
    return Promise.resolve(jsonResponse(200, {}));
  }));
}

async function renderAdmin() {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(<AdminPage />);
  });
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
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

async function clickText(text) {
  await act(async () => {
    [...document.querySelectorAll("button")].find((item) => item.textContent.includes(text)).click();
  });
}

function setValue(node, value) {
  const proto = node.tagName === "SELECT" ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
  setter.call(node, value);
  node.dispatchEvent(new Event(node.tagName === "SELECT" ? "change" : "input", { bubbles: true }));
}

describe("admin people", () => {
  beforeEach(() => {
    dropSession();
    resetAdminView();
    cleanup = () => {};
    installFetch();
    vi.stubGlobal("confirm", vi.fn(() => true));
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    resetAdminView();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("uses readable grant menus and inline student and teacher actions", async () => {
    await renderAdmin();
    await settle(() => document.body.textContent.includes("教师与学生授权"));
    await clickText("教师与学生授权");
    await settle(() => document.body.textContent.includes("teacher-one"));
    const teacher = document.querySelector("[name=grant-teacher]");
    const student = document.querySelector("[name=grant-student]");
    const subject = document.querySelector('[aria-label="授权学科 数学"]');
    expect(teacher.tagName).toBe("SELECT");
    expect(teacher.textContent).toContain("teacher-one");
    expect(student.textContent).toContain("S001 · 合成生 · 初一/1班");
    expect(subject.textContent).toBe("数学");
    expect(subject.getAttribute("aria-pressed")).toBe("false");
    expect(document.body.textContent).toContain("有效");
    await act(async () => {
      setValue(teacher, "teacher-1");
      setValue(student, "student-1");
      subject.click();
    });
    await clickText("编辑");
    const name = document.querySelector('[aria-label="编辑姓名 student-1"]');
    await act(async () => {
      setValue(name, "改名");
    });
    await clickText("保存学生");
    const saved = fetch.mock.calls.find((item) => item[0] === "/api/admin/students/student-1");
    expect(saved[1].method).toBe("PUT");
    expect(JSON.parse(saved[1].body).name).toBe("改名");
    await clickText("重置密码");
    const secret = document.querySelector('[aria-label="重置密码 teacher-one"]');
    await act(async () => {
      setValue(secret, "password12");
    });
    await clickText("确认保存");
    const reset = fetch.mock.calls.find((item) => item[0] === "/api/admin/teachers/teacher-1/password");
    expect(JSON.parse(reset[1].body).secret).toBe("password12");
    await clickText("强制下线");
    expect(window.confirm).toHaveBeenCalled();
    expect(fetch.mock.calls.some((item) => item[0] === "/api/admin/users/teacher-1/sessions/revoke")).toBe(true);
    expect(document.querySelector("[name=teacher-id]")).toBeNull();
  });

  it("shows a Chinese audit label and filters failures", async () => {
    await renderAdmin();
    await settle(() => document.body.textContent.includes("会话与审计"));
    await clickText("会话与审计");
    await settle(() => document.body.textContent.includes("grant_teacher"));
    expect(document.body.textContent).toContain("登录");
    expect(document.body.textContent).toContain("login");
    expect(document.body.textContent).toContain("授权老师");
    await clickText("失败");
    expect(document.body.textContent).not.toContain("登录");
    expect(document.body.textContent).toContain("授权老师");
    expect(document.body.textContent).toContain("grant_teacher");
  });
});
