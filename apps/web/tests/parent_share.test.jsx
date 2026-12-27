import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: () => null },
    text: async () => JSON.stringify(body),
  };
}

const abilities = ["concept", "calculation", "reasoning", "presentation", "reading", "application"].map((key, index) => ({
  key,
  label: ["概念基础", "运算准确", "逻辑思维", "解答规范", "读题审题", "综合应用"][index],
  score: 70 + index,
}));

function report() {
  return {
    brand: { org_name: "合成机构", org_slogan: "合成标语", logo_url: null },
    student_label: "学号 ext-a 七年级 1班",
    subject_name: "数学",
    period_label: "2026 秋",
    summary: { confirmed_items: 4, avg_paper_rate: 80, delta: 3 },
    trajectory: [
      { title: "纸卷一", date: "2026-10-01", pct_score: 70, source: "paper" },
      { title: "纸卷二", date: "2026-11-01", pct_score: 80, source: "paper" },
    ],
    abilities,
    review: { strengths: "老师已保存评语甲", weaknesses: "计算较慢", suggestions: "先练因式分解" },
    weak_points: [{ name: "二次函数" }],
    prerequisites: [{ prerequisite_name: "因式分解", hint: "先复习因式分解" }],
  };
}

let mode = "valid";
let cleanup = () => {};

function installFetch() {
  vi.stubGlobal("fetch", vi.fn(async (path, init) => {
    const url = String(path);
    expect(init && init.credentials).toBe("omit");
    expect(url.startsWith("/api/public/shares/")).toBe(true);
    if (url.endsWith("/meta")) {
      if (mode === "expired") return jsonResponse(200, { org_name: "合成机构", org_slogan: "合成标语", logo_url: null, status: "expired", needs_passcode: false });
      return jsonResponse(200, { org_name: "合成机构", org_slogan: "合成标语", logo_url: null, status: "valid", needs_passcode: true });
    }
    const payload = JSON.parse(init.body);
    if (payload.passcode !== "2468") return jsonResponse(400, { code: "passcode_rejected", message: "访问码不正确" });
    return jsonResponse(200, report());
  }));
}

async function renderShare() {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/share/tok-1"]}>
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
  for (let i = 0; i < 40; i += 1) {
    if (ready()) return;
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  throw new Error(document.body.textContent);
}

function setValue(node, value) {
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
  setter.call(node, value);
  node.dispatchEvent(new Event("input", { bubbles: true }));
  node.dispatchEvent(new Event("change", { bubbles: true }));
}

describe("parent share page", () => {
  beforeEach(() => {
    mode = "valid";
    cleanup = () => {};
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("unlocks a read-only report and rejects a wrong code", async () => {
    installFetch();
    await renderShare();
    await settle(() => document.querySelector("input[name=passcode]"));
    expect(document.body.textContent).toContain("家长成长报告查看");
    expect(document.body.textContent).toContain("合成机构");
    expect(document.body.textContent).toContain("合成标语");
    expect(document.body.textContent).not.toContain("题库与组卷");
    expect(fetch.mock.calls.some((call) => String(call[0]).includes("/api/session"))).toBe(false);
    setValue(document.querySelector("input[name=passcode]"), "0000");
    await act(async () => {
      document.querySelector("form").requestSubmit();
    });
    await settle(() => document.body.textContent.includes("访问码不正确"));
    setValue(document.querySelector("input[name=passcode]"), "2468");
    await act(async () => {
      document.querySelector("form").requestSubmit();
    });
    await settle(() => document.body.textContent.includes("老师已保存评语甲"));
    expect(document.body.textContent).toContain("合成机构");
    expect(document.body.textContent).toContain("二次函数");
    expect(document.body.textContent).toContain("由光束科技有限公司提供技术支持 · 本页面仅供家长只读查看");
    expect(document.querySelector("svg[aria-label=阶段测试成绩折线图]")).toBeTruthy();
    expect(document.querySelector("svg[aria-label=学生综合能力六边形雷达图] polygon[fill='rgba(0, 102, 204, 0.16)']")).toBeTruthy();
    expect(document.body.textContent).not.toContain("题库与组卷");
    expect(document.querySelector("input[name=passcode]")).toBeNull();
  });

  it("shows an expired link without a passcode box", async () => {
    mode = "expired";
    installFetch();
    await renderShare();
    await settle(() => document.body.textContent.includes("这份链接已过期"));
    expect(document.querySelector("input[name=passcode]")).toBeNull();
    expect(document.body.textContent).not.toContain("题库与组卷");
  });
});
