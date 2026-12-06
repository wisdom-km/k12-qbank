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
  question_version_id: "q-v1",
};

const question = {
  question_version_id: "qv-synth-l2",
  book_id: "synth-book",
  lesson_title: "合成课时",
  question_approved: true,
  answer_approved: false,
  retired: false,
};

const emptyView = {
  override: null,
  effective_space: "medium",
  blank_count: 1,
  default_blank_width: 156,
  default_box_height: 160,
  content_width: 499,
  has_override: false,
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
  await settle(() => button("逐题排版复核"));
  await act(async () => {
    button("逐题排版复核").click();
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

function adminGets(path) {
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
    return jsonResponse(200, { templates: [{ template_id: "builtin-default", name: "系统默认 A4", is_default: true, params: {} }] });
  }
  if (path.startsWith("/api/admin/ai/accuracy")) {
    return jsonResponse(200, { current_threshold: 0.6, available_models: [], runs: { total: 0 }, items: { decided_total: 0 }, thresholds: [] });
  }
  return null;
}

describe("admin layout override", () => {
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

  it("reads a question, previews the draft, saves it, and restores the default", async () => {
    let saved = false;
    installFetch((path, options) => {
      const listed = adminGets(path);
      if (listed) return listed;
      if (path === "/api/admin/layout/questions/qv-synth-l2" && (!options.method || options.method === "GET")) {
        if (!saved) return jsonResponse(200, emptyView);
        return jsonResponse(200, {
          ...emptyView,
          has_override: true,
          override: {
            question_version_id: "qv-synth-l2",
            answer_space: "small",
            option_cols: "2",
            blank_widths: [80, 90],
            box_height: 100,
          },
        });
      }
      if (path === "/api/admin/layout/preview" && options.method === "POST") {
        expect(options.headers["X-K12-CSRF"]).toBe("csrf-admin");
        expect(options.credentials).toBe("same-origin");
        const body = JSON.parse(options.body);
        expect(body.question_version_ids).toEqual(["qv-synth-l2"]);
        const draft = body.draft_overrides["qv-synth-l2"];
        if (draft.answer_space === "small") {
          expect(draft).toEqual({
            answer_space: "small",
            option_cols: "2",
            blank_widths: [80, 90],
            box_height: 100,
            answer_style: null,
          });
        }
        return pdfResponse();
      }
      if (path === "/api/admin/layout/questions/qv-synth-l2" && options.method === "PUT") {
        expect(options.headers["X-K12-CSRF"]).toBe("csrf-admin");
        expect(JSON.parse(options.body).box_height).toBe(100);
        saved = true;
        return jsonResponse(200, { outcome: "saved" });
      }
      if (path === "/api/admin/layout/questions/qv-synth-l2" && options.method === "DELETE") {
        expect(options.headers["X-K12-CSRF"]).toBe("csrf-admin");
        saved = false;
        return jsonResponse(200, { outcome: "reset" });
      }
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });

    await renderAdmin();
    await settle(() => document.querySelector("select[name=layout-question] option[value='qv-synth-l2']"));
    const select = document.querySelector("select[name=layout-question]");
    await act(async () => {
      select.value = "qv-synth-l2";
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await settle(() => document.body.textContent.includes("尚未覆写") && document.body.textContent.includes("160"));
    expect(document.body.textContent).toContain("qv-synth-l2");
    expect(document.body.textContent).toContain("synth-book");
    expect(document.body.textContent).toContain("合成课时");
    expect(document.body.textContent).toContain("未核准");

    await act(async () => {
      setValue(document.querySelector("select[name=layout-space]"), "small");
      setValue(document.querySelector("select[name=layout-cols]"), "2");
      setValue(document.querySelector("input[name=layout-widths]"), "80, 90");
      setValue(document.querySelector("input[name=layout-height]"), "100");
    });
    await act(async () => {
      button("预览 PDF").click();
    });
    await settle(() => document.querySelector("iframe") && document.querySelector("iframe").getAttribute("src") === "blob:preview-synth#navpanes=0&view=Fit");
    expect(document.querySelector(".review-bar").className).toContain("items-end");
    expect(document.querySelector("select[name=layout-lesson]").className).toContain("h-11");
    expect(document.querySelector(".layout-studio").className).toContain("lg:grid-cols-[minmax(360px,460px)_minmax(0,1fr)]");
    expect(document.querySelector(".layout-studio").className).toContain("gap-gutter-md");
    expect(document.querySelector("iframe").parentElement.className).toContain("h-[74vh]");
    expect(document.querySelector("iframe").parentElement.className).toContain("max-h-[800px]");
    expect(document.querySelector(".layout-preview-pane").className).toContain("max-w-[680px]");
    expect(document.querySelector(".layout-preview-pane").className).toContain("lg:sticky");
    expect(document.body.textContent).toContain("预览未保存");
    expect(document.body.textContent).toContain("新标签页打开");

    await act(async () => {
      button("保存（全员复用）").click();
    });
    await settle(() => document.body.textContent.includes("已保存 saved") && document.body.textContent.includes("已有覆写"));

    await act(async () => {
      button("恢复默认").click();
    });
    await settle(() => document.body.textContent.includes("已恢复默认 reset") && document.body.textContent.includes("尚未覆写"));
    cleanup();
    cleanup = () => {};
    expect(URL.revokeObjectURL).toHaveBeenCalled();
  });

  it("drops the previous blob preview when another question is selected", async () => {
    const other = { ...question, question_version_id: "qv-synth-l2-b", lesson_title: "另一课时" };
    installFetch((path, options) => {
      if (path === "/api/catalog") return jsonResponse(200, { items: [question, other] });
      const listed = adminGets(path);
      if (listed) return listed;
      if (path.startsWith("/api/admin/layout/questions/") && (!options.method || options.method === "GET")) {
        return jsonResponse(200, emptyView);
      }
      if (path === "/api/admin/layout/preview" && options.method === "POST") return pdfResponse();
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });

    await renderAdmin();
    await settle(() => document.querySelector("select[name=layout-question] option[value='qv-synth-l2-b']"));
    const select = document.querySelector("select[name=layout-question]");
    await act(async () => {
      select.value = "qv-synth-l2";
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await settle(() => document.querySelector("select[name=layout-space]"));
    await act(async () => {
      button("预览 PDF").click();
    });
    await settle(() => document.querySelector("iframe") && document.querySelector("iframe").getAttribute("src") === "blob:preview-synth#navpanes=0&view=Fit");
    URL.revokeObjectURL.mockClear();
    await act(async () => {
      select.value = "qv-synth-l2-b";
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await settle(() => document.querySelector("iframe") === null);
    expect(document.querySelector("iframe")).toBeNull();
    expect(document.body.textContent).not.toContain("预览未保存");
    expect(URL.revokeObjectURL).toHaveBeenCalled();
    cleanup();
    cleanup = () => {};
  });

  it("syncs chips and sliders into the draft", async () => {
    installFetch((path, options) => {
      const listed = adminGets(path);
      if (listed) return listed;
      if (path === "/api/admin/layout/questions/qv-synth-l2" && (!options.method || options.method === "GET")) {
        return jsonResponse(200, emptyView);
      }
      if (path === "/api/admin/layout/preview") return pdfResponse();
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });

    await renderAdmin();
    await settle(() => document.querySelector("select[name=layout-question] option[value='qv-synth-l2']"));
    const select = document.querySelector("select[name=layout-question]");
    await act(async () => {
      select.value = "qv-synth-l2";
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await settle(() => document.querySelector("select[name=layout-space]"));
    await act(async () => {
      button("small").click();
    });
    expect(document.querySelector("select[name=layout-space]").value).toBe("small");
    await act(async () => {
      button("2 列").click();
    });
    expect(document.querySelector("select[name=layout-cols]").value).toBe("2");
    await act(async () => {
      setValue(document.querySelector("input[name=layout-height-range]"), "120");
    });
    expect(document.querySelector("input[name=layout-height]").value).toBe("120");
    await act(async () => {
      button("blanks").click();
    });
    expect(document.querySelector("input[name=layout-blank-0]")).toBeTruthy();
    expect(document.querySelector("input[name=layout-height-range]").disabled).toBe(true);
    expect(document.body.textContent).toContain("当前档位不使用自定义框高");
  });

  it("clears a leftover box height when the space does not use one", async () => {
    let previewBody = null;
    installFetch((path, options) => {
      const listed = adminGets(path);
      if (listed) return listed;
      if (path === "/api/admin/layout/questions/qv-synth-l2" && (!options.method || options.method === "GET")) {
        return jsonResponse(200, emptyView);
      }
      if (path === "/api/admin/layout/preview") {
        previewBody = JSON.parse(options.body);
        return pdfResponse();
      }
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });

    await renderAdmin();
    await settle(() => document.querySelector("select[name=layout-question] option[value='qv-synth-l2']"));
    const select = document.querySelector("select[name=layout-question]");
    await act(async () => {
      select.value = "qv-synth-l2";
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await settle(() => document.querySelector("select[name=layout-space]"));
    await act(async () => {
      button("small").click();
    });
    await act(async () => {
      setValue(document.querySelector("input[name=layout-height-range]"), "120");
    });
    expect(document.querySelector("input[name=layout-height]").value).toBe("120");
    await act(async () => {
      button("blanks").click();
    });
    expect(document.querySelector("input[name=layout-height]").value).toBe("");
    await act(async () => {
      button("预览 PDF").click();
    });
    await settle(() => previewBody && previewBody.draft_overrides["qv-synth-l2"].answer_space === "blanks");
    expect(previewBody.draft_overrides["qv-synth-l2"].box_height).toBe(null);
    expect(previewBody.draft_overrides["qv-synth-l2"].answer_space).toBe("blanks");
    expect(previewBody.draft_overrides["qv-synth-l2"].answer_style).toBe(null);
  });

  it("steps through questions and writes the answer style", async () => {
    const other = { ...question, question_version_id: "qv-synth-l2-b", book_id: "synth-book-b", lesson_title: "另一课时" };
    const puts = [];
    installFetch((path, options) => {
      if (path === "/api/catalog") return jsonResponse(200, { items: [question, other] });
      if (path === "/api/admin/layout/overrides") return jsonResponse(200, { question_version_ids: ["qv-synth-l2"] });
      const listed = adminGets(path);
      if (listed) return listed;
      if (path.startsWith("/api/admin/layout/questions/") && (!options.method || options.method === "GET")) {
        return jsonResponse(200, emptyView);
      }
      if (path === "/api/admin/layout/preview") return pdfResponse();
      if (options.method === "PUT") {
        puts.push(JSON.parse(options.body));
        return jsonResponse(200, { outcome: "saved" });
      }
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });

    await renderAdmin();
    await settle(() => document.querySelector("select[name=layout-question] option[value='qv-synth-l2-b']"));
    const lesson = document.querySelector("select[name=layout-lesson]");
    await act(async () => {
      setValue(lesson, "synth-book · 合成课时");
    });
    expect(document.querySelector("select[name=layout-question] option[value='qv-synth-l2']")).toBeTruthy();
    expect(document.querySelector("select[name=layout-question] option[value='qv-synth-l2-b']")).toBeNull();
    await act(async () => {
      setValue(lesson, "");
      setValue(document.querySelector("select[name=layout-status]"), "saved");
    });
    expect(document.querySelector("select[name=layout-question] option[value='qv-synth-l2']")).toBeTruthy();
    expect(document.querySelector("select[name=layout-question] option[value='qv-synth-l2-b']")).toBeNull();
    await act(async () => {
      setValue(document.querySelector("select[name=layout-status]"), "all");
    });
    const select = document.querySelector("select[name=layout-question]");
    await act(async () => {
      setValue(select, "qv-synth-l2");
    });
    await settle(() => button("没问题，下一题") && document.body.textContent.includes("第 1 / 2 题"));
    const before = puts.length;
    await act(async () => {
      button("没问题，下一题").click();
    });
    await settle(() => document.querySelector("select[name=layout-question]").value === "qv-synth-l2-b");
    expect(puts.length).toBe(before);
    await act(async () => {
      button("上一题").click();
    });
    await settle(() => document.querySelector("select[name=layout-question]").value === "qv-synth-l2");
    await act(async () => {
      button("行内（括号/横线）").click();
    });
    expect(document.querySelector("select[name=layout-style]").value).toBe("inline");
    await act(async () => {
      button("保存并看下一题").click();
    });
    await settle(() => document.querySelector("select[name=layout-question]").value === "qv-synth-l2-b" && puts.length > before);
    expect(puts.at(-1).answer_style).toBe("inline");
    await act(async () => {
      button("独立轻框").click();
    });
    await act(async () => {
      button("保存（全员复用）").click();
    });
    await settle(() => puts.at(-1) && puts.at(-1).answer_style === "box" && document.body.textContent.includes("已保存"));
    await act(async () => {
      button("保存并看下一题").click();
    });
    await settle(() => document.body.textContent.includes("已到最后一题"));
    expect(document.querySelector("select[name=layout-question]").value).toBe("qv-synth-l2-b");
  });

  it("revokes the old preview and skips auto refresh when it is off", async () => {
    const other = { ...question, question_version_id: "qv-synth-l2-b", lesson_title: "另一课时" };
    const seen = [];
    installFetch((path, options) => {
      if (path === "/api/catalog") return jsonResponse(200, { items: [question, other] });
      const listed = adminGets(path);
      if (listed) return listed;
      if (path.startsWith("/api/admin/layout/questions/") && (!options.method || options.method === "GET")) {
        return jsonResponse(200, emptyView);
      }
      if (path === "/api/admin/layout/preview") {
        seen.push(JSON.parse(options.body).question_version_ids[0]);
        return pdfResponse();
      }
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });

    await renderAdmin();
    await settle(() => document.querySelector("select[name=layout-question] option[value='qv-synth-l2-b']"));
    const select = document.querySelector("select[name=layout-question]");
    await act(async () => {
      setValue(select, "qv-synth-l2");
    });
    await settle(() => document.querySelector("iframe") && seen.includes("qv-synth-l2"));
    URL.revokeObjectURL.mockClear();
    seen.length = 0;
    await act(async () => {
      setValue(select, "qv-synth-l2-b");
    });
    expect(document.querySelector("iframe")).toBeNull();
    expect(URL.revokeObjectURL).toHaveBeenCalled();
    expect(seen).not.toContain("qv-synth-l2-b");
    await settle(() => seen.includes("qv-synth-l2-b"));
    await flush();
    await flush();
    const box = [...document.querySelectorAll("label")].find((item) => item.textContent.includes("切题/调整后自动刷新 PDF")).querySelector("input");
    await act(async () => {
      box.click();
    });
    expect(box.checked).toBe(false);
    const marked = seen.length;
    await act(async () => {
      setValue(document.querySelector("select[name=layout-question]"), "qv-synth-l2");
    });
    await flush();
    await flush();
    expect(seen.length).toBe(marked);
  });
});

function setValue(node, value) {
  const setter = Object.getOwnPropertyDescriptor(node.tagName === "SELECT" ? HTMLSelectElement.prototype : HTMLInputElement.prototype, "value").set;
  setter.call(node, value);
  node.dispatchEvent(new Event("input", { bubbles: true }));
  node.dispatchEvent(new Event("change", { bubbles: true }));
}
