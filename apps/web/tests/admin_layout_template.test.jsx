import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { AppRoutes } from "../src/routes.jsx";

const admin = {
  role: "admin",
  display_name: "admin-one",
  csrf_token: "csrf-admin",
  actor_teacher_id: "admin-1",
  user_id: "admin-1",
  student_ids: [],
  question_version_id: "qv-synth-l3",
};

const question = {
  question_version_id: "qv-synth-l3",
  book_id: "synth-book",
  lesson_title: "合成课时",
  question_approved: true,
  answer_approved: false,
  retired: false,
};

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

const pending = [];
let cleanup = () => {};

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: () => "req-test" },
    text: async () => JSON.stringify(body),
    json: async () => body,
    blob: async () => new Blob([JSON.stringify(body)]),
  };
}

function pdfResponse() {
  return {
    ok: true,
    status: 200,
    headers: { get: () => null },
    blob: async () => new Blob(["%PDF-synth"], { type: "application/pdf" }),
    text: async () => "%PDF-synth",
  };
}

function installFetch(handler) {
  pending.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      (path, options) =>
        new Promise((resolve) => {
          pending.push(() => resolve(handler(String(path), options || {})));
        }),
    ),
  );
}

async function flush() {
  await act(async () => {
    const batch = pending.splice(0, pending.length);
    for (const run of batch) run();
    for (let step = 0; step < 12; step += 1) await Promise.resolve();
  });
}

async function renderAdmin() {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/admin"]}>
        <AppRoutes />
      </MemoryRouter>,
    );
  });
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
  await settle(() => button("卷面模板画布"));
  await act(async () => {
    button("卷面模板画布").click();
  });
}

async function settle(predicate) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    if (predicate()) return;
    await flush();
  }
  throw new Error(document.body.textContent);
}

function button(label) {
  return [...document.querySelectorAll("button")].find((item) => item.textContent === label);
}

function savedRow() {
  return {
    template_id: "tpl-synth",
    name: "窄页眉",
    is_default: false,
    params: { ...PARAMS, header_x: 72 },
  };
}

function adminGets(path, rows) {
  if (path === "/api/session") return jsonResponse(200, admin);
  if (path === "/api/account/sessions") return jsonResponse(200, { sessions: [] });
  if (path === "/api/admin/teachers") return jsonResponse(200, { teachers: [] });
  if (path === "/api/admin/students") return jsonResponse(200, { students: [] });
  if (path === "/api/admin/grants") return jsonResponse(200, { grants: [] });
  if (path === "/api/admin/audit") return jsonResponse(200, { events: [] });
  if (path === "/api/admin/errors") return jsonResponse(200, { errors: [] });
  if (path === "/api/catalog") return jsonResponse(200, { items: [question] });
  if (path === "/api/admin/layout/overrides") return jsonResponse(200, { question_version_ids: [] });
  if (path === "/api/admin/layout/templates") {
    return jsonResponse(200, {
      templates: [
        { template_id: "builtin-default", name: "系统默认 A4", is_default: true, params: PARAMS },
        ...rows,
      ],
    });
  }
  if (path.startsWith("/api/admin/ai/accuracy")) {
    return jsonResponse(200, { current_threshold: 0.6, available_models: [], runs: { total: 0 }, items: { decided_total: 0 }, thresholds: [] });
  }
  return null;
}

describe("admin layout templates", () => {
  beforeEach(() => {
    dropSession();
    cleanup = () => {};
    URL.createObjectURL = vi.fn(() => "blob:preview-synth");
    URL.revokeObjectURL = vi.fn();
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("lists templates, previews the draft, saves a copy, and deletes it", async () => {
    let saved = false;
    installFetch((path, options) => {
      const method = options.method || "GET";
      const rows = [savedRow()];
      if (saved) {
        rows.unshift({
          template_id: "tpl-new",
          name: "窄页眉 副本",
          is_default: false,
          params: { ...PARAMS, header_x: 72 },
        });
      }
      const listed = adminGets(path, rows);
      if (listed && method === "GET") return listed;
      if (path === "/api/admin/layout/preview" && method === "POST") {
        expect(options.headers["X-K12-CSRF"]).toBe("csrf-admin");
        expect(options.credentials).toBe("same-origin");
        const body = JSON.parse(options.body);
        expect(body.question_version_ids).toEqual(["qv-synth-l3"]);
        expect(body.draft_params.header_x).toBe(72);
        expect(body.draft_params.qr_x).toBeUndefined();
        return pdfResponse();
      }
      if (path === "/api/admin/layout/templates" && method === "POST") {
        expect(options.headers["X-K12-CSRF"]).toBe("csrf-admin");
        const body = JSON.parse(options.body);
        expect(body.name).toBe("窄页眉 副本");
        expect(body.params.header_x).toBe(72);
        expect(body.is_default).toBe(false);
        saved = true;
        return jsonResponse(201, { template_id: "tpl-new", name: body.name, is_default: false });
      }
      if (path === "/api/admin/layout/templates/tpl-new" && method === "DELETE") {
        expect(options.headers["X-K12-CSRF"]).toBe("csrf-admin");
        saved = false;
        return jsonResponse(200, { template_id: "tpl-new", name: "", is_default: false });
      }
      if (path === "/api/admin/layout/templates/builtin-default/default" && method === "POST") {
        expect(options.headers["X-K12-CSRF"]).toBe("csrf-admin");
        return jsonResponse(200, { template_id: "builtin-default", name: "", is_default: true });
      }
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });

    await renderAdmin();
    await settle(() => button("系统默认 A4（当前默认）") && button("窄页眉"));
    expect(document.querySelector("input[name=template-header_x]").value).toBe("48");
    await act(async () => {
      button("窄页眉").click();
    });
    expect(document.querySelector("input[name=template-header_x]").value).toBe("72");
    expect(document.querySelector("input[name=template-name]").value).toBe("窄页眉");
    await act(async () => {
      button("预览模板 PDF").click();
    });
    await settle(() => document.querySelector("iframe") && document.querySelector("iframe").getAttribute("src") === "blob:preview-synth#navpanes=0&view=FitH");
    expect(document.body.textContent).toContain("预览未保存");
    expect(document.body.textContent).toContain("新标签页打开预览");
    URL.revokeObjectURL.mockClear();
    await act(async () => {
      button("系统默认 A4（当前默认）").click();
    });
    await settle(() => document.querySelector("iframe") === null);
    expect(URL.revokeObjectURL).toHaveBeenCalled();
    await act(async () => {
      button("窄页眉").click();
    });
    await act(async () => {
      button("基于当前复制新建").click();
    });
    expect(document.body.textContent).toContain("未保存的新模板");
    expect(document.querySelector("input[name=template-name]").value).toBe("窄页眉 副本");
    await act(async () => {
      button("保存模板").click();
    });
    await settle(() => button("窄页眉 副本"));
    expect(document.body.textContent).toContain("已保存 tpl-new");
    await act(async () => {
      button("删除模板").click();
    });
    await settle(() => document.body.textContent.includes("已删除") && !button("窄页眉 副本"));
    await act(async () => {
      button("设为默认").click();
    });
    await settle(() => document.body.textContent.includes("已设为默认"));
  });

  it("shows the server collision and protected-template errors", async () => {
    installFetch((path, options) => {
      const method = options.method || "GET";
      const listed = adminGets(path, [savedRow()]);
      if (listed && method === "GET") return listed;
      if (path === "/api/admin/layout/preview" && method === "POST") {
        return jsonResponse(400, { code: "validation_failed", message: "页眉与二维码重叠" });
      }
      if (path === "/api/admin/layout/templates/tpl-synth" && method === "DELETE") {
        return jsonResponse(409, { code: "default_template_protected", message: "当前默认模板不能删除" });
      }
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });

    await renderAdmin();
    await settle(() => button("窄页眉"));
    await act(async () => {
      button("窄页眉").click();
    });
    await act(async () => {
      button("预览模板 PDF").click();
    });
    await settle(() => document.body.textContent.includes("validation_failed：页眉与二维码重叠"));
    await act(async () => {
      button("删除模板").click();
    });
    await settle(() => document.body.textContent.includes("default_template_protected：当前默认模板不能删除"));
  });

  it("keeps is_default when saving the current default template", async () => {
    let putBody = null;
    installFetch((path, options) => {
      const method = options.method || "GET";
      const listed = adminGets(path, [
        {
          template_id: "tpl-default",
          name: "默认窄栏",
          is_default: true,
          params: { ...PARAMS, header_x: 80 },
        },
      ]);
      if (listed && method === "GET") return listed;
      if (path === "/api/admin/layout/templates/tpl-default" && method === "PUT") {
        putBody = JSON.parse(options.body);
        return jsonResponse(200, { template_id: "tpl-default", name: putBody.name, is_default: true });
      }
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });

    await renderAdmin();
    await settle(() => button("默认窄栏（当前默认）"));
    await act(async () => {
      button("默认窄栏（当前默认）").click();
    });
    await act(async () => {
      setValue(document.querySelector("input[name=template-header_x]"), "90");
    });
    await act(async () => {
      button("保存模板").click();
    });
    await settle(() => document.body.textContent.includes("已保存 tpl-default"));
    expect(putBody.is_default).toBe(true);
    expect(putBody.params.header_x).toBe(90);
  });

  it("rejects an empty required number without sending the request", async () => {
    let sent = 0;
    installFetch((path, options) => {
      const method = options.method || "GET";
      const listed = adminGets(path, [savedRow()]);
      if (listed && method === "GET") return listed;
      if (path === "/api/admin/layout/preview" || path.startsWith("/api/admin/layout/templates")) sent += 1;
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });

    await renderAdmin();
    await settle(() => document.querySelector("input[name=template-box_top_gap]")?.value === "6");
    await act(async () => {
      setValue(document.querySelector("input[name=template-box_top_gap]"), "");
    });
    await act(async () => {
      button("预览模板 PDF").click();
    });
    await settle(() => document.body.textContent.includes("validation_failed：box_top_gap 不能为空"));
    expect(sent).toBe(0);
    await act(async () => {
      button("保存模板").click();
    });
    expect(document.body.textContent).toContain("validation_failed：box_top_gap 不能为空");
    expect(sent).toBe(0);
  });

  it("drags the canvas, applies presets, and skips a conflicting auto preview", async () => {
    let previews = 0;
    installFetch((path, options) => {
      const method = options.method || "GET";
      const listed = adminGets(path, [savedRow()]);
      if (listed && method === "GET") return listed;
      if (path === "/api/admin/layout/preview" && method === "POST") {
        previews += 1;
        return pdfResponse();
      }
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });

    await renderAdmin();
    await settle(() => document.querySelector("[data-handle=header]"));
    await act(async () => {
      button("预览模板 PDF").click();
    });
    await settle(() => document.querySelector("iframe"));
    URL.revokeObjectURL.mockClear();
    const headerBefore = document.querySelector("input[name=template-header_x]").value;
    await drag("[data-handle=header]", 0, 0, 24, 0);
    expect(document.querySelector("input[name=template-header_x]").value).not.toBe(headerBefore);
    const marginBefore = document.querySelector("input[name=template-margin_left]").value;
    await drag("[data-handle=margin-left]", 0, 0, 16, 0);
    expect(Number(document.querySelector("input[name=template-margin_left]").value)).toBeGreaterThan(Number(marginBefore));
    await drag("[data-handle=qr]", 0, 0, 8, 0);
    expect(document.querySelector("input[name=template-qr_x]").value).not.toBe("");
    expect(document.querySelector("input[name=template-qr_y]").value).not.toBe("");
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 650));
    });
    await flush();
    expect(previews).toBeGreaterThan(1);
    expect(URL.revokeObjectURL).toHaveBeenCalled();

    await act(async () => {
      button("A4 大字护眼").click();
    });
    expect(document.querySelector("input[name=template-font_size]").value).toBe("13");
    expect(document.querySelector("input[name=template-blank_width]").value).toBe("170");
    await act(async () => {
      button("B5 紧凑").click();
    });
    expect(document.querySelector("input[name=template-page_width]").value).toBe("499");
    expect(document.querySelector("input[name=template-page_height]").value).toBe("709");
    await act(async () => {
      setValue(document.querySelector("input[name=template-qr_x]"), "220");
      setValue(document.querySelector("input[name=template-qr_y]"), "560");
    });
    await act(async () => {
      button("恢复二维码自动右上角").click();
    });
    expect(document.querySelector("input[name=template-qr_x]").value).toBe("");
    expect(document.querySelector("input[name=template-qr_y]").value).toBe("");

    const seen = previews;
    await drag("[data-handle=header]", 0, 0, 420, 0);
    expect(document.body.textContent).toContain("页眉与二维码重叠");
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 650));
    });
    await flush();
    expect(previews).toBe(seen);
  });

  it("shows the automatic QR position and keeps a queued preview", async () => {
    let previews = 0;
    installFetch((path, options) => {
      const method = options.method || "GET";
      const listed = adminGets(path, [savedRow()]);
      if (listed && method === "GET") return listed;
      if (path === "/api/admin/layout/preview" && method === "POST") {
        previews += 1;
        return pdfResponse();
      }
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });

    await renderAdmin();
    await settle(() => document.querySelector("[data-handle=qr]"));
    await act(async () => {
      button("预览模板 PDF").click();
    });
    const qr = document.querySelector("[data-handle=qr]");
    await act(async () => {
      qr.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, clientX: 0, clientY: 0, pointerId: 1 }));
    });
    expect(document.querySelector(".layout-hud").textContent).not.toContain("0.0 cm");
    expect(document.querySelector(".layout-hud").textContent).toContain("正在调整");
    await act(async () => {
      qr.dispatchEvent(new PointerEvent("pointerup", { bubbles: true, clientX: 0, clientY: 0, pointerId: 1 }));
    });
    await flush();
    expect(previews).toBe(1);
    expect(document.querySelector("iframe")).toBeTruthy();
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 650));
    });
    await flush();
    expect(previews).toBe(2);
  });

  it("keeps the sample list collapsed and stops a fourth sample", async () => {
    const four = [0, 1, 2, 3].map((number) => ({ ...question, question_version_id: "qv-synth-l3-" + number }));
    installFetch((path, options) => {
      if (path === "/api/catalog") return jsonResponse(200, { items: four });
      const method = options.method || "GET";
      const listed = adminGets(path, [savedRow()]);
      if (listed && method === "GET") return listed;
      if (path === "/api/admin/layout/preview") return pdfResponse();
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });

    await renderAdmin();
    await settle(() => document.querySelector("details.sample-picker") && document.body.textContent.includes("已选 3 / 3"));
    const picker = document.querySelector("details.sample-picker");
    expect(picker.open).toBe(false);
    expect(picker.querySelector("summary").textContent).toContain("样例题（已选 3 / 3 题，点击切换）");
    expect(picker.textContent).toContain("最多同时预览 3 道样例题，请先取消勾选 1 道再选其他题");
    const boxes = [...picker.querySelectorAll("input[type=checkbox]")];
    expect(boxes).toHaveLength(4);
    expect(boxes[0].disabled).toBe(false);
    expect(boxes[3].disabled).toBe(true);
    await act(async () => {
      boxes[0].click();
    });
    const again = [...document.querySelectorAll("details.sample-picker input[type=checkbox]")];
    expect(again[3].disabled).toBe(false);
    expect(document.querySelector("details.sample-picker summary").textContent).toContain("已选 2 / 3");
  });
});

async function drag(selector, x0, y0, x1, y1) {
  const node = document.querySelector(selector);
  await act(async () => {
    node.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, clientX: x0, clientY: y0, pointerId: 1 }));
    node.dispatchEvent(new PointerEvent("pointermove", { bubbles: true, clientX: x1, clientY: y1, pointerId: 1 }));
    node.dispatchEvent(new PointerEvent("pointerup", { bubbles: true, clientX: x1, clientY: y1, pointerId: 1 }));
  });
}

function setValue(node, value) {
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
  setter.call(node, value);
  node.dispatchEvent(new Event("input", { bubbles: true }));
  node.dispatchEvent(new Event("change", { bubbles: true }));
}
