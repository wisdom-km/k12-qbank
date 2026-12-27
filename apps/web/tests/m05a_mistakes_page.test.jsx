import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { MistakesPage } from "../src/mistakes_page.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: () => "req-m05a" },
    text: async () => JSON.stringify(body),
  };
}

const students = {
  students: [
    { student_id: "student-m05a", name: "甲", class_name: "c1", grade: "g7", subject_id: "math" },
  ],
};

const detail = {
  mistake_id: "m-1",
  student_id: "student-m05a",
  subject_id: "math",
  first_verdict: "incorrect",
  lifecycle_status: "pending_correction",
  cause_category: "unattributed",
  attributed_point_id: "",
  attributed_method_id: "",
  teacher_analysis: "",
  ai_explanation: "模型只解释，不改教师结论",
  repeat_error_count: 2,
  previous_mastery_status: "mastered",
  stem: "比较 -3 与 -1",
  answer_text: "-3 < -1",
  question_type: "fill",
  point_ids: ["kp-1"],
  method_ids: ["method-1"],
  page_no: 1,
  photo_available: true,
  correction_paper_id: "",
  verification_paper_id: "",
  candidates: [{ question_version_id: "q-new", stem: "另一道新题", question_type: "fill" }],
  events: [
    { event_id: "e2", event_type: "correction_confirmed", from_status: "pending_correction", to_status: "corrected", occurred_at: "2026-12-15T02:00:00Z" },
    { event_id: "e1", event_type: "mistake_recorded", from_status: "", to_status: "pending_correction", occurred_at: "2026-12-15T01:00:00Z" },
  ],
};

const list = {
  items: [detail],
  total: 1,
  summary: {
    total_mistakes: 1,
    pending_correction: 1,
    corrected: 0,
    pending_verification: 0,
    mastered: 0,
    needs_consolidation: 0,
    interval_review: 0,
    reopened: 0,
    correction_rate: 0,
    verified_mastery_rate: 0,
  },
  facets: { question_types: ["fill"], point_ids: ["kp-1"], method_ids: ["method-1"], statuses: ["pending_correction"], cause_categories: ["unattributed"] },
};

const empty = {
  items: [],
  total: 0,
  summary: {
    total_mistakes: 0,
    pending_correction: 0,
    corrected: 0,
    pending_verification: 0,
    mastered: 0,
    needs_consolidation: 0,
    reopened: 0,
    interval_review: 0,
    correction_rate: null,
    verified_mastery_rate: null,
  },
  facets: { question_types: [], point_ids: [], method_ids: [], statuses: [], cause_categories: [] },
};

let calls = [];
let cleanup = () => {};

function install(handler) {
  calls = [];
  vi.stubGlobal("fetch", vi.fn(async (path, options) => {
    calls.push({ path: String(path), method: String((options && options.method) || "GET"), body: options && options.body ? String(options.body) : "" });
    return handler(String(path), options || {});
  }));
}

async function renderPage() {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(
      <MemoryRouter>
        <MistakesPage />
      </MemoryRouter>,
    );
  });
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
}

function setControl(element, value) {
  const prototype = Object.getPrototypeOf(element);
  const setter = Object.getOwnPropertyDescriptor(prototype, "value").set;
  setter.call(element, value);
  element.dispatchEvent(new Event("input", { bubbles: true }));
  element.dispatchEvent(new Event("change", { bubbles: true }));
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

function liveList(path, options) {
  const method = String((options && options.method) || "GET");
  if (path.startsWith("/api/practice/students/summary")) return jsonResponse(200, students);
  if (path.includes("/analysis")) {
    return jsonResponse(200, { ...detail, cause_category: "concept", teacher_analysis: "概念没分清", ai_explanation: detail.ai_explanation });
  }
  if (path.includes("/issue-correction")) {
    return jsonResponse(200, { paper_id: "paper-corr", paper_title: "原题订正", source_paper_id: "paper-src", question_version_id: "q-src", mistake: { ...detail, correction_paper_id: "paper-corr" } });
  }
  if (path.includes("/issue-verification")) {
    return jsonResponse(200, { paper_id: "paper-ver", paper_title: "独立验证", question_version_id: "q-new", mistake: { ...detail, lifecycle_status: "pending_verification", verification_paper_id: "paper-ver" } });
  }
  if (path.includes("/mastery")) {
    return jsonResponse(409, { code: "independent_verification_required", message: "还不能确认掌握。请先用一道不同的新题完成独立验证，并由教师确认为正确。原题重做不算独立验证。" });
  }
  if (path.startsWith("/api/practice/mistakes/m-1")) return jsonResponse(200, detail);
  if (path.startsWith("/api/practice/mistakes")) return jsonResponse(200, list);
  return jsonResponse(404, { message: "missing " + method });
}

describe("m05a mistake center", () => {
  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("filters, shows a zero numerator, and keeps the timeline", async () => {
    install(liveList);
    await renderPage();
    await settle(() => document.body.textContent.includes("比较 -3 与 -1") && document.body.textContent.includes("建立错题"));
    expect(document.body.textContent).toContain("错");
    expect(document.body.textContent).toContain("待订正");
    expect(document.body.textContent).toContain("前次掌握结论仍保留");
    expect(document.body.textContent).toContain("复错 2 次");
    expect(document.body.textContent).toContain("订正判对");
    expect(document.body.textContent).toContain("模型只解释，不改教师结论");
    expect(document.body.textContent).toContain("0%");
    expect(document.body.textContent).toContain("原题重做不算独立验证");
    expect(document.querySelector('[aria-label="题型"]')).toBeNull();
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent === "更多筛选").click();
    });
    const type = document.querySelector('[aria-label="题型"]');
    await act(async () => {
      type.value = "fill";
      type.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await settle(() => calls.some((row) => row.path.includes("question_type=fill")));
  });

  it("shows 暂无有效数据 when the denominator is zero", async () => {
    install((path) => {
      if (path.startsWith("/api/practice/students/summary")) return jsonResponse(200, students);
      if (path.startsWith("/api/practice/mistakes/")) return jsonResponse(404, { message: "not_found" });
      return jsonResponse(200, empty);
    });
    await renderPage();
    await settle(() => document.body.textContent.includes("暂无有效数据"));
    expect(document.body.textContent).not.toContain("0%");
    expect(document.body.textContent).not.toContain("100%");
  });

  it("saves analysis, issues both papers, and shows the mastery refusal", async () => {
    install(liveList);
    await renderPage();
    await settle(() => document.body.textContent.includes("归因已保存"));
    const analysis = document.querySelector('[aria-label="教师分析"]');
    await act(async () => {
      document.querySelector('[data-cause="concept"]').click();
    });
    await act(async () => {
      setControl(analysis, "概念没分清");
    });
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent === "保存归因").click();
    });
    await settle(() => calls.some((row) => row.path.includes("/analysis") && row.body.includes("概念没分清") && row.body.includes("concept")));
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent === "发放原题订正卷").click();
    });
    await settle(() => calls.some((row) => row.path.includes("/issue-correction")));
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent === "发放独立验证卷").click();
    });
    await settle(() => calls.some((row) => row.path.includes("/issue-verification") && row.body.includes("q-new")));
    await act(async () => {
      [...document.querySelectorAll("button")].find((item) => item.textContent === "确认掌握").click();
    });
    await settle(() => document.body.textContent.includes("还不能确认掌握"));
    expect(document.body.textContent).toContain("原题重做不算独立验证");
  });

  it("leads with one next step for each state of a mistake", async () => {
    const show = async (patch) => {
      cleanup();
      const row = { ...detail, ...patch };
      install((path) => {
        if (path.startsWith("/api/practice/students/summary")) return jsonResponse(200, students);
        if (path.startsWith("/api/practice/mistakes/")) return jsonResponse(200, row);
        return jsonResponse(200, { ...list, items: [row] });
      });
      await renderPage();
      await settle(() => document.querySelector('[aria-label="下一步"]'));
      const main = [...document.querySelectorAll('[aria-label="下一步"] button')].filter((item) => !item.closest("details"));
      return main.map((item) => item.textContent);
    };
    expect(await show({ lifecycle_status: "pending_correction" })).toEqual(["发放原题订正卷"]);
    expect(await show({ lifecycle_status: "pending_correction", correction_paper_id: "paper-c" })).toEqual([]);
    expect(await show({
      lifecycle_status: "pending_correction",
      correction_paper_id: "paper-c",
      events: [
        { event_id: "e3", event_type: "repeat_error", to_status: "pending_correction", occurred_at: "2026-12-17T00:00:00Z" },
        { event_id: "e2", event_type: "correction_issued", to_status: "pending_correction", occurred_at: "2026-12-16T00:00:00Z" },
      ],
    })).toEqual(["发放原题订正卷"]);
    expect(await show({ lifecycle_status: "corrected" })).toEqual(["发放独立验证卷"]);
    expect(await show({ lifecycle_status: "pending_verification", verification_paper_id: "paper-v" })).toEqual([]);
    expect(await show({ lifecycle_status: "pending_verification", verification_confirmed_at: "2026-12-20T00:00:00Z" })).toEqual(["确认掌握"]);
  });
});
