import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { applyBranding, DEFAULT_BRAND } from "../src/branding.js";
import { AppRoutes } from "../src/routes.jsx";

const student = {
  role: "student",
  display_name: "stu-m07b",
  user_id: "stu-m07b",
  student_name: "合成学生",
  csrf_token: "csrf-m07b",
  student_id: "student-m07b",
  student_ids: [],
};

const teacher = {
  role: "teacher",
  display_name: "teacher-m07b",
  user_id: "teacher-m07b",
  csrf_token: "csrf-teacher",
  student_ids: [],
};

const admin = {
  role: "admin",
  display_name: "admin-m07b",
  user_id: "admin-m07b",
  csrf_token: "csrf-admin",
  student_ids: [],
};

let cleanup = () => {};
let calls = [];
let releaseChinese = null;

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: () => null },
    text: async () => JSON.stringify(body),
  };
}

function todayBody(subjectId, extra) {
  return {
    subject_id: subjectId,
    assigned_task_count: subjectId === "math" ? 2 : 0,
    pending_correction_count: 1,
    pending_verification_count: 1,
    due_total: 1,
    estimated_minutes: 20,
    remaining_count: 3,
    daily_card_limit: 10,
    cards: extra && extra.cards ? extra.cards : [],
  };
}

function installFetch() {
  calls = [];
  vi.stubGlobal("fetch", vi.fn((path, options) => {
    const url = String(path);
    calls.push({ url, options: options || {} });
    if (url === "/api/branding") {
      return Promise.resolve(jsonResponse(200, { ...DEFAULT_BRAND, org_name: "番茄教育" }));
    }
    if (url === "/api/login") {
      const body = JSON.parse(options.body);
      const row = body.username === "admin-m07b" ? admin : body.username === "teacher-m07b" ? teacher : student;
      return Promise.resolve(jsonResponse(200, row));
    }
    if (url === "/api/logout") return Promise.resolve(jsonResponse(200, {}));
    if (url === "/api/session") return Promise.resolve(jsonResponse(200, heldSession()));
    if (url.indexOf("/api/student/today") >= 0) {
      const subjectId = subjectOf(url);
      if (subjectId === "chinese") {
        return new Promise((resolve) => {
          releaseChinese = () => resolve(jsonResponse(200, todayBody("chinese")));
        });
      }
      return Promise.resolve(jsonResponse(200, todayBody(subjectId, { cards: dueCards(subjectId) })));
    }
    if (url.indexOf("/api/student/knowledge") >= 0) {
      const subjectId = subjectOf(url);
      if (subjectId === "chinese") {
        return new Promise((resolve) => {
          releaseChinese = () => resolve(jsonResponse(200, knowledgeBody("chinese")));
        });
      }
      return Promise.resolve(jsonResponse(200, knowledgeBody(subjectId)));
    }
    if (url.indexOf("/api/student/mistakes") >= 0) return Promise.resolve(jsonResponse(200, mistakesBody(subjectOf(url))));
    if (url.indexOf("/api/student/reports") >= 0 && url.indexOf("/pdf") < 0) {
      return Promise.resolve(jsonResponse(200, reportsBody(subjectOf(url))));
    }
    if (url.indexOf("/feedback") >= 0) return Promise.resolve(feedbackResult(options));
    return Promise.resolve(jsonResponse(200, { items: [], papers: [], students: [], nav_badges: {} }));
  }));
}

let sessionMode = "student";
let feedbackMode = "ok";

function heldSession() {
  if (sessionMode === "teacher") return teacher;
  if (sessionMode === "admin") return admin;
  if (sessionMode === "none") return null;
  return student;
}

function subjectOf(url) {
  const matched = String(url).match(/subject_id=([^&]+)/);
  return matched ? decodeURIComponent(matched[1]) : "";
}

function dueCards(subjectId) {
  if (subjectId !== "math") return [];
  return [{
    record_id: "rec-m07b",
    card_id: "card-m07b",
    source_kind: "teacher_task",
    revision: 4,
  }];
}

function knowledgeBody(subjectId) {
  const name = subjectId === "chinese" ? "语文乙" : "数学甲";
  return {
    subject_id: subjectId,
    points: [{ knowledge_point_id: "kp-" + subjectId, display_name: name }],
    methods: [{ method_id: "md-" + subjectId, display_name: name + "方法" }],
    cards: [{
      card_id: "card-m07b",
      title: name + "卡片",
      sections: [{ heading: "定义", body: "绝对值 $|a|$" }],
    }],
  };
}

function mistakesBody(subjectId) {
  if (subjectId === "chinese") {
    return { subject_id: subjectId, open: false, mistakes: [] };
  }
  return {
    subject_id: subjectId,
    open: true,
    mistakes: [{
      mistake_id: "mis-m07b",
      lifecycle_status: "pending_correction",
      stem: "题干 $|x|$",
      options: ["A. 3", "B. 5"],
      image_file_id: "file-own",
      answer_text: "",
      classmate: "同伴甲不可见",
    }],
  };
}

function reportsBody(subjectId) {
  if (subjectId === "chinese") return { subject_id: subjectId, open: false, reports: [] };
  return {
    subject_id: subjectId,
    open: true,
    reports: [{
      publication_id: "pub-m07b",
      edition_no: 2,
      period_kind: "monthly",
      period_key: "2026-12",
      status: "published",
      snapshot: {
        summary: { confirmed_items: 3 },
        confirmed_mastery: [{ target_name: "绝对值", confirmed_level: "L2" }],
        ability_v2: [{ key: "concept", label: "概念", score: 4 }],
        strengths: "公开评语可见",
        family_advice: "多复习",
        teacher_note: "内部评语不可见",
        internal_observation: "内部观察不可见",
        unconfirmed_inference: "未确认推断不可见",
      },
    }],
  };
}

function feedbackResult(options) {
  const body = JSON.parse(options.body || "{}");
  if (!body.operation_key || body.expected_revision !== 4) {
    return Promise.resolve(jsonResponse(400, { code: "validation_failed", message: "validation_failed" }));
  }
  if (feedbackMode === "conflict") {
    return Promise.resolve(jsonResponse(409, { code: "conflict", message: "conflict" }));
  }
  return Promise.resolve(jsonResponse(200, { record_id: "rec-m07b", revision: 5 }));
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
  for (let i = 0; i < 50; i += 1) {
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
}

function clickText(label) {
  const node = [...document.querySelectorAll("button")].find((item) => item.textContent === label);
  if (!node) throw new Error("missing " + label);
  act(() => node.click());
}

function teacherUrls() {
  return calls.map((row) => row.url).filter((url) => url.startsWith("/api/") && !url.startsWith("/api/student") && url !== "/api/session" && url !== "/api/branding" && url !== "/api/login" && url !== "/api/logout");
}

describe("m07b student portal", () => {
  beforeEach(() => {
    dropSession();
    applyBranding(DEFAULT_BRAND);
    sessionMode = "student";
    feedbackMode = "ok";
    releaseChinese = null;
    window.localStorage.clear();
    window.sessionStorage.clear();
    installFetch();
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("sends a student login to /student", async () => {
    await renderAt("/login");
    await settle(() => document.querySelector("#login-username"));
    await act(async () => {
      setValue(document.querySelector("#login-username"), "stu-m07b");
      setValue(document.querySelector("#login-password"), "Studypass01");
      document.querySelector("form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    });
    await settle(() => document.body.textContent.includes("合成学生，你好"));
    expect([...document.querySelectorAll('nav[aria-label="学生学习"] button')].map((item) => item.textContent)).toEqual(["今天", "错题", "知识", "成长"]);
    expect(document.body.textContent).not.toContain("主导航");
    expect(document.body.textContent).not.toContain("题库与组卷");
  });

  it("sends a student away from teacher and admin routes without teacher calls", async () => {
    await renderAt("/");
    await settle(() => document.body.textContent.includes("合成学生，你好"));
    expect(document.body.textContent).not.toContain("主导航");
    expect(teacherUrls()).toEqual([]);
    cleanup();
    calls = [];
    await renderAt("/admin");
    await settle(() => document.body.textContent.includes("合成学生，你好"));
    expect(document.body.textContent).not.toContain("机构管理中心");
    expect(document.body.textContent).not.toContain("题库与组卷");
    expect(teacherUrls()).toEqual([]);
  });

  it("sends other roles away from /student", async () => {
    sessionMode = "teacher";
    await renderAt("/student");
    await settle(() => document.body.textContent.includes("题库与组卷"));
    expect(document.body.textContent).not.toContain("合成学生，你好");
    expect(document.body.textContent).not.toContain("先在心里想一遍");
    cleanup();
    sessionMode = "admin";
    await renderAt("/student");
    await settle(() => document.body.textContent.includes("机构管理中心"));
    expect(document.body.textContent).not.toContain("先在心里想一遍");
  });

  it("walks the four entries, reveal, feedback, and a 409 refresh", async () => {
    await renderAt("/student");
    await settle(() => document.body.textContent.includes("先复习 1 张卡片"));
    expect(document.body.textContent).toContain("老师发了 2 份纸卷");
    expect(document.body.textContent).not.toContain("绝对值");
    clickText("想好了，看内容");
    await settle(() => document.querySelector(".katex"));
    expect(document.body.textContent).toContain("不算成绩");
    clickText("记得");
    await settle(() => calls.some((row) => row.url.includes("/feedback")));
    const posted = calls.filter((row) => row.url.includes("/feedback")).pop();
    const body = JSON.parse(posted.options.body);
    expect(body.rating).toBe("remembered");
    expect(body.expected_revision).toBe(4);
    expect(body.operation_key).toContain("recall-rec-m07b-");
    feedbackMode = "conflict";
    await settle(() => document.body.textContent.includes("想好了，看内容"));
    clickText("想好了，看内容");
    await settle(() => [...document.querySelectorAll("button")].some((item) => item.textContent === "忘了"));
    clickText("忘了");
    await settle(() => document.body.textContent.includes("这张卡片刚刚更新过，已经换成最新的"));
    clickText("知识");
    await settle(() => document.body.textContent.includes("数学甲"));
    clickText("今天");
    await settle(() => document.body.textContent.includes("去看错题"));
    clickText("去看错题");
    await settle(() => document.body.textContent.includes("先自己订正，答案由老师开放"));
    expect(document.body.textContent).toContain("要订正");
    expect(document.body.textContent).not.toContain("同伴甲不可见");
    clickText("成长");
    await settle(() => document.body.textContent.includes("第 2 版"));
    const link = [...document.querySelectorAll("a")].find((item) => item.getAttribute("href") === "/api/student/reports/pub-m07b/pdf");
    expect(link).toBeTruthy();
    expect(link.textContent).toContain("v2");
    expect(document.body.textContent).toContain("公开评语可见");
    expect(document.body.textContent).toContain("多复习");
    expect(document.body.textContent).not.toContain("内部评语不可见");
    expect(document.body.textContent).not.toContain("内部观察不可见");
    expect(document.body.textContent).not.toContain("未确认推断不可见");
  });

  it("keeps a closed subject quiet and drops the previous subject before the next one arrives", async () => {
    await renderAt("/student?entry=mistakes");
    await settle(() => document.body.textContent.includes("先自己订正，答案由老师开放"));
    expect([...document.querySelectorAll('[aria-label="选项"] li')].map((item) => item.textContent.trim())).toEqual(["A. 3", "B. 5"]);
    expect(document.querySelector('img[alt="我当时的作答照片"]')).toBeNull();
    const look = [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === "看我当时写的");
    await act(async () => look.click());
    expect(document.querySelector('img[alt="我当时的作答照片"]').getAttribute("src")).toBe("/api/student/mistakes/mis-m07b/image");
    const select = document.querySelector("#student-subject");
    const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set;
    await act(async () => {
      setter.call(select, "chinese");
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await settle(() => document.body.textContent.includes("老师还没有开放这一科的错题"));
    expect(document.body.textContent).not.toContain("题干");
    cleanup();
    await renderAt("/student?entry=knowledge");
    await settle(() => document.body.textContent.includes("数学甲"));
    const again = document.querySelector("#student-subject");
    await act(async () => {
      setter.call(again, "chinese");
      again.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await settle(() => !document.body.textContent.includes("数学甲"));
    expect(document.body.textContent).not.toContain("数学甲");
    await act(async () => {
      releaseChinese();
    });
    await settle(() => document.body.textContent.includes("语文乙"));
    expect(document.body.textContent).not.toContain("数学甲");
  });

  it("clears the page and returns to login on logout", async () => {
    await renderAt("/student?entry=growth");
    await settle(() => document.body.textContent.includes("公开评语可见"));
    clickText("我");
    expect(document.querySelector('input[name="new_secret"]')).toBeTruthy();
    clickText("退出登录");
    await settle(() => document.querySelector("#login-username"));
    expect(calls.some((row) => row.url === "/api/logout" && row.options.method === "POST")).toBe(true);
    expect(document.body.textContent).not.toContain("公开评语可见");
    expect(document.body.textContent).not.toContain("stu-m07b");
  });
});
