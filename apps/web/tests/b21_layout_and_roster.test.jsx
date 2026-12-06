import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { invalidateAcademicCache } from "../src/academic_subjects.js";
import { dropSession } from "../src/auth.js";
import { LayoutTemplatePanel } from "../src/layout_template_panel.jsx";
import { RosterDesk } from "../src/roster_desk.jsx";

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

class WideObserver {
  constructor(callback) {
    this.callback = callback;
  }

  observe() {
    this.callback([{ contentRect: { width: 760, height: 900 } }]);
  }

  unobserve() {}

  disconnect() {}
}

let cleanup = () => {};

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: () => null },
    text: async () => JSON.stringify(body),
    json: async () => body,
    blob: async () => new Blob(["%PDF-b21"], { type: "application/pdf" }),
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

function setWindow(width, height) {
  Object.defineProperty(window, "innerWidth", { configurable: true, value: width });
  Object.defineProperty(window, "innerHeight", { configurable: true, value: height });
  window.dispatchEvent(new Event("resize"));
}

function fitWidth(availW, pageWidth, pageHeight, vh, viewportW) {
  const aspect = pageHeight > 0 ? pageWidth / pageHeight : 595 / 842;
  if (viewportW < 1024) return Math.max(240, Math.floor(availW));
  const maxH = Math.max(540, Math.min(960, Math.round(vh * 0.76)));
  return Math.max(240, Math.floor(Math.min(availW, maxH * aspect)));
}

function textBox(node) {
  const size = Number(node.getAttribute("font-size"));
  const text = node.textContent.trim();
  return {
    x: Number(node.getAttribute("x")),
    y: Number(node.getAttribute("y")) - size,
    w: size * [...text].length,
    h: size,
  };
}

function hits(left, right) {
  return left.x < right.x + right.w && left.x + left.w > right.x && left.y < right.y + right.h && left.y + left.h > right.y;
}

async function drag(selector, x0, y0, x1, y1) {
  const node = document.querySelector(selector);
  await act(async () => {
    node.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, clientX: x0, clientY: y0, pointerId: 1 }));
    node.dispatchEvent(new PointerEvent("pointermove", { bubbles: true, clientX: x1, clientY: y1, pointerId: 1 }));
    node.dispatchEvent(new PointerEvent("pointerup", { bubbles: true, clientX: x1, clientY: y1, pointerId: 1 }));
  });
}

describe("batch b21 layout canvas and roster alignment", () => {
  beforeEach(() => {
    dropSession();
    invalidateAcademicCache();
    cleanup = () => {};
    setWindow(1280, 900);
    vi.stubGlobal("ResizeObserver", WideObserver);
    URL.createObjectURL = vi.fn(() => "blob:b21-preview");
    URL.revokeObjectURL = vi.fn();
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    invalidateAcademicCache();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("renders the template studio full width and keeps the sliders outside it", async () => {
    installFetch((path) => {
      if (path === "/api/admin/layout/templates") {
        return jsonResponse(200, { templates: [{ template_id: "builtin-default", name: "系统默认 A4", is_default: true, params: PARAMS }] });
      }
      if (path === "/api/catalog") return jsonResponse(200, { items: [] });
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });
    await renderNode(<LayoutTemplatePanel />);
    await settle(() => document.querySelector(".layout-sliders"));
    const studio = document.querySelector(".layout-studio");
    const sliders = document.querySelector(".layout-sliders");
    expect(studio.className).not.toContain("max-w-6xl");
    expect(studio.className).toContain("lg:grid-cols-2");
    expect(studio.contains(sliders)).toBe(false);
    expect(sliders.parentElement.className).toContain("w-full");
    expect(sliders.className).toContain("grid-cols-1");
    expect(sliders.className).toContain("md:grid-cols-2");
    expect(sliders.className).toContain("xl:grid-cols-3");
  });

  it("sizes the fit canvas past 460px, fills the column, and keeps drag plus the safe label clear", async () => {
    installFetch((path, options) => {
      if (path === "/api/admin/layout/templates") {
        return jsonResponse(200, { templates: [{ template_id: "builtin-default", name: "系统默认 A4", is_default: true, params: PARAMS }] });
      }
      if (path === "/api/catalog") return jsonResponse(200, { items: [] });
      if (path === "/api/admin/layout/preview" && (options.method || "GET") === "POST") {
        return jsonResponse(200, {});
      }
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });
    await renderNode(<LayoutTemplatePanel />);
    await settle(() => {
      const frame = document.querySelector(".layout-canvas-frame");
      return frame && frame.style.width.endsWith("px") && Number.parseFloat(frame.style.width) > 460;
    });
    const fitted = document.querySelector(".layout-canvas-frame");
    const expected = fitWidth(760, PARAMS.page_width, PARAMS.page_height, 900, 1280);
    expect(fitted.getAttribute("data-canvas-mode")).toBe("fit");
    expect(fitted.style.width).toBe(expected + "px");
    expect(Number.parseFloat(fitted.style.height)).toBe(Math.round(expected / (PARAMS.page_width / PARAMS.page_height)));
    expect(document.querySelector(".layout-hud").textContent).not.toContain("整页适配");
    expect(document.querySelector(".layout-hud").textContent).not.toContain("撑满列宽");

    const safeText = [...document.querySelectorAll("text")].find((node) => node.textContent.includes("安全区"));
    const headerText = [...document.querySelectorAll("text")].find((node) => node.textContent.includes("preview 第 1 页"));
    expect(safeText.getAttribute("fill")).toBe("#64748b");
    expect(safeText.getAttribute("font-size")).toBe("11");
    expect(safeText.getAttribute("font-weight")).toBe("500");
    expect(hits(textBox(safeText), textBox(headerText))).toBe(false);
    const safeBox = textBox(safeText);
    for (const mark of document.querySelectorAll("rect.layout-mark")) {
      expect(hits(safeBox, {
        x: Number(mark.getAttribute("x")),
        y: Number(mark.getAttribute("y")),
        w: Number(mark.getAttribute("width")),
        h: Number(mark.getAttribute("height")),
      })).toBe(false);
    }

    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent === "撑满列宽").click();
    });
    const filled = document.querySelector(".layout-canvas-frame");
    expect(filled.getAttribute("data-canvas-mode")).toBe("fill");
    expect(filled.style.width).toBe("760px");
    const paper = document.querySelector('[aria-label="卷面画布"]');
    paper.getBoundingClientRect = () => ({
      width: 760,
      height: 1075,
      x: 0,
      y: 0,
      top: 0,
      left: 0,
      right: 760,
      bottom: 1075,
      toJSON() { return {}; },
    });
    const before = document.querySelector("input[name=template-margin_left]").value;
    await drag("[data-handle=margin-left]", 0, 0, 76, 0);
    expect(document.querySelector("input[name=template-margin_left]").value).toBe("107.5");
    expect(Number(document.querySelector("input[name=template-margin_left]").value)).toBeGreaterThan(Number(before));
    expect(document.querySelector(".layout-hud").textContent).not.toContain("0.0 cm");
  });

  it("drops the grade icon and matches the enrollment date field", async () => {
    installFetch((path) => {
      if (path === "/api/institution/academic") {
        return jsonResponse(200, { role: "admin", student_roster_scope: "school", max_grade_code: 9, enabled_subjects: ["math"] });
      }
      if (path === "/api/students?status=active") {
        return jsonResponse(200, {
          students: [{ student_id: "s-b21", external_id: "A001", name: "在读甲", class_name: "1班", grade_label: "七年级", status: "active", subject_ids: ["math"], enrolled_on: "2026-09-01" }],
        });
      }
      if (path === "/api/students?status=archived") return jsonResponse(200, { students: [] });
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    });
    await renderNode(<RosterDesk />);
    await settle(() => [...document.querySelectorAll("button")].some((item) => item.textContent.trim() === "编辑"));
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === "编辑").click();
    });
    const date = document.querySelector('[aria-label="名册入学日期 s-b21"]').closest("label");
    const grade = document.querySelector('[aria-label="调级蹲级 s-b21"]').closest("label");
    const shape = (label) => ({
      className: label.className,
      svg: label.querySelectorAll("svg").length,
      controls: [...label.children].filter((node) => node.tagName === "INPUT" || node.tagName === "SELECT").length,
      extras: [...label.children].filter((node) => node.tagName !== "INPUT" && node.tagName !== "SELECT").length,
    });
    expect(grade.querySelectorAll("svg")).toHaveLength(0);
    expect(shape(grade)).toEqual(shape(date));
    expect(date.className).toBe("font-label text-label-md");
    expect(grade.firstChild.nodeType).toBe(Node.TEXT_NODE);
    expect(date.firstChild.nodeType).toBe(Node.TEXT_NODE);
    expect(grade.parentElement.className).toContain("items-start");
    const saveRow = document.querySelector('[aria-label="自动升学 s-b21"]').closest("div");
    expect(saveRow.className).toContain("items-center");
    expect([...saveRow.querySelectorAll("button")].some((item) => item.textContent.trim() === "保存修改")).toBe(true);
  });
});
