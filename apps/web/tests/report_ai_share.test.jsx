import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { applyBranding, DEFAULT_BRAND } from "../src/branding.js";
import { AppRoutes } from "../src/routes.jsx";

const GUIDE = "请机构管理员在『管理后台 → 共享 AI 接口』中启用并配置『学情分析与报告文本』槽位";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-b10" : null) },
    text: async () => JSON.stringify(body),
  };
}

const session = { role: "teacher", display_name: "teacher-b10", csrf_token: "csrf-b10", user_id: "teacher-b10" };
const subjects = [["math", "数学"], ["chinese", "语文"]];
let slotState = "ready";
let shares = [];
let reviewPuts = 0;

function reportBody() {
  return {
    student: { student_id: "stu-a", external_id: "ext-a", name: "合成甲", grade: "七年级", class_name: "1班" },
    subject_id: "math",
    subjects: subjects.map(([id, label]) => ({ id, label })),
    trajectory: [],
    summary: { latest_score: null, first_score: null, delta: null, confirmed_items: 3, avg_paper_rate: 80, record_count: 0 },
    abilities: { source: "empty", dimensions: [] },
    review: { teacher_rating: null, strengths: "", weaknesses: "", suggestions: "", updated_at: null },
    auto_summary: { strengths: "已确认 3 题。", weaknesses: "", suggestions: "" },
    scores: [],
  };
}

function installFetch() {
  vi.stubGlobal("fetch", vi.fn(async (path, init) => {
    const url = String(path);
    const method = String((init && init.method) || "GET").toUpperCase();
    if (url === "/api/session") return jsonResponse(200, session);
    if (url === "/api/branding") return jsonResponse(200, { org_name: "合成机构", org_slogan: "合成标语", has_logo: false, logo_url: null });
    if (url.startsWith("/api/practice/reports/students")) {
      return jsonResponse(200, {
        subject_id: "math",
        students: [{ student_id: "stu-a", external_id: "ext-a", name: "合成甲", grade: "七年级", class_name: "1班", latest_score: null, delta: null, teacher_rating: null, record_count: 0 }],
      });
    }
    if (url.includes("/report/ai-draft") && method === "POST") {
      if (slotState === "missing") return jsonResponse(409, { code: "text_slot_unconfigured", message: GUIDE });
      return jsonResponse(200, {
        strengths: "优势草稿",
        weaknesses: "薄弱草稿",
        suggestions: "建议草稿",
        suggested_abilities: { concept: 66 },
        model_name: "local-template",
        source: "mock",
      });
    }
    if (url.includes("/report/shares") && method === "GET") return jsonResponse(200, { shares });
    if (url.includes("/report/shares") && method === "POST") {
      const created = { share_id: "share-new", share_url: "/share/tok-new", passcode: "2468", expires_at: "2026-12-13T00:00:00Z", include_name: false, scope: "term", term_key: "" };
      shares = [{ share_id: "share-new", scope: "term", term_key: "", include_name: false, created_at: "2026-12-06T00:00:00Z", expires_at: created.expires_at, revoked_at: null, view_count: 0, status: "有效" }, ...shares];
      return jsonResponse(200, created);
    }
    if (url.includes("/revoke") && method === "POST") {
      shares = shares.map((row) => (url.includes(row.share_id) ? { ...row, revoked_at: "2026-12-06T01:00:00Z", status: "已撤销" } : row));
      return jsonResponse(200, { revoked: true });
    }
    if (url.includes("/report?") && method === "GET") return jsonResponse(200, reportBody());
    if (url.includes("/report-review") && method === "PUT") {
      reviewPuts += 1;
      return jsonResponse(200, { review: JSON.parse(init.body), abilities: { source: "teacher", dimensions: [] } });
    }
    return jsonResponse(404, { code: "not_found", message: "not_found" });
  }));
}

let cleanup = () => {};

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
  for (let i = 0; i < 40; i += 1) {
    if (ready()) return;
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  throw new Error(document.body.textContent);
}

function clickText(text) {
  const node = [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === text);
  if (!node) throw new Error("missing " + text);
  node.click();
}

describe("report draft and parent share drawer", () => {
  beforeEach(() => {
    slotState = "ready";
    shares = [{ share_id: "share-old", scope: "term", term_key: "2026-fall", include_name: false, created_at: "2026-12-01T00:00:00Z", expires_at: "2026-12-08T00:00:00Z", revoked_at: null, view_count: 2, status: "有效" }];
    reviewPuts = 0;
    dropSession();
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

  it("fills the editor from a draft and saves only when the teacher clicks", async () => {
    installFetch();
    await renderAt("/reports");
    await settle(() => [...document.querySelectorAll("button")].some((item) => item.textContent.includes("AI 生成评语草稿")));
    expect(reviewPuts).toBe(0);
    await act(async () => {
      clickText("AI 生成评语草稿");
    });
    await settle(() => document.body.textContent.includes("以上为 AI 草稿，请老师审阅修改后点击保存才正式生效"));
    expect(document.querySelector("textarea[name=review-strengths]").value).toBe("优势草稿");
    expect(document.querySelector("textarea[name=review-weaknesses]").value).toBe("薄弱草稿");
    expect(document.querySelector("textarea[name=review-suggestions]").value).toBe("建议草稿");
    expect(reviewPuts).toBe(0);
    await act(async () => {
      clickText("采用参考六维分");
    });
    expect(document.querySelector("input[name=ability-concept]").value).toBe("66");
    await act(async () => {
      clickText("保存评价");
    });
    await settle(() => reviewPuts === 1);
    expect(document.body.textContent).not.toContain("以上为 AI 草稿，请老师审阅修改后点击保存才正式生效");
  });

  it("shows the slot guidance when the text slot is not configured", async () => {
    slotState = "missing";
    installFetch();
    await renderAt("/reports");
    await settle(() => [...document.querySelectorAll("button")].some((item) => item.textContent.includes("AI 生成评语草稿")));
    await act(async () => {
      clickText("AI 生成评语草稿");
    });
    await settle(() => document.querySelector("[role=alert]"));
    expect(document.querySelector("[role=alert]").textContent).toContain(GUIDE);
    expect(reviewPuts).toBe(0);
    expect(document.querySelector("textarea[name=review-strengths]")).toBeNull();
  });

  it("shows a parent link once and can revoke an existing share", async () => {
    installFetch();
    await renderAt("/reports");
    await settle(() => [...document.querySelectorAll("button")].some((item) => item.textContent.includes("分享给家长")));
    await act(async () => {
      clickText("分享给家长");
    });
    await settle(() => document.body.textContent.includes("查看 2 次"));
    expect(document.querySelector("input[name=share-include-name]").checked).toBe(false);
    expect(document.body.textContent).toContain("有效");
    await act(async () => {
      clickText("生成分享链接");
    });
    await settle(() => document.body.textContent.includes("2468"));
    const script = document.querySelector("textarea[aria-label=家长查看话术]");
    expect(script.value).toContain("/share/tok-new");
    expect(script.value).toContain("2468");
    expect(script.value).not.toContain("合成甲");
    expect(script.value).not.toContain("ext-a");
    await act(async () => {
      clickText("关闭");
    });
    expect(document.querySelector("[role=dialog]")).toBeNull();
    await act(async () => {
      clickText("分享给家长");
    });
    await settle(() => document.body.textContent.includes("访问码已隐藏，关闭后不再明文显示"));
    expect(document.body.textContent).not.toContain("2468");
    await act(async () => {
      clickText("撤销");
    });
    await settle(() => document.body.textContent.includes("已撤销"));
  });
});
