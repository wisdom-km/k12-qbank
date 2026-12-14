import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { applyBranding, DEFAULT_BRAND } from "../src/branding.js";
import { IssuedCard } from "../src/student_history_page.jsx";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-b3" : null) },
    text: async () => JSON.stringify(body),
  };
}

const session = { role: "teacher", display_name: "teacher-b3", csrf_token: "csrf-b3", user_id: "teacher-b3" };
const brand = { org_name: "合成机构", org_slogan: "合成标语", has_logo: false, logo_url: null, updated_at: "2026-12-05T00:00:00Z" };

function payload(avg) {
  const populated = avg !== null;
  return {
    filters: {
      groups: [
        { key: "全部", label: "全部", student_count: populated ? 3 : 1 },
        { key: "七年级|1班", label: "七年级 1班", student_count: populated ? 2 : 1 },
        { key: "八年级|2班", label: "八年级 2班", student_count: 1 },
      ],
      dates: populated ? ["2026-12-02", "2026-12-01"] : [],
    },
    selected: { group: "全部", issued_on: "" },
    summary: {
      student_total: populated ? 3 : 1,
      active_students: populated ? 3 : 0,
      confirmed_items: populated ? 9 : 0,
      avg_score: avg,
      max_score: populated ? 100 : null,
      min_score: populated ? 25 : null,
      pass_rate: populated ? 66.7 : null,
    },
    distribution: [
      { label: "<60", count: populated ? 1 : 0 },
      { label: "60-70", count: 0 },
      { label: "70-80", count: populated ? 1 : 0 },
      { label: "80-90", count: 0 },
      { label: "90-95", count: 0 },
      { label: "≥95", count: populated ? 1 : 0 },
    ],
    mastery_overview: {
      avg_mastery: populated ? 64.4 : null,
      mastered_pct: populated ? 33.3 : 0,
      basic_pct: 0,
      weak_pct: populated ? 66.7 : 0,
      lesson_count: populated ? 3 : 0,
    },
    lessons: populated ? [
      { group_key: "book-b3|有理数", book_id: "book-b3", lesson_title: "有理数", confirmed_count: 5, correct_count: 3, mastery_rate: 60 },
      { group_key: "book-b3|方程", book_id: "book-b3", lesson_title: "方程", confirmed_count: 3, correct_count: 1, mastery_rate: 33.3 },
      { group_key: "|未归类", book_id: "", lesson_title: "未归类", confirmed_count: 1, correct_count: 1, mastery_rate: 100 },
    ] : [],
    focus_students: populated ? [
      { student_id: "stu-weak", external_id: "ext-weak", name: "合成弱", grade: "七年级", class_name: "1班", confirmed_items: 4, score: 25, top_weak_lesson: "有理数", top_weak_rate: 0 },
      { student_id: "stu-mid", external_id: "ext-mid", name: "合成中", grade: "七年级", class_name: "1班", confirmed_items: 4, score: 75, top_weak_lesson: "方程", top_weak_rate: 0 },
    ] : [],
  };
}

const roomPayload = payload(100);
roomPayload.summary = { ...roomPayload.summary, avg_score: 100, active_students: 1, confirmed_items: 1, max_score: 100, min_score: 100, pass_rate: 100, student_total: 1 };
roomPayload.distribution = roomPayload.distribution.map((row) => ({ ...row, count: row.label === "≥95" ? 1 : 0 }));

let urls = [];
let cleanup = () => {};

function installFetch(mode) {
  urls = [];
  vi.stubGlobal("fetch", vi.fn((path) => {
    const url = String(path);
    urls.push(url);
    if (url === "/api/session") return Promise.resolve(jsonResponse(200, session));
    if (url === "/api/branding") return Promise.resolve(jsonResponse(200, brand));
    if (url.startsWith("/api/practice/analytics/class")) {
      if (mode === "empty") return Promise.resolve(jsonResponse(200, payload(null)));
      if (url.includes("group=")) return Promise.resolve(jsonResponse(200, roomPayload));
      return Promise.resolve(jsonResponse(200, payload(66.7)));
    }
    if (url === "/api/practice/students/summary") {
      return Promise.resolve(jsonResponse(200, { students: [] }));
    }
    return Promise.resolve(jsonResponse(404, { code: "not_found", message: "not_found" }));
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
  for (let i = 0; i < 30; i += 1) {
    if (ready()) return;
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  throw new Error(document.body.textContent);
}

function setSelect(label, value) {
  const select = document.querySelector("[aria-label=" + label + "]");
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set;
  setter.call(select, value);
  select.dispatchEvent(new Event("change", { bubbles: true }));
}

describe("class analytics", () => {
  beforeEach(() => {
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

  it("shows the four scores, six bars, donut, lessons, and a personal link", async () => {
    installFetch("full");
    await renderAt("/analytics");
    await settle(() => document.body.textContent.includes("班级平均完全正确率"));
    const text = document.body.textContent;
    expect(text).toContain("66.7%");
    expect(text).toContain("最高正确率");
    expect(text).toContain("最低正确率");
    expect(text).toContain("达标率 (≥60%)");
    expect(text).toContain("已确认 9 题 · 3 名学生");
    for (const label of ["<60", "60-70", "70-80", "80-90", "90-95", "≥95"]) {
      expect(text).toContain(label);
    }
    const svg = document.querySelector("svg[aria-label^=平均掌握度]");
    expect(svg).toBeTruthy();
    expect(svg.querySelectorAll("circle").length).toBe(3);
    expect(svg.getAttribute("viewBox")).toBe("0 0 120 120");
    expect(text).toContain("有理数");
    expect(text).toContain("60.0%");
    const weakBar = [...document.querySelectorAll("div")].find((node) => node.style && node.style.width === "33.3%");
    expect(weakBar.className).toContain("bg-warning");
    const nav = [...document.querySelectorAll("a")].find((item) => item.textContent.includes("学生学情"));
    expect(nav.getAttribute("href")).toBe("/analytics");
    expect(nav.className).toContain("bg-light-primary");
    const detail = [...document.querySelectorAll("a")].find((item) => item.textContent.includes("个人详情"));
    expect(detail.getAttribute("href")).toBe("/students/stu-weak");
    await act(async () => {
      detail.click();
    });
    await settle(() => document.body.textContent.includes("学生个人视图"));
    expect(document.body.textContent).toContain("还没有可查看的学生");
  });

  it("reloads when the class changes and shows an empty class without NaN", async () => {
    installFetch("full");
    await renderAt("/analytics");
    await settle(() => document.body.textContent.includes("66.7%"));
    await act(async () => {
      setSelect("选择年级班级", "八年级|2班");
    });
    await settle(() => urls.some((url) => url.includes("group=")));
    expect(document.body.textContent).toContain("100.0%");
    cleanup();
    installFetch("empty");
    await renderAt("/analytics");
    await settle(() => document.body.textContent.includes("去题库与组卷"));
    expect(document.body.textContent).toContain("暂无有效数据");
    expect(document.body.textContent).not.toContain("NaN");
    expect(document.body.textContent).toContain("这个范围还没有已确认的作答");
  });

  it("disables handout after the paper is already issued", async () => {
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    await act(async () => {
      root.render(
        <MemoryRouter>
          <IssuedCard paper={{ paper_id: "paper-b3", status: "已发放", item_count: 2, file_id: "file-b3" }} busy={false} onHandout={() => {}} />
        </MemoryRouter>,
      );
    });
    const handed = [...document.querySelectorAll("button")].find((item) => item.textContent.includes("正式发放"));
    expect(handed.disabled).toBe(true);
    await act(async () => {
      root.render(
        <MemoryRouter>
          <IssuedCard paper={{ paper_id: "paper-b3", status: "可打印", item_count: 2, file_id: "file-b3" }} busy={false} onHandout={() => {}} />
        </MemoryRouter>,
      );
    });
    const open = [...document.querySelectorAll("button")].find((item) => item.textContent.includes("正式发放"));
    expect(open.disabled).toBe(false);
    act(() => root.unmount());
    host.remove();
  });
});
