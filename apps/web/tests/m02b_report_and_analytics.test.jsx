import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { applyBranding, DEFAULT_BRAND } from "../src/branding.js";
import { AbilityRadar } from "../src/report_charts.jsx";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-m02b" : null) },
    text: async () => JSON.stringify(body),
  };
}

const session = { role: "teacher", display_name: "teacher-m02b", csrf_token: "csrf-m02b", user_id: "teacher-m02b" };
const brand = { org_name: "合成机构", org_slogan: "合成标语", has_logo: false, logo_url: null, updated_at: "2026-12-14T00:00:00Z" };

const axes = [
  ["concept", "概念基础", 80, "teacher_rated"],
  ["calculation", "运算准确", null, "insufficient"],
  ["reasoning", "逻辑思维", null, "insufficient"],
  ["presentation", "解答规范", null, "insufficient"],
  ["reading", "读题审题", null, "insufficient"],
  ["application", "综合应用", null, "insufficient"],
];

function dimensions() {
  return axes.map(([key, label, score, evidence]) => ({
    key,
    label,
    score,
    sample_count: score === null ? 0 : 1,
    source: evidence === "teacher_rated" ? "teacher" : "empty",
    evidence_status: evidence,
  }));
}

let cleanup = () => {};

afterEach(() => {
  cleanup();
  cleanup = () => {};
  dropSession();
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
});

describe("m02b report and analytics", () => {
  it("does not draw a six-axis polygon when five dimensions lack evidence", async () => {
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    await act(async () => {
      root.render(<AbilityRadar dimensions={dimensions()} />);
    });
    cleanup = () => {
      act(() => root.unmount());
      host.remove();
    };
    expect(host.textContent).toContain("概念基础");
    expect(host.textContent).toContain("80");
    expect(host.textContent).toContain("证据不足");
    expect(host.querySelector('polygon[fill="rgba(0, 102, 204, 0.16)"]')).toBeNull();
  });

  it("keeps an unfinished paper off the formal score and names the missing evidence", async () => {
    installFetch("report");
    await renderAt("/reports/stu-m02b");
    await settle(() => document.body.textContent.includes("暂无已批完纸卷成绩"));
    const text = document.body.textContent;
    expect(text).toContain("证据不足");
    expect(text).toContain("已批 1/3");
    expect(text).not.toContain("100.0");
    expect(document.querySelector('polygon[fill="rgba(0, 102, 204, 0.16)"]')).toBeNull();
  });

  it("separates class rates and shows no percent when the denominator is empty", async () => {
    installFetch("class");
    await renderAt("/analytics");
    await settle(() => document.body.textContent.includes("总体作答完全正确率"));
    const text = document.body.textContent;
    expect(text).toContain("班级平均完全正确率");
    expect(text).toContain("暂无有效数据");
    expect(text).toContain("未参加");
    expect(text).not.toContain("0.0%");
    expect(text).not.toContain("100.0%");
    const view = document.querySelector("[aria-label=统计视角]");
    expect(view).toBeTruthy();
    expect(view.textContent).toContain("历史当时班级");
    expect(view.textContent).toContain("当前班级");
  });
});

function installFetch(mode) {
  vi.stubGlobal("fetch", vi.fn((path) => {
    const url = String(path);
    if (url === "/api/session") return Promise.resolve(jsonResponse(200, session));
    if (url === "/api/branding") return Promise.resolve(jsonResponse(200, brand));
    if (url.startsWith("/api/institution/academic")) {
      return Promise.resolve(jsonResponse(200, { enabled_subjects: ["math"] }));
    }
    if (url.startsWith("/api/practice/reports/students")) {
      return Promise.resolve(jsonResponse(200, {
        students: [{ student_id: "stu-m02b", external_id: "ext-m02b", name: "走查甲", grade: "七年级", class_name: "1班" }],
      }));
    }
    if (url.startsWith("/api/practice/students/stu-m02b/report")) {
      return Promise.resolve(jsonResponse(200, reportBody()));
    }
    if (url.startsWith("/api/practice/analytics/class")) {
      return Promise.resolve(jsonResponse(200, mode === "class" ? emptyClass() : emptyClass()));
    }
    if (url === "/api/practice/students/summary") {
      return Promise.resolve(jsonResponse(200, { students: [] }));
    }
    return Promise.resolve(jsonResponse(404, { code: "not_found", message: "not_found" }));
  }));
}

function reportBody() {
  return {
    student: { student_id: "stu-m02b", external_id: "ext-m02b", name: "走查甲", grade: "七年级", class_name: "1班", subject_id: "math" },
    subject_id: "math",
    subjects: [{ id: "math", label: "数学" }],
    trajectory: [],
    incomplete_papers: [{ paper_id: "paper-m02b", title: "纸卷", date: "2026-12-14", confirmed_items: 1, total_items: 3, recheck_items: 0, status: "incomplete" }],
    summary: {
      latest_score: null,
      first_score: null,
      delta: null,
      confirmed_items: 1,
      correct_items: 1,
      avg_paper_rate: null,
      full_correct_rate: 100,
      complete_paper_count: 0,
      incomplete_paper_count: 1,
      recheck_paper_count: 0,
      record_count: 0,
      score_note: "完全正确率按全对题除以有效已判题，部分对不折半",
    },
    abilities: { source: "derived", ready_for_radar: false, rated_count: 1, dimensions: dimensions() },
    review: { teacher_rating: null, strengths: "", weaknesses: "", suggestions: "", updated_at: null },
    auto_summary: { strengths: "", weaknesses: "", suggestions: "" },
    scores: [],
    available_terms: [],
    scope: "term",
    term_key: "",
  };
}

function emptyClass() {
  return {
    filters: { groups: [{ key: "全部", label: "全部", student_count: 1 }], dates: [], batches: [] },
    selected: { group: "全部", issued_on: "", batch_id: "", view: "current" },
    summary: {
      student_total: 1,
      active_students: 0,
      confirmed_items: 0,
      avg_score: null,
      class_avg_correct_rate: null,
      overall_correct_rate: null,
      grading_completion_rate: null,
      received_rate: null,
      needs_improvement_rate: null,
      partial_rate: null,
      incorrect_rate: null,
      blank_rate: null,
      participated_students: 0,
      unparticipated_students: 1,
      max_score: null,
      min_score: null,
      pass_rate: null,
      score_note: "完全正确率按全对题除以有效已判题，部分对不折半",
    },
    distribution: [
      { label: "<60", count: 0 },
      { label: "60-70", count: 0 },
      { label: "70-80", count: 0 },
      { label: "80-90", count: 0 },
      { label: "90-95", count: 0 },
      { label: "≥95", count: 0 },
    ],
    mastery_overview: { avg_mastery: null, mastered_pct: null, basic_pct: null, weak_pct: null, lesson_count: 0 },
    lessons: [],
    focus_students: [],
  };
}

async function renderAt(path) {
  dropSession();
  applyBranding(DEFAULT_BRAND);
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
      await new Promise((resolve) => setTimeout(resolve, 15));
    });
  }
  throw new Error(document.body.textContent);
}
