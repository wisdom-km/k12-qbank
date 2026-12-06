import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { applyBranding, DEFAULT_BRAND } from "../src/branding.js";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-b4" : null) },
    text: async () => JSON.stringify(body),
  };
}

const session = { role: "teacher", display_name: "teacher-b4", csrf_token: "csrf-b4", user_id: "teacher-b4" };
const brand = { org_name: "合成机构", org_slogan: "合成标语", has_logo: false, logo_url: null, updated_at: "2026-12-05T00:00:00Z" };
const subjects = [
  ["math", "数学"],
  ["chinese", "语文"],
  ["english", "英语"],
  ["physics", "物理"],
  ["chemistry", "化学"],
  ["biology", "生物"],
  ["geography", "地理"],
];
const abilityKeys = ["concept", "calculation", "reasoning", "presentation", "reading", "application"];
const abilityLabels = ["概念基础", "运算准确", "逻辑思维", "解答规范", "读题审题", "综合应用"];

const bag = {
  math: { scores: [], review: null },
  chinese: { scores: [], review: null },
};

function dimensions(review) {
  return abilityKeys.map((key, index) => ({
    key,
    label: abilityLabels[index],
    score: review && review.ability_scores[key] !== undefined ? review.ability_scores[key] : null,
  }));
}

function reportBody(subject, studentId) {
  const mine = studentId === "stu-a";
  const slot = mine ? bag[subject] || { scores: [], review: null } : { scores: [], review: null };
  const person = studentId === "stu-b"
    ? { student_id: "stu-b", external_id: "ext-b", name: "合成乙", grade: "八年级", class_name: "2班" }
    : { student_id: "stu-a", external_id: "ext-a", name: "合成甲", grade: "七年级", class_name: "1班" };
  const trajectory = slot.scores.map((row) => ({ ...row, date: row.taken_on, id: row.score_id }));
  const latest = trajectory.length ? trajectory[trajectory.length - 1].pct_score : null;
  const first = trajectory.length ? trajectory[0].pct_score : null;
  return {
    student: { ...person, subject_id: subject },
    subject_id: subject,
    subjects: subjects.map(([id, label]) => ({ id, label })),
    trajectory,
    summary: {
      latest_score: latest,
      first_score: first,
      delta: trajectory.length >= 2 ? Number((latest - first).toFixed(1)) : null,
      confirmed_items: 0,
      avg_paper_rate: null,
      record_count: trajectory.length,
    },
    abilities: {
      source: slot.review ? "teacher" : "empty",
      dimensions: dimensions(slot.review),
    },
    review: slot.review
      ? {
          teacher_rating: slot.review.teacher_rating,
          strengths: slot.review.strengths,
          weaknesses: slot.review.weaknesses,
          suggestions: slot.review.suggestions,
          updated_at: "2026-12-05T00:00:00Z",
        }
      : { teacher_rating: null, strengths: "", weaknesses: "", suggestions: "", updated_at: null },
    auto_summary: { strengths: "已确认 0 题。", weaknesses: "", suggestions: "" },
    scores: slot.scores,
  };
}

function studentRows(subject) {
  const slot = bag[subject] || { scores: [], review: null };
  const latest = slot.scores.length ? slot.scores[slot.scores.length - 1].pct_score : null;
  const first = slot.scores.length ? slot.scores[0].pct_score : null;
  return {
    subject_id: subject,
    students: [
      {
        student_id: "stu-a",
        external_id: "ext-a",
        name: "合成甲",
        grade: "七年级",
        class_name: "1班",
        latest_score: latest,
        delta: slot.scores.length >= 2 ? Number((latest - first).toFixed(1)) : null,
        teacher_rating: slot.review ? slot.review.teacher_rating : null,
        record_count: slot.scores.length,
      },
      {
        student_id: "stu-b",
        external_id: "ext-b",
        name: "合成乙",
        grade: "八年级",
        class_name: "2班",
        latest_score: null,
        delta: null,
        teacher_rating: null,
        record_count: 0,
      },
    ],
  };
}

let cleanup = () => {};

function installFetch() {
  vi.stubGlobal("fetch", vi.fn(async (path, init) => {
    const url = String(path);
    const method = String((init && init.method) || "GET").toUpperCase();
    if (url === "/api/session") return jsonResponse(200, session);
    if (url === "/api/branding") return jsonResponse(200, brand);
    const subject = new URL(url, "http://local").searchParams.get("subject_id") || "math";
    const studentMatch = url.match(/\/api\/practice\/students\/([^/]+)\//);
    const studentId = studentMatch ? decodeURIComponent(studentMatch[1]) : "";
    if (url.startsWith("/api/practice/reports/students")) return jsonResponse(200, studentRows(subject));
    if (url.includes("/report?") && method === "GET") return jsonResponse(200, reportBody(subject, studentId));
    if (url.includes("/exam-scores") && method === "POST") {
      const payload = JSON.parse(init.body);
      const row = {
        score_id: "score-" + bag[payload.subject_id].scores.length,
        title: payload.title,
        source: payload.source,
        score: payload.score,
        max_score: payload.max_score,
        pct_score: Number(((payload.score / payload.max_score) * 100).toFixed(1)),
        taken_on: payload.taken_on,
      };
      bag[payload.subject_id].scores.push(row);
      return jsonResponse(200, row);
    }
    if (url.includes("/report-review") && method === "PUT") {
      const payload = JSON.parse(init.body);
      bag[payload.subject_id].review = payload;
      return jsonResponse(200, { review: payload, abilities: { source: "teacher", dimensions: dimensions(payload) } });
    }
    return jsonResponse(404, { code: "not_found", message: "not_found" });
  }));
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
  node.dispatchEvent(new Event("input", { bubbles: true }));
  node.dispatchEvent(new Event("change", { bubbles: true }));
}

function clickText(text) {
  const node = [...document.querySelectorAll("button, a")].find((item) => item.textContent.trim() === text);
  if (!node) throw new Error("missing " + text);
  node.click();
}

describe("learning report", () => {
  beforeEach(() => {
    bag.math = { scores: [], review: null };
    bag.chinese = { scores: [], review: null };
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

  it("switches subjects, filters students, draws a line, and saves a radar", async () => {
    installFetch();
    await renderAt("/reports");
    await settle(() => document.body.textContent.includes("ext-a · 合成甲"));
    expect(document.body.textContent).toContain("暂未录入该学科成绩，点击上方『录入阶段/学校成绩』即可生成趋势图");
    expect(document.body.textContent).not.toContain("NaN");
    const blueLegend = [...document.querySelectorAll("span")].find((node) => node.textContent.includes("机构测试 / 纸卷"));
    const greenLegend = [...document.querySelectorAll("span")].find((node) => node.textContent.includes("学校统考录入"));
    expect(blueLegend.className).toContain("bg-light-on-primary-container");
    expect(blueLegend.className).toContain("text-light-primary");
    expect(blueLegend.querySelector("span").className).toContain("bg-light-primary");
    expect(greenLegend.className).toContain("bg-success-container");
    expect(greenLegend.className).toContain("text-on-success-container");
    expect(greenLegend.querySelector("span").className).toContain("bg-success");
    const editButton = [...document.querySelectorAll("button")].find((node) => node.textContent.trim() === "编辑评价");
    expect(editButton.className).not.toContain("w-full");
    expect(editButton.className).toContain("whitespace-nowrap");
    expect(editButton.parentElement.className).toContain("flex-nowrap");
    expect(editButton.parentElement.parentElement.className).toContain("xl:flex-nowrap");
    const nav = [...document.querySelectorAll("a")].find((item) => item.textContent.includes("学习报告"));
    expect(nav.getAttribute("href")).toBe("/reports");
    expect(nav.className).toContain("bg-light-primary");
    for (const label of ["数学", "语文", "英语", "物理", "化学", "生物", "地理"]) {
      expect(document.body.textContent).toContain(label);
    }
    const pdf = [...document.querySelectorAll("button")].find((item) => item.textContent.includes("导出 PDF 详细报告"));
    expect(pdf).toBeTruthy();
    await act(async () => {
      pdf.click();
    });
    const nameBox = document.querySelector("input[name=include-name]");
    expect(nameBox).toBeTruthy();
    expect(nameBox.checked).toBe(false);
    await act(async () => {
      clickText("取消");
    });
    expect(document.querySelector("input[name=include-name]")).toBeNull();

    await act(async () => {
      clickText("语文");
    });
    await settle(() => document.body.textContent.includes("语文 · 阶段测试成绩趋势折线图"));
    await act(async () => {
      clickText("数学");
    });
    await settle(() => document.body.textContent.includes("数学 · 阶段测试成绩趋势折线图"));

    const list = document.querySelector("[aria-label=授权学生列表]");
    setValue(list.querySelector("input"), "合成乙");
    await settle(() => !list.textContent.includes("合成甲"));
    expect(list.textContent).toContain("合成乙");
    await act(async () => {
      [...list.querySelectorAll("button")].find((item) => item.textContent.includes("合成乙")).click();
    });
    await settle(() => document.body.textContent.includes("ext-b · 合成乙"));
    setValue(list.querySelector("input"), "");
    await act(async () => {
      [...list.querySelectorAll("button")].find((item) => item.textContent.includes("合成甲")).click();
    });
    await settle(() => document.body.textContent.includes("ext-a · 合成甲"));

    await act(async () => {
      clickText("录入阶段/学校成绩");
    });
    expect(document.querySelector("input[name=exam-title]")).toBeTruthy();
    await act(async () => {
      clickText("取消");
    });
    expect(document.querySelector("input[name=exam-title]")).toBeNull();
    await act(async () => {
      clickText("录入阶段/学校成绩");
    });
    setValue(document.querySelector("input[name=exam-title]"), "机构阶段测");
    setValue(document.querySelector("input[name=exam-score]"), "60");
    setValue(document.querySelector("input[name=exam-date]"), "2026-11-01");
    await act(async () => {
      clickText("保存成绩");
    });
    await settle(() => document.body.textContent.includes("机构阶段测"));
    await act(async () => {
      clickText("录入阶段/学校成绩");
    });
    setValue(document.querySelector("select[name=exam-source]"), "school");
    setValue(document.querySelector("input[name=exam-title]"), "学校统考");
    setValue(document.querySelector("input[name=exam-score]"), "80");
    setValue(document.querySelector("input[name=exam-date]"), "2026-12-01");
    await act(async () => {
      clickText("保存成绩");
    });
    await settle(() => document.querySelector("polyline"));
    const chart = document.querySelector("svg[aria-label=阶段测试成绩折线图]");
    const fills = [...chart.querySelectorAll("circle")].map((node) => node.getAttribute("fill"));
    expect(fills).toContain("#004E9F");
    expect(fills).toContain("#1A7F37");
    expect(document.body.textContent).toContain("较首次 +20.0");
    expect(document.body.textContent).toContain("学校统考");

    await act(async () => {
      clickText("编辑评价");
    });
    const reviewForm = document.querySelector("input[name=review-rating]").closest("form");
    expect([...reviewForm.querySelectorAll("button")].map((node) => node.textContent.trim())).toEqual(["保存评价", "一键填入数据摘要", "取消"]);
    await act(async () => {
      clickText("取消");
    });
    expect(document.querySelector("input[name=review-rating]")).toBeNull();
    await act(async () => {
      clickText("编辑评价");
    });
    setValue(document.querySelector("input[name=review-rating]"), "78");
    const marks = { concept: "80", calculation: "90", reasoning: "40", presentation: "70", reading: "75", application: "66" };
    for (const [key, value] of Object.entries(marks)) setValue(document.querySelector("input[name=ability-" + key + "]"), value);
    setValue(document.querySelector("input[name=review-strengths]"), "计算稳定");
    setValue(document.querySelector("input[name=review-weaknesses]"), "推理跳步");
    setValue(document.querySelector("input[name=review-suggestions]"), "先写条件");
    await act(async () => {
      clickText("保存评价");
    });
    await settle(() => document.querySelector("svg[aria-label=学生综合能力六边形雷达图] polygon[stroke='#004E9F']"));
    const radar = document.querySelector("svg[aria-label=学生综合能力六边形雷达图]");
    expect([...radar.querySelectorAll("circle")].some((node) => node.getAttribute("fill") === "#BA1A1A")).toBe(true);
    expect(radar.textContent).toContain("逻辑思维 40");
    expect([...radar.querySelectorAll("text")].every((node) => Number(node.getAttribute("font-size")) >= 12)).toBe(true);
    expect(document.body.textContent).toContain("老师综合评分：78 / 100");
    expect(document.body.textContent).toContain("计算稳定");
  });
});
