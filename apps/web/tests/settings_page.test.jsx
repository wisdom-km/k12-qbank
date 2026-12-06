import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { applyBranding, DEFAULT_BRAND } from "../src/branding.js";
import { resetAdminView } from "../src/nav_state.js";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-set" : null) },
    text: async () => JSON.stringify(body),
  };
}

const brand = {
  org_name: "合成机构",
  org_slogan: "合成标语",
  has_logo: false,
  logo_url: null,
  updated_at: "2026-12-05T00:00:00Z",
};

const ai = {
  configured: false,
  provider: "mock",
  model: "",
  daily_limit: 500,
  used_today: 0,
  confidence_threshold: 0.6,
  key_managed_by: "unconfigured",
};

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

describe("settings center", () => {
  beforeEach(() => {
    dropSession();
    resetAdminView();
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

  it("shows the account copy and a read-only brand for a teacher", async () => {
    installFetch((path) => {
      if (path === "/api/session") {
        return jsonResponse(200, { role: "teacher", display_name: "teacher-set", csrf_token: "csrf-set", user_id: "teacher-set" });
      }
      if (path === "/api/branding") return jsonResponse(200, brand);
      if (path === "/api/ai/status") return jsonResponse(200, ai);
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });
    await renderAt("/settings");
    await settle(() => document.body.textContent.includes("合成机构"));
    const panel = document.querySelector('[aria-label="系统设置"]');
    expect(panel.className).toContain("w-full");
    expect(panel.className).toContain("min-h-screen");
    expect(panel.className).not.toContain("lg:grid-cols-[240px_minmax(0,1fr)]");
    expect(panel.className).not.toContain("max-w-[1440px]");
    expect(document.querySelector('[aria-label="设置二级菜单"]')).toBeNull();
    expect(document.body.textContent).toContain("机构共享 AI 接口");
    expect(document.body.textContent).toContain("常规与外观");
    expect(document.body.textContent).toContain("账号与角色切换");
    expect(document.body.textContent).not.toContain("机构品牌设置");
    expect(document.body.textContent).toContain("由机构管理员统一维护");
    expect(document.body.textContent).toContain("服务端尚未配置 AI 通道环境变量");
    expect(panel.textContent).toContain("修改密码");
    expect(panel.textContent).toContain("退出登录");
    expect(panel.textContent).not.toContain("保存名称");
    expect(document.body.textContent).not.toContain("用户名");
    expect(document.body.textContent).not.toContain("口令");
    expect([...document.querySelectorAll("button")].some((item) => item.textContent === "保存名称")).toBe(false);
    expect([...document.querySelectorAll("button")].some((item) => item.textContent === "测试连通性")).toBe(false);
  });

  it("lets an admin save the name and keeps the probe body free of a key", async () => {
    installFetch((path, options) => {
      if (path === "/api/session") {
        return jsonResponse(200, { role: "admin", display_name: "admin-set", csrf_token: "csrf-set", user_id: "admin-set" });
      }
      if (path === "/api/branding" && (!options.method || options.method === "GET")) return jsonResponse(200, brand);
      if (path === "/api/ai/status") return jsonResponse(200, { ...ai, configured: true, provider: "volcengine", model: "unit-model", key_managed_by: "server_env" });
      if (path === "/api/admin/branding") {
        return jsonResponse(200, { ...brand, org_name: "新合成机构", updated_at: "2026-12-05T01:00:00Z" });
      }
      if (path === "/api/admin/ai/test-connection") {
        return jsonResponse(200, { ok: false, status: "unconfigured", latency_ms: null, provider: "mock", model: "", message: "服务端尚未配置 AI 通道环境变量" });
      }
      if (path === "/api/admin/ai/slots") return jsonResponse(200, slotsDoc());
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });
    await renderAt("/admin");
    await settle(() => document.body.textContent.includes("保存名称"));
    expect(document.body.textContent).toContain("机构品牌设置");
    expect(document.querySelector('[aria-label="设置二级菜单"]')).toBeNull();
    expect([...document.querySelectorAll("button")].some((item) => item.textContent === "全部模块")).toBe(false);
    const input = document.querySelector("[aria-label=当前机构名称]");
    await act(async () => {
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
      setter.call(input, "新合成机构");
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent === "保存名称").click();
    });
    await settle(() => document.body.textContent.includes("机构品牌已保存"));
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === "共享 AI 接口").click();
    });
    await settle(() => document.body.textContent.includes("当前使用环境变量通道（网页不回显密钥）"));
    expect(document.body.textContent).not.toContain("保存名称");
    const saved = fetch.mock.calls.find((item) => item[0] === "/api/admin/branding");
    expect(saved[1].headers["X-K12-CSRF"]).toBe("csrf-set");
    expect(JSON.parse(saved[1].body).org_name).toBe("新合成机构");
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent === "测试连通性").click();
    });
    await settle(() => document.body.textContent.includes("服务端尚未配置 AI 通道环境变量"));
    const probe = fetch.mock.calls.find((item) => item[0] === "/api/admin/ai/test-connection");
    const raw = JSON.stringify(probe);
    expect(raw).not.toContain("api_key");
    expect(raw).not.toContain("sk-");
  });

  it("keeps each settings tab to its own panel and saves a slot without echoing the key", async () => {
    installFetch((path, options) => {
      if (path === "/api/session") {
        return jsonResponse(200, { role: "admin", display_name: "admin-set", csrf_token: "csrf-set", user_id: "admin-set" });
      }
      if (path === "/api/branding") return jsonResponse(200, brand);
      if (path === "/api/ai/status") return jsonResponse(200, ai);
      if (path === "/api/admin/ai/slots" && (!options.method || options.method === "GET")) return jsonResponse(200, slotsDoc());
      if (String(path).endsWith("/test")) {
        return jsonResponse(200, { ok: true, status: "ok", latency_ms: 12, message: "连通正常" });
      }
      if (String(path).startsWith("/api/admin/ai/slots/")) {
        return jsonResponse(200, { key_changed: true, key_cleared: false, slot: { ...slotsDoc().slots[1], api_key_hint: "****9a3f", has_key: true } });
      }
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });
    await renderAt("/admin");
    await settle(() => document.body.textContent.includes("保存名称"));
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === "共享 AI 接口").click();
    });
    await settle(() => document.body.textContent.includes("共用主通道 API Key"));
    expect(document.body.textContent).not.toContain("保存名称");
    expect(document.body.textContent).not.toContain("画面密度");
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === "常规与外观").click();
    });
    expect(document.body.textContent).toContain("画面密度");
    expect(document.body.textContent).not.toContain("共用主通道 API Key");
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === "共享 AI 接口").click();
    });
    const card = document.querySelector('[data-slot="text_analysis"]');
    expect(card.querySelector('input[type="password"]')).toBeNull();
    await act(async () => {
      [...card.querySelectorAll("button")].find((item) => item.textContent === "独立填写跨平台 API Key").click();
    });
    const input = card.querySelector('input[type="password"]');
    await act(async () => {
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
      setter.call(input, "unit-key-9a3f");
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await act(async () => {
      [...card.querySelectorAll("button")].find((item) => item.textContent === "保存配置").click();
    });
    await settle(() => card.textContent.includes("配置已保存"));
    const saved = fetch.mock.calls.find((item) => item[0] === "/api/admin/ai/slots/text_analysis");
    expect(JSON.parse(saved[1].body).api_key).toBe("unit-key-9a3f");
    expect(input.value).toBe("");
    expect(document.body.textContent).not.toContain("unit-key-9a3f");
    expect(document.body.textContent).toContain("独立填写跨平台 API Key");
  });

  it("keeps /settings available for an admin without the old sidebar", async () => {
    installFetch((path) => {
      if (path === "/api/session") {
        return jsonResponse(200, { role: "admin", display_name: "admin-set", csrf_token: "csrf-set", user_id: "admin-set" });
      }
      if (path === "/api/branding") return jsonResponse(200, brand);
      return jsonResponse(200, {});
    });
    await renderAt("/settings");
    await settle(() => document.body.textContent.includes("设置已并入管理后台"));
    expect(document.body.textContent).toContain("打开机构品牌与校历");
    expect(document.body.textContent).toContain("画面密度");
    expect(document.querySelector('[aria-label="设置二级菜单"]')).toBeNull();
    const panel = document.querySelector('[aria-label="系统设置"]');
    expect(panel.textContent).not.toContain("保存名称");
    expect(panel.textContent).not.toContain("退出登录");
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
    key_encryption_message: "",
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
      updated_at: "2026-12-05T00:00:00Z",
    })),
  };
}
