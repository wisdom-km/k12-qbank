import { act } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { GradePage } from "../src/grade_page.jsx";
import { IntakePanel } from "../src/intake_panel.jsx";
import { LearningReportPage } from "../src/learning_report_page.jsx";
import { formatMathText } from "../src/math_text.js";
import { LoginPage } from "../src/login_page.jsx";
import { MistakesPage } from "../src/mistakes_page.jsx";
import { createPaperActions } from "../src/paper_loop.js";
import { TeachingPage } from "../src/teaching_page.jsx";
import { TodayPage } from "../src/today_page.jsx";

let cleanup = () => {};

afterEach(() => {
  cleanup();
  cleanup = () => {};
  dropSession();
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
});

function json(status, body) {
  return { ok: status < 300, status, headers: { get: () => "" }, json: async () => body, text: async () => JSON.stringify(body) };
}

async function render(node) {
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
  return host;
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

function button(text) {
  const found = [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === text);
  if (!found) throw new Error("missing " + text);
  return found;
}

async function click(node) {
  await act(async () => {
    node.click();
  });
}

async function type(node, value) {
  const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(node), "value").set;
  await act(async () => {
    setter.call(node, value);
    node.dispatchEvent(new Event(node.tagName === "SELECT" ? "change" : "input", { bubbles: true }));
  });
}

describe("math text", () => {
  it("keeps the value readable when a fraction has a whole part, a sum, or a letter after it", () => {
    expect(formatMathText("$2\\frac{1}{3}$")).toBe("2 1/3");
    expect(formatMathText("$\\frac{a+b}{2}$")).toBe("(a+b)/2");
    expect(formatMathText("$-\\frac{x-1}{3}$")).toBe("-(x-1)/3");
    expect(formatMathText("$\\left(-2\\right)$")).toBe("(-2)");
    expect(formatMathText("$x^{a+b}c$")).toBe("x^(a+b)c");
    expect(formatMathText("$a\\le b$")).toBe("a≤ b");
  });
});

describe("mistake center", () => {
  it("offers no write while the next row is still loading", async () => {
    const row = (id, stem) => ({ mistake_id: id, student_id: "s-" + id, subject_id: "math", stem, first_verdict: "incorrect", lifecycle_status: "pending_correction", candidates: [], events: [], point_ids: [], method_ids: [] });
    const writes = [];
    let release;
    vi.stubGlobal("fetch", vi.fn(async (path, options) => {
      const url = String(path);
      if (options && options.method && options.method !== "GET") writes.push(url);
      if (url.endsWith("/mistakes/m-2")) await new Promise((resolve) => { release = resolve; });
      if (url.endsWith("/mistakes/m-1")) return json(200, row("m-1", "第一题"));
      if (url.endsWith("/mistakes/m-2")) return json(200, row("m-2", "第二题"));
      if (url.includes("/mistakes")) return json(200, { items: [row("m-1", "第一题"), row("m-2", "第二题")], total: 2, summary: null, facets: {} });
      if (url.includes("/students/summary")) return json(200, { students: [{ student_id: "s-m-1", name: "合成甲", external_id: "01" }] });
      return json(404, { code: "not_found", message: "not_found" });
    }));
    await render(<MemoryRouter><MistakesPage /></MemoryRouter>);
    await settle(() => document.querySelector('[aria-label="错题详情"]'));
    expect(document.querySelector('[aria-label="错题列表"]').textContent).toContain("01 · 合成甲");
    await click([...document.querySelectorAll('[aria-label="错题列表"] button')].find((item) => item.textContent.includes("第二题")));
    expect(document.querySelector('[aria-label="错题详情"]')).toBeNull();
    expect(writes).toEqual([]);
    await act(async () => release());
    await settle(() => document.querySelector('[aria-label="错题详情"]'));
    expect(document.querySelector('[aria-label="错题详情"]').textContent).toContain("第二题");
  });
});

describe("learning report", () => {
  function Jump() {
    const navigate = useNavigate();
    return <button type="button" onClick={() => navigate("/reports/s-b")}>跳到乙</button>;
  }

  it("drops the open draft when the teacher moves to another student", async () => {
    const puts = [];
    vi.stubGlobal("fetch", vi.fn(async (path, options) => {
      const url = String(path);
      if (options && options.method === "PUT") puts.push(url);
      if (url.includes("/reports/students")) return json(200, { students: [{ student_id: "s-a", name: "甲" }, { student_id: "s-b", name: "乙" }] });
      if (url.includes("/report?")) return json(200, { student: { student_id: url.includes("s-a") ? "s-a" : "s-b", name: url.includes("s-a") ? "甲" : "乙" }, summary: {}, review: {}, auto_summary: {}, trajectory: [], abilities: { dimensions: [] } });
      return json(404, { code: "not_found", message: "not_found" });
    }));
    await render(
      <MemoryRouter initialEntries={["/reports/s-a"]}>
        <Jump />
        <Routes>
          <Route path="/reports/:studentId" element={<LearningReportPage />} />
        </Routes>
      </MemoryRouter>,
    );
    await settle(() => document.body.textContent.includes("编辑评价"));
    await click(button("编辑评价"));
    await type(document.querySelector("textarea[name=review-strengths]"), "只属于甲");
    await click(button("跳到乙"));
    await settle(() => document.body.textContent.includes("编辑评价"));
    expect(document.querySelector("textarea[name=review-strengths]")).toBeNull();
    await click(button("编辑评价"));
    expect(document.querySelector("textarea[name=review-strengths]").value).toBe("");
    expect(puts).toEqual([]);
  });
});

describe("teaching page", () => {
  const steps = [
    { step_id: "stp-1", step_type: "note", title: "引入", public_body: "", teacher_note: "", reveal_answer: false },
    { step_id: "stp-2", step_type: "question", title: "例题", question_version_id: "q-9", public_body: "", teacher_note: "", reveal_answer: true },
  ];
  const plan = { plan_id: "tplan-1", title: "两步教案", scope: "teacher_private", path_mode: "logic", plan_kind: "template", status: "active", steps, point_ids: ["kp-1"], method_ids: ["m-1"], textbook_node_ids: ["n-1"] };
  const lesson = { session_id: "tses-1", course_id: "tcrs-1", title: "第1节", planned_steps: [], taught_step_ids: [], scheduled_on: "2026-12-27", duration_minutes: 60, status: "planned" };

  function fake(log) {
    return async (path, options) => {
      log.push({ path, method: (options && options.method) || "GET", body: options && options.body });
      if (path.startsWith("/api/practice/teaching/plans?")) return { plans: [plan] };
      if (path.startsWith("/api/practice/teaching/plans/")) return plan;
      if (path.startsWith("/api/practice/teaching/courses")) return { courses: [{ course_id: "tcrs-1", title: "小班", student_ids: ["s-1", "s-2"] }] };
      if (path.startsWith("/api/practice/teaching/sessions?")) return { sessions: [lesson] };
      if (path === "/api/practice/teaching/sessions/tses-1") return { ...lesson, attendance: [{ student_id: "s-1", attendance_status: "present", observation_note: "主动" }] };
      if (path === "/api/students") return { students: [{ student_id: "s-1", name: "甲", external_id: "01" }, { student_id: "s-2", name: "乙", external_id: "02" }] };
      return { items: [] };
    };
  }

  it("keeps every step, its type, and the plan links when an old plan is saved", async () => {
    const log = [];
    window.history.replaceState(null, "", "/teaching?view=sessions");
    await render(<TeachingPage call={fake(log)} />);
    await click(button("教案"));
    await settle(() => [...document.querySelectorAll("button")].some((item) => item.textContent.includes("两步教案")));
    await click([...document.querySelectorAll("button")].find((item) => item.textContent.includes("两步教案")));
    await type(document.getElementById("plan-step-1"), "例题一");
    await click(button("保存教案"));
    const sent = JSON.parse(log.find((row) => row.method === "PUT").body);
    expect(sent.steps.map((step) => [step.step_id, step.step_type, step.title])).toEqual([["stp-1", "note", "引入"], ["stp-2", "question", "例题一"]]);
    expect(sent.steps[1].question_version_id).toBe("q-9");
    expect(sent.steps[1].reveal_answer).toBe(true);
    expect(sent.point_ids).toEqual(["kp-1"]);
  });

  it("keeps saved attendance for a student the teacher did not touch", async () => {
    const log = [];
    window.history.replaceState(null, "", "/teaching?view=sessions");
    await render(<TeachingPage call={fake(log)} />);
    await settle(() => document.querySelector('#session-course option[value="tcrs-1"]'));
    await type(document.getElementById("session-course"), "tcrs-1");
    await settle(() => document.getElementById("session-pick"));
    await type(document.getElementById("session-pick"), "tses-1");
    const row = (id) => document.querySelector(`[data-attend="${id}"]`);
    await settle(() => row("s-1") && row("s-1").dataset.status === "present");
    await click(row("s-2").querySelector('[data-value="absent"]'));
    await click(button("全部到课"));
    await click(button("保存出勤"));
    const sent = JSON.parse(log.find((row) => row.path.endsWith("/attendance")).body);
    expect(sent.items).toEqual([
      { student_id: "s-1", attendance_status: "present", observation_note: "主动" },
      { student_id: "s-2", attendance_status: "absent", observation_note: "" },
    ]);
  });
});

describe("issue", () => {
  function desk(call, state) {
    const noop = () => {};
    const io = new Proxy({ call, get: () => state, reviewVersionId: "r-1" }, {
      get: (target, key) => (key in target ? target[key] : key === "setPapers" ? (next) => { state.papers = typeof next === "function" ? next(state.papers) : next; } : noop),
    });
    return createPaperActions(io);
  }

  it("creates one paper when the button is pressed twice", async () => {
    let posts = 0;
    const state = { session: { actor_teacher_id: "t", legacy_confirm_enabled: false }, item: { subject_id: "math", question_version_id: "q-1" }, chosen: [], studentId: "s-1", papers: [] };
    const loop = desk(async (path, options) => {
      if (options && options.method === "POST") {
        posts += 1;
        return { paper_id: "p-1", status: "可打印" };
      }
      return { papers: [{ paper_id: "p-1", status: "可打印" }] };
    }, state);
    await Promise.all([loop.issue(), loop.issue()]);
    expect(posts).toBe(1);
  });

  it("lists the paper when the teacher opened another question while it was being issued", async () => {
    let release;
    const state = { session: { actor_teacher_id: "t", legacy_confirm_enabled: false }, item: { subject_id: "math", question_version_id: "q-1" }, chosen: [], studentId: "s-1", papers: [] };
    const loop = desk(async (path, options) => {
      if (options && options.method === "POST") {
        await new Promise((resolve) => { release = resolve; });
        return { paper_id: "p-late", status: "可打印" };
      }
      return { question_version_id: "q-2" };
    }, state);
    const issued = loop.issue();
    await loop.selectQuestion("q-2");
    release();
    await issued;
    expect(state.papers.map((row) => row.paper_id)).toEqual(["p-late"]);
  });
});

describe("intake", () => {
  const shot = { id: "shot-1", thumb: "", blob: new Blob(["x"]), payload: "qr", paperId: "p-older", pageNo: 1, manualPaperId: "", phase: "ready", note: "" };

  it("sends a readable code even when that paper is not in the loaded list", async () => {
    const sent = [];
    const host = await render(<IntakePanel papers={[]} initialShots={[shot]} call={async (path) => { sent.push(String(path)); return {}; }} />);
    await settle(() => host.textContent.includes("已收"));
    expect(sent.some((path) => path.startsWith("/api/practice/papers/p-older/pages/1/intake"))).toBe(true);
  });

  it("offers a retry when the upload fails", async () => {
    let tries = 0;
    const host = await render(<IntakePanel papers={[]} initialShots={[shot]} call={async () => {
      tries += 1;
      if (tries === 1) throw Object.assign(new Error("无法连接到服务"), { code: "network", status: 0 });
      return {};
    }} />);
    await settle(() => host.textContent.includes("重试上传"));
    await click(button("重试上传"));
    await settle(() => tries === 2);
  });
});

describe("grading", () => {
  it("sends one adoption when the button is pressed twice", async () => {
    const puts = [];
    let release = () => {};
    const held = new Promise((resolve) => { release = resolve; });
    const item = { order_no: 1, question_type: "fill_blank", stem: "题", standard_answer: "1", intake_status: "received", current_intake_id: "i-1", boxes: [], decision: null, suggestion: { run_id: "r", verdict: "correct", confidence: 0.9, judged_by: "local", transcription: "1" } };
    const call = async (path, options) => {
      if (options && options.method === "PUT") {
        puts.push(path);
        await held;
        return {};
      }
      if (String(path).endsWith("/review")) return { paper_id: "p-1", confirmed: 0, total: 1, items: [item] };
      return { papers: [], students: [], pages: [] };
    };
    await render(<MemoryRouter><GradePage paperId="p-1" call={call} /></MemoryRouter>);
    await settle(() => document.body.textContent.includes("对采纳建议"));
    const adopt = button("对采纳建议");
    await click(adopt);
    expect(adopt.disabled).toBe(true);
    await click(adopt);
    expect(puts).toHaveLength(1);
    await act(async () => release());
  });
});

describe("grading keys", () => {
  const row = (orderNo, more) => ({ order_no: orderNo, question_type: "fill_blank", stem: "题" + orderNo, standard_answer: "1", intake_status: "received", current_intake_id: "i-1", boxes: [], decision: null, suggestion: { run_id: "r", verdict: "correct", confidence: 0.9, judged_by: "local", transcription: "1" }, ...more });

  async function press(key, target = document.body) {
    await act(async () => {
      target.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }));
    });
  }

  async function open(rows) {
    const puts = [];
    const items = rows.map((item) => ({ ...item }));
    const call = async (path, options) => {
      if (options && options.method === "PUT") {
        const orderNo = Number(String(path).match(/items\/(\d+)/)[1]);
        const body = JSON.parse(options.body);
        puts.push([orderNo, body.action, body.verdict || ""]);
        items.find((item) => item.order_no === orderNo).decision = { decision_id: "d-" + orderNo, verdict: body.verdict || "correct" };
        return {};
      }
      if (String(path).endsWith("/review")) return { paper_id: "p-1", confirmed: 0, total: items.length, items: items.map((item) => ({ ...item })) };
      return { papers: [], students: [], pages: [] };
    };
    await render(<MemoryRouter><GradePage paperId="p-1" call={call} /></MemoryRouter>);
    await settle(() => document.body.textContent.includes("快捷键"));
    return puts;
  }

  it("saves with one key, moves on, and lets the teacher change the verdict with one more", async () => {
    const puts = await open([row(1), row(2)]);
    await press("a");
    await settle(() => document.querySelector('#grade-card-2[data-tone="selected"], #grade-card-2.border-2'));
    expect(puts).toEqual([[1, "adopt", ""]]);
    await press("2");
    await settle(() => document.body.textContent.includes("第 2 题已记为「错」"));
    expect(puts[1]).toEqual([2, "revise", "incorrect"]);
    await click(button("改这一题"));
    expect(document.querySelector('#grade-card-2 [data-verdict="incorrect"]').getAttribute("aria-pressed")).toBe("true");
    await press("2");
    expect(puts).toHaveLength(2);
    await press("3");
    await settle(() => puts.length === 3);
    expect(puts[2]).toEqual([2, "revise", "partial"]);
  });

  it("does nothing while the teacher is typing or when the photo is missing", async () => {
    const puts = await open([row(1), row(2, { intake_status: "missing" })]);
    await click(button("写评语"));
    await press("1", document.querySelector('[aria-label="评语"]'));
    await press("a", document.querySelector('[aria-label="评语"]'));
    expect(puts).toEqual([]);
    await press("Escape");
    expect(document.querySelector('[aria-label="评语"]')).toBeNull();
    await press("j");
    await press("a");
    await press("1");
    expect(puts).toEqual([]);
  });
});

describe("login", () => {
  async function signIn(state, body) {
    vi.stubGlobal("fetch", vi.fn(async (path) => json(200, String(path).includes("/api/login") ? { csrf_token: "c", ...body } : {})));
    const at = (name) => <Route path={name} element={<p>{"at " + name}</p>} />;
    const host = await render(
      <MemoryRouter initialEntries={[{ pathname: "/login", state }]}>
        <Routes><Route path="/login" element={<LoginPage />} />{at("/today")}{at("/admin")}{at("/")}{at("/papers/p-1/grade")}</Routes>
      </MemoryRouter>,
    );
    await type(host.querySelector('input[type="password"]'), "secret-1");
    await act(async () => {
      host.querySelector("form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    });
    await settle(() => host.textContent.includes("at /"));
    return host.textContent;
  }

  it.each([
    ["back to the paper for the same teacher", { from: "/papers/p-1/grade", user: "t-1" }, { role: "teacher", user_id: "t-1" }, "at /papers/p-1/grade"],
    ["back to the basket for the same teacher", { from: "/", user: "t-1" }, { role: "teacher", user_id: "t-1" }, "at /"],
    ["home for another teacher", { from: "/papers/p-1/grade", user: "t-1" }, { role: "teacher", user_id: "t-2" }, "at /today"],
    ["home for a teacher after an admin page", { from: "/admin", user: "" }, { role: "teacher", user_id: "t-1" }, "at /today"],
    ["home for a first visit", { from: "/", user: "" }, { role: "admin", user_id: "a-1" }, "at /admin"],
  ])("goes %s", async (_name, state, body, expected) => {
    expect(await signIn({ expired: true, ...state }, body)).toBe(expected);
  });
});

describe("today", () => {
  it("shows a dash, not a zero, for a count that did not load", async () => {
    const call = async (path) => {
      if (path.includes("to_grade")) return { papers: [{ paper_id: "p-1", student_id: "s-1", paper_title: "周测", confirmed_items: 1, total_items: 4 }], nav_badges: { grading_ready_papers: 3, intake_missing_papers: 0, recheck_papers: 0 } };
      if (path.includes("/mistakes")) throw Object.assign(new Error("x"), { code: "network", status: 0 });
      if (path.includes("agenda")) return { sessions: [] };
      if (path === "/api/students") return { students: [{ student_id: "s-1", name: "甲", external_id: "01" }] };
      return { papers: [] };
    };
    const host = await render(<MemoryRouter><TodayPage call={call} today="2026-12-27" /></MemoryRouter>);
    await settle(() => host.textContent.includes("01 · 甲"));
    const tiles = [...host.querySelectorAll('[aria-label="待办数量"] strong')].map((node) => node.textContent);
    expect(tiles).toEqual(["3", "0", "0", "—"]);
    expect(host.textContent).toContain("已确认 1 / 4 题");
    expect(host.querySelector('a[href="/papers/p-1/grade"]')).toBeTruthy();
  });
});
