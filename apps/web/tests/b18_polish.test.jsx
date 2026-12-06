import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AiAccuracyPanel } from "../src/ai_accuracy_panel.jsx";
import { dropSession } from "../src/auth.js";
import { applyBranding, DEFAULT_BRAND } from "../src/branding.js";
import { LayoutOverridePanel } from "../src/layout_override_panel.jsx";
import { LayoutTemplatePanel } from "../src/layout_template_panel.jsx";
import { LoginPage } from "../src/login_page.jsx";
import { BrandWorkspace } from "../src/settings_page.jsx";

const REMEMBER_KEY = "k12_remembered_username";
const PASS = "b18-pass1";

const PARAMS = {
  page_width: 595,
  page_height: 842,
  margin_left: 48,
  margin_right: 48,
  margin_top: 36,
  margin_bottom: 42,
  font_size: 11,
  line_height: 16,
  item_gap: 12,
  box_top_gap: 6,
  header_x: 48,
  header_y: 812,
  header_font_size: 10,
  qr_module: 1.8,
  qr_quiet_modules: 4,
  mark_size: 14,
  mark_inset: 16,
  letter_width: 36,
  letter_height: 24,
  blank_width: 156,
  blank_height: 24,
  blank_gap: 10,
  small_height: 80,
  medium_height: 160,
  large_height: 240,
};

const sharedField = ["rounded-lg", "bg-light-surface-container-low", "border", "border-light-outline-variant", "h-11"];

let cleanup = () => {};
let credentialStore = vi.fn(async () => {});

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: () => null },
    text: async () => JSON.stringify(body),
    json: async () => body,
    blob: async () => new Blob(["%PDF-b18"], { type: "application/pdf" }),
  };
}

function installFetch(handler) {
  vi.stubGlobal("fetch", vi.fn((path, options) => Promise.resolve(handler(String(path), options || {}))));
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

function dumpStorage() {
  return JSON.stringify(window.localStorage) + JSON.stringify(window.sessionStorage) + document.cookie;
}

describe("b18 polish", () => {
  beforeEach(() => {
    dropSession();
    applyBranding(DEFAULT_BRAND);
    window.localStorage.clear();
    window.sessionStorage.clear();
    credentialStore = vi.fn(async () => {});
    window.PasswordCredential = class PasswordCredential {
      constructor(data) {
        Object.assign(this, data);
      }
    };
    Object.defineProperty(navigator, "credentials", { configurable: true, value: { store: credentialStore } });
    URL.createObjectURL = vi.fn(() => "blob:b18-preview");
    URL.revokeObjectURL = vi.fn();
    cleanup = () => {};
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    delete window.PasswordCredential;
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("uses one rounded rectangle for both fields and drops the hardcoded brand copy", async () => {
    installFetch((path) => (path === "/api/branding" ? jsonResponse(200, DEFAULT_BRAND) : jsonResponse(200, {})));
    await renderNode(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    );
    await settle(() => document.querySelector("h1") && document.querySelector("h1").textContent === "番茄教育");
    const username = document.querySelector("#login-username");
    const password = document.querySelector("#login-password");
    const form = document.querySelector("form");
    expect(username.getAttribute("name")).toBe("username");
    expect(password.getAttribute("name")).toBe("password");
    expect(username.getAttribute("autocomplete")).toBe("username");
    expect(password.getAttribute("autocomplete")).toBe("current-password");
    expect(form.getAttribute("action")).toBe("/api/login");
    expect(form.getAttribute("method")).toBe("post");
    expect(form.getAttribute("autocomplete")).toBe("on");
    for (const token of sharedField) {
      expect(username.className).toContain(token);
      expect(password.className).toContain(token);
    }
    expect(password.className).not.toContain("rounded-xl");
    expect(password.className).not.toContain("bg-light-surface-container-lowest");
    expect(document.body.textContent).not.toContain("机构主导，高效协同");
    expect(document.body.textContent).not.toContain("老师账号");
    expect(document.body.textContent).not.toContain("管理员账号");
    expect(document.body.textContent).toContain("专注精准教学与学情成长");
    const footer = [...document.querySelectorAll("footer p")].find((item) => item.textContent.includes("Copyright © 2025-2026"));
    expect(footer.className).toContain("font-label");
    expect(footer.className).toContain("text-label-sm");
    expect(footer.className).toContain("text-light-on-surface-variant/60");
    expect(footer.className).toContain("opacity-75");
  });

  it("refills the remembered username and clears it when the box is unchecked", async () => {
    window.localStorage.setItem(REMEMBER_KEY, "teacher-b18");
    installFetch(() => jsonResponse(200, DEFAULT_BRAND));
    await renderNode(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    );
    await settle(() => document.querySelector("#login-username").value === "teacher-b18");
    expect(document.querySelector("#remember-account").checked).toBe(true);
    await act(async () => {
      setValue(document.querySelector("#login-password"), PASS);
      document.querySelector("#remember-account").click();
    });
    expect(window.localStorage.getItem(REMEMBER_KEY)).toBeNull();
    expect(dumpStorage()).not.toContain(PASS);
    expect(credentialStore).not.toHaveBeenCalled();
  });

  it("writes the username only after a successful login and asks the browser to store the credential", async () => {
    installFetch((path, options) => {
      if (path === "/api/login") {
        const body = JSON.parse(options.body);
        expect(body).toEqual({ username: "teacher-b18", secret: PASS });
        return jsonResponse(200, { role: "admin", user_id: "admin-b18", csrf_token: "csrf-b18", student_ids: [] });
      }
      return jsonResponse(200, DEFAULT_BRAND);
    });
    await renderNode(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    );
    await settle(() => document.querySelector("#login-username"));
    await act(async () => {
      setValue(document.querySelector("#login-username"), "  teacher-b18  ");
      setValue(document.querySelector("#login-password"), PASS);
      document.querySelector("#remember-account").click();
    });
    await act(async () => {
      document.querySelector("form").requestSubmit();
    });
    await settle(() => window.localStorage.getItem(REMEMBER_KEY) === "teacher-b18");
    expect(dumpStorage()).not.toContain(PASS);
    expect(credentialStore).toHaveBeenCalledTimes(1);
    expect(credentialStore.mock.calls[0][0].id).toBe("teacher-b18");
    expect(credentialStore.mock.calls[0][0].password).toBe(PASS);
  });

  it("does not keep the username when login fails", async () => {
    installFetch((path) => {
      if (path === "/api/login") return jsonResponse(401, { code: "invalid_credentials", message: "invalid_credentials" });
      return jsonResponse(200, DEFAULT_BRAND);
    });
    await renderNode(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    );
    await settle(() => document.querySelector("#login-username"));
    await act(async () => {
      setValue(document.querySelector("#login-username"), "teacher-b18");
      setValue(document.querySelector("#login-password"), PASS);
      document.querySelector("#remember-account").click();
    });
    await act(async () => {
      document.querySelector("form").requestSubmit();
    });
    await settle(() => document.body.textContent.includes("invalid_credentials"));
    expect(window.localStorage.getItem(REMEMBER_KEY)).toBeNull();
    expect(dumpStorage()).not.toContain(PASS);
    expect(credentialStore).not.toHaveBeenCalled();
  });

  it("tells the admin that the slogan shows on the login brand and the desk", async () => {
    installFetch((path) => (path === "/api/branding" ? jsonResponse(200, DEFAULT_BRAND) : jsonResponse(404, { code: "not_found", message: "not_found" })));
    await renderNode(<BrandWorkspace />);
    await settle(() => document.body.textContent.includes("保存后会同步展示在登录页左侧品牌主区与工作台左上角"));
  });

  it("caps the template canvas and fits the preview page", async () => {
    installFetch((path) => {
      if (path === "/api/admin/layout/templates") {
        return jsonResponse(200, { templates: [{ template_id: "builtin-default", name: "系统默认 A4", is_default: true, params: PARAMS }] });
      }
      if (path === "/api/catalog") return jsonResponse(200, { items: [{ question_version_id: "qv-b18" }] });
      if (path === "/api/admin/layout/preview") return jsonResponse(200, {});
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });
    await renderNode(<LayoutTemplatePanel />);
    await settle(() => document.querySelector('[aria-label="卷面画布"]'));
    const studio = document.querySelector(".layout-studio");
    expect(studio.className).toContain("w-full");
    expect(studio.className).toContain("lg:grid-cols-2");
    expect(studio.className).not.toContain("max-w-6xl");
    const paper = document.querySelector('[aria-label="卷面画布"]');
    const canvas = document.querySelector(".layout-canvas-frame");
    expect(paper.getAttribute("class")).toContain("w-full");
    expect(paper.getAttribute("class")).toContain("h-full");
    expect(paper.getAttribute("class")).not.toContain("max-h-[70vh]");
    expect(canvas.className).not.toContain("max-w-[460px]");
    expect(canvas.className).not.toContain("max-w-[500px]");
    expect(canvas.getAttribute("data-canvas-mode")).toBe("fit");
    expect(canvas.style.width === "100%" || canvas.style.width.endsWith("px")).toBe(true);
    const sliders = document.querySelector(".layout-sliders");
    expect(sliders.className).toContain("xl:grid-cols-3");
    expect(studio.contains(sliders)).toBe(false);
    expect(document.querySelector(".template-fields").className).toContain("xl:grid-cols-3");
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent === "预览模板 PDF").click();
    });
    await settle(() => document.querySelector('iframe[title="模板预览"]'));
    const frame = document.querySelector('iframe[title="模板预览"]');
    expect(frame.getAttribute("src")).toBe("blob:b18-preview#navpanes=0&view=Fit");
    expect(frame.parentElement.className).toContain("flex-1");
    expect(frame.parentElement.className).toContain("min-h-[28rem]");
    expect(frame.parentElement.className).not.toContain("h-[70vh]");
    expect(frame.parentElement.className).not.toContain("max-h-[740px]");
    expect(frame.className).toContain("flex-1");
    expect(frame.className).toContain("min-h-0");
  });

  it("keeps the override desk in a capped Fit preview", async () => {
    installFetch((path) => {
      if (path === "/api/catalog") return jsonResponse(200, { items: [{ question_version_id: "qv-b18", book_id: "book-b18", lesson_title: "课时" }] });
      if (path === "/api/admin/layout/overrides") return jsonResponse(200, { question_version_ids: [] });
      if (path.startsWith("/api/admin/layout/questions/")) {
        return jsonResponse(200, {
          override: null,
          effective_space: "medium",
          blank_count: 1,
          default_blank_width: 156,
          default_box_height: 160,
          content_width: 499,
          has_override: false,
        });
      }
      if (path === "/api/admin/layout/preview") return jsonResponse(200, {});
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });
    await renderNode(<LayoutOverridePanel />);
    await settle(() => document.querySelector("select[name=layout-question] option[value='qv-b18']"));
    const select = document.querySelector("select[name=layout-question]");
    await act(async () => {
      setValue(select, "qv-b18");
    });
    await settle(() => document.querySelector('iframe[title="版式预览"]'));
    const studio = document.querySelector(".layout-studio");
    expect(studio.className).toContain("lg:grid-cols-[minmax(360px,460px)_minmax(0,1fr)]");
    expect(studio.className).toContain("gap-gutter-md");
    const pane = document.querySelector(".layout-preview-pane");
    expect(pane.className).toContain("max-w-[680px]");
    expect(pane.className).toContain("lg:sticky");
    expect(pane.className).toContain("lg:top-4");
    const frame = document.querySelector('iframe[title="版式预览"]');
    expect(frame.getAttribute("src")).toBe("blob:b18-preview#navpanes=0&view=Fit");
    expect(frame.parentElement.className).toContain("h-[74vh]");
    expect(frame.parentElement.className).toContain("min-h-[30rem]");
    expect(frame.parentElement.className).toContain("max-h-[800px]");
  });

  it("renders the accuracy section as two structured tables", async () => {
    installFetch((path) => {
      if (!String(path).startsWith("/api/admin/ai/accuracy")) return jsonResponse(404, { code: "not_found", message: "not_found" });
      return jsonResponse(200, {
        current_threshold: 0.6,
        available_models: [],
        runs: {
          total: 4,
          succeeded: 3,
          failed: 1,
          active: 0,
          failed_by_code: { model_output_invalid: 2 },
          external_match: { matched: 7, mismatched: 1, missing: 0 },
          page_match: { matched: 2, mismatched: 0, missing: 1 },
          input_tokens: 20,
          output_tokens: 8,
        },
        items: {
          decided_total: 9,
          linked_ai: 6,
          unlinked_manual: 3,
          agreement_rate: 0.8,
          by_judged_by: {
            local: { total: 4, decisive: 3, agreed: 3, disagreed: 0, agreement_rate: 1 },
            model: { total: 2, decisive: 2, agreed: 1, disagreed: 1, agreement_rate: 0.5 },
          },
        },
        thresholds: [],
      });
    });
    await renderNode(<AiAccuracyPanel />);
    await settle(() => document.body.textContent.includes("运行与识别健康度"));
    expect(document.body.textContent).toContain("运行状态");
    expect(document.body.textContent).toContain("学号匹配");
    expect(document.body.textContent).toContain("页码匹配");
    expect(document.body.textContent).toContain("本地判分");
    expect(document.body.textContent).toContain("模型判分");
    expect(document.body.textContent).toContain("判分来源");
    expect(document.body.textContent).toContain("一致率");
    expect(document.body.textContent).toContain("model_output_invalid × 2");
    expect(document.body.textContent).toContain("已批改 9 · 关联 AI 6 · 未关联 3");
    const heading = [...document.querySelectorAll("h3")].find((item) => item.textContent === "运行与识别健康度");
    expect(heading.parentElement.parentElement.className).toContain("xl:grid-cols-2");
    const row = [...document.querySelectorAll("tr")].find((item) => item.textContent.includes("学号匹配"));
    expect(row.textContent).toContain("一致 7");
    expect(row.querySelector(".tabular-nums")).toBeTruthy();
  });
});
