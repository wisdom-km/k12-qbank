import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AdminPage } from "../src/admin_page.jsx";
import { dropSession } from "../src/auth.js";
import { applyBranding, DEFAULT_BRAND } from "../src/branding.js";
import { GradePhotos } from "../src/grade_photos.jsx";
import { resetAdminView } from "../src/nav_state.js";
import { AppRoutes } from "../src/routes.jsx";
import { formatBeijingTime, formatBytes } from "../src/time_format.js";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-b12" : null) },
    text: async () => JSON.stringify(body),
  };
}

const session = { role: "teacher", display_name: "teacher-b12", csrf_token: "csrf-b12", user_id: "teacher-b12", student_ids: [] };
const brand = { org_name: "合成机构", org_slogan: "合成标语", has_logo: false, logo_url: null, updated_at: "2026-12-06T00:00:00Z" };

let cleanup = () => {};

function installFetch(handler) {
  vi.stubGlobal("fetch", vi.fn(async (path) => handler(String(path))));
}

async function renderAt(path, state) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  const entry = state ? { pathname: path, state } : path;
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={[entry]}>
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

describe("b12 polish", () => {
  beforeEach(() => {
    dropSession();
    resetAdminView();
    applyBranding(DEFAULT_BRAND);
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

  it("formats timestamps in Beijing and sizes in bytes", () => {
    expect(formatBeijingTime("2026-12-06T00:00:00Z")).toBe("2026-12-06 08:00:00");
    expect(formatBeijingTime("2026-12-06")).toBe("2026-12-06");
    expect(formatBytes(1024)).toBe("1 KB");
    expect(formatBytes(Math.round(1.38 * 1024 * 1024))).toBe("1.38 MB");
  });

  it("shows the expired hint only after a real session loss", async () => {
    installFetch((path) => {
      if (path === "/api/branding") return jsonResponse(200, brand);
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });
    await renderAt("/login");
    await settle(() => document.body.textContent.includes("机构账号登录"));
    expect(document.body.textContent).not.toContain("当前登录已过期或已退出，请重新登录");
    cleanup();
    await renderAt("/login", { expired: true });
    await settle(() => document.body.textContent.includes("当前登录已过期或已退出，请重新登录"));
  });

  it("asks for a login without claiming it expired when nobody was signed in", async () => {
    installFetch((path) => {
      if (path === "/api/branding") return jsonResponse(200, brand);
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });
    await renderAt("/login", { expired: false, from: "/mistakes", user: "" });
    await settle(() => document.body.textContent.includes("请先登录，登录后会打开您要去的页面"));
    expect(document.body.textContent).not.toContain("当前登录已过期或已退出");
  });

  it("keeps one session fetch when the shared shell changes page", async () => {
    installFetch((path) => {
      if (path === "/api/session") return jsonResponse(200, session);
      if (path === "/api/branding") return jsonResponse(200, brand);
      if (path === "/api/ai/status") return jsonResponse(200, { configured: false });
      if (path === "/api/catalog") return jsonResponse(200, { items: [] });
      if (path === "/api/institution/academic") return jsonResponse(200, { year: 2026, term: { term_label: "秋季" }, enabled_subjects: ["math"], max_grade_code: 12 });
      return jsonResponse(200, {});
    });
    await renderAt("/");
    await settle(() => document.querySelector('[data-account-menu] a[href="/settings"]'));
    const before = fetch.mock.calls.filter((call) => String(call[0]) === "/api/session").length;
    expect(before).toBeGreaterThan(0);
    await act(async () => {
      document.querySelector('[data-account-menu] a[href="/settings"]').click();
    });
    await settle(() => document.body.textContent.includes("通道状态"));
    const after = fetch.mock.calls.filter((call) => String(call[0]) === "/api/session").length;
    expect(after).toBe(before);
    expect(document.body.textContent).not.toContain("机构账号登录");
    const kpi = [...document.querySelectorAll("span")].find((node) => node.textContent === "通道状态").closest(".grid");
    expect(kpi.className).toContain("xl:grid-cols-4");
    expect(kpi.className).toContain("sm:grid-cols-2");
    expect(kpi.className).not.toContain("sm:grid-cols-3");
  });

  it("lays AI slots in two columns for an admin", async () => {
    installFetch((path) => {
      if (path === "/api/session") return jsonResponse(200, { role: "admin", display_name: "admin-b12", csrf_token: "csrf-admin", user_id: "admin-b12" });
      if (path === "/api/branding") return jsonResponse(200, brand);
      if (path === "/api/ai/status") return jsonResponse(200, { configured: false, used_today: 0, daily_limit: 100 });
      if (path === "/api/admin/ai/slots") {
        return jsonResponse(200, {
          key_encryption_mode: "dev_ephemeral",
          slots: [{ slot_key: "vision_grading", title: "批改", enabled: false, provider: "openai_compatible", model_name: "mock", timeout_sec: 30 }],
        });
      }
      if (path === "/api/institution/academic") return jsonResponse(200, { year: 2026, term: { term_label: "秋季" }, enabled_subjects: ["math"], max_grade_code: 12 });
      return jsonResponse(200, {});
    });
    await renderAt("/admin");
    await settle(() => document.querySelector('[aria-label="学段与校历设置"]'));
    expect(document.querySelector('[aria-label="学段与校历设置"]').className).toContain("bg-light-surface-container-lowest");
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent.includes("共享 AI 接口")).click();
    });
    await settle(() => document.querySelector("[data-ai-slots]"));
    const slots = document.querySelector("[data-ai-slots]");
    expect(slots.className).toContain("xl:grid-cols-2");
    expect(slots.className).toContain("md:grid-cols-2");
    expect(slots.textContent).not.toContain("加密密钥");
    expect(document.body.textContent).toContain("加密密钥");
  });

  it("zooms from fit to 150 percent and keeps both scrollbars", async () => {
    URL.createObjectURL = vi.fn(() => "blob:photo-b12");
    URL.revokeObjectURL = vi.fn();
    installFetch(async () => ({
      ok: true,
      status: 200,
      blob: async () => new Blob([Uint8Array.from([1, 2, 3])], { type: "image/jpeg" }),
    }));
    const host = await renderNode(
      <GradePhotos paperId="paper-b12" call={async () => ({ pages: [{ page_no: 1, received: true, intake_id: "in-1" }] })} />,
    );
    await settle(() => host.querySelector("img"));
    expect(host.querySelector('[aria-label="缩放"]').textContent).toContain("适应页面");
    expect(host.querySelector('[aria-label="缩放"]').textContent).toContain("100%");
    expect(host.querySelector('[aria-label="缩小"]').textContent.trim()).toBe("");
    expect(host.querySelector('[aria-label="放大"]').textContent.trim()).toBe("");
    await act(async () => {
      host.querySelector('[aria-label="放大"]').click();
    });
    const frame = host.querySelector("[data-photo-frame]");
    expect(host.textContent).toContain("150%");
    expect(frame.className).toContain("overflow-x-scroll");
    expect(frame.className).toContain("overflow-y-scroll");
    expect(frame.className).toContain("cursor-grab");
    expect(frame.querySelector("div").style.width).toBe("150%");
    expect(frame.querySelector("div").style.minHeight).toContain("64px");
    await act(async () => {
      frame.querySelector("img").click();
    });
    expect(host.textContent).toContain("150%");
    await act(async () => {
      [...host.querySelectorAll("button")].find((item) => item.textContent.includes("还原")).click();
    });
    expect(host.textContent).toContain("100%");
    expect(host.querySelector("[data-photo-frame]").className).toContain("overflow-x-scroll");
    await act(async () => {
      [...host.querySelectorAll("button")].find((item) => item.textContent.includes("适应页面")).click();
    });
    expect(host.querySelector("[data-photo-frame]").className).toContain("overflow-hidden");
  });

  it("shows one status button and hides the teacher uuid", async () => {
    const activeId = "11111111-1111-1111-1111-111111111111";
    const disabledId = "22222222-2222-2222-2222-222222222222";
    installFetch((path) => {
      if (path === "/api/session") return jsonResponse(200, { role: "admin", user_id: "admin-b12", display_name: "admin-b12", csrf_token: "csrf-admin" });
      if (path === "/api/admin/teachers") {
        return jsonResponse(200, {
          teachers: [
            { user_id: activeId, username: "teacher-one", status: "active", student_roster_scope: "own" },
            { user_id: disabledId, username: "teacher-two", status: "disabled", student_roster_scope: "none" },
          ],
        });
      }
      if (path === "/api/admin/students") return jsonResponse(200, { students: [] });
      if (path === "/api/admin/grants") return jsonResponse(200, { grants: [] });
      if (path === "/api/admin/audit") return jsonResponse(200, { events: [] });
      if (path === "/api/admin/errors") return jsonResponse(200, { errors: [] });
      if (path === "/api/account/sessions") return jsonResponse(200, { sessions: [] });
      if (path === "/api/branding") return jsonResponse(200, brand);
      return jsonResponse(200, {});
    });
    await renderNode(<AdminPage />);
    await settle(() => document.body.textContent.includes("教师与学生授权"));
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent.includes("教师与学生授权")).click();
    });
    await settle(() => document.body.textContent.includes("teacher-one"));
    const active = [...document.querySelectorAll("li")].find((item) => item.textContent.includes("teacher-one"));
    const disabled = [...document.querySelectorAll("li")].find((item) => item.textContent.includes("teacher-two"));
    expect(active.textContent).not.toContain(activeId);
    expect(active.getAttribute("title") || active.querySelector("[title]").getAttribute("title")).toBe(activeId);
    const activeLabels = [...active.querySelectorAll("button")].map((item) => item.textContent.trim());
    const disabledLabels = [...disabled.querySelectorAll("button")].map((item) => item.textContent.trim());
    expect(activeLabels).toContain("停用");
    expect(activeLabels).not.toContain("启用");
    expect(disabledLabels).toContain("启用");
    expect(disabledLabels).not.toContain("停用");
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent.includes("会话与审计")).click();
    });
    await settle(() => document.body.textContent.includes("导出排查日志 (.log)"));
    expect(document.body.textContent).toContain("导出排查日志 (.log)");
    expect(document.body.textContent).toContain("导出 JSONL");
    expect(document.body.textContent).toContain("导出 CSV");
    expect(document.body.textContent).toContain("时间（北京时间 UTC+8）");
  });
});
