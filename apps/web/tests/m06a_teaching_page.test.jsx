import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { TeachingPage } from "../src/teaching_page.jsx";

const plan = {
  plan_id: "tplan-1",
  subject_id: "math",
  title: "有理数备课",
  plan_kind: "template",
  scope: "teacher_private",
  path_mode: "textbook",
  steps: [{ step_id: "stp-1", step_type: "note", title: "引入", public_body: "公开", teacher_note: "私评", reveal_answer: false }],
  status: "active",
};

const course = {
  course_id: "tcrs-1",
  subject_id: "math",
  title: "周三小班",
  teacher_id: "teacher-synth",
  student_ids: ["s-1"],
  status: "active",
  class_name_unchanged: true,
};

const session = {
  session_id: "tses-1",
  course_id: "tcrs-1",
  subject_id: "math",
  title: "第1节",
  scheduled_on: "2026-12-16",
  duration_minutes: 60,
  status: "planned",
  source_plan_id: "tplan-1",
  planned_steps: plan.steps,
  taught_step_ids: [],
  summary: "",
};

function callsOf(log, path, method) {
  return log.filter((item) => item.path.startsWith(path) && item.method === method);
}

describe("m06a teaching page", () => {
  let cleanup = () => {};

  afterEach(() => {
    cleanup();
    document.body.innerHTML = "";
  });

  it("switches three views and closes the teaching loop", async () => {
    const log = [];
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    cleanup = () => act(() => root.unmount());

    function fake(path, options) {
      const method = (options && options.method) || "GET";
      log.push({ path, method, body: options && options.body });
      if (path.startsWith("/api/students")) {
        return Promise.resolve({ students: [{ student_id: "s-1", name: "n-1", class_name: "c-1", subject_id: "math" }] });
      }
      if (path.startsWith("/api/catalog")) {
        return Promise.resolve({
          items: [{ question_version_id: "q-v1", subject_id: "math", stem: "计算", question_approved: true, answer_approved: true, retired: false }],
        });
      }
      if (path.startsWith("/api/practice/teaching/plans") && method === "GET") return Promise.resolve({ plans: [] });
      if (path === "/api/practice/teaching/plans" && method === "POST") return Promise.resolve(plan);
      if (path.startsWith("/api/practice/teaching/courses") && method === "GET") return Promise.resolve({ courses: [] });
      if (path === "/api/practice/teaching/courses" && method === "POST") return Promise.resolve(course);
      if (path.startsWith("/api/practice/teaching/sessions?") && method === "GET") return Promise.resolve({ sessions: [] });
      if (path === "/api/practice/teaching/sessions" && method === "POST") return Promise.resolve(session);
      if (path.endsWith("/prep-preview")) {
        return Promise.resolve({
          read_only: true,
          notice: "只读预览，不记录为实际上课",
          status: "planned",
          taught_step_ids: [],
          common_mistakes: [{ question_version_id: "q-v1", student_count: 1 }],
          pending_recheck_count: 1,
          planned_steps: session.planned_steps,
        });
      }
      if (path.endsWith("/attendance")) return Promise.resolve({ attendance: [] });
      if (path.endsWith("/activities") && method === "POST") {
        return Promise.resolve({
          activity_id: "tact-1",
          target_student_ids: ["s-1"],
          source: "classroom_practice",
        });
      }
      return Promise.resolve({});
    }

    window.history.replaceState(null, "", "/teaching?view=sessions");
    await act(async () => {
      root.render(<TeachingPage call={fake} />);
    });
    await settle(() => document.body.textContent.includes("先建一个小班"));
    await act(async () => {
      clickText("小班").click();
    });
    expect(document.body.textContent).toContain("不改变行政班");
    expect(clickText("保存小班").disabled).toBe(true);
    await act(async () => {
      clickText("教案").click();
    });

    const title = document.getElementById("plan-title");
    const step = document.getElementById("plan-step");
    await act(async () => {
      setValue(title, "有理数备课");
      setValue(step, "引入");
      clickText("保存教案").click();
    });
    await settle(() => callsOf(log, "/api/practice/teaching/plans", "POST").length === 1);
    expect(document.body.textContent).toContain("个人备课");

    await act(async () => {
      clickText("小班").click();
    });
    await act(async () => {
      setValue(document.getElementById("course-title"), "周三小班");
      document.querySelector("input[name=course-student]").click();
    });
    await act(async () => {
      clickText("保存小班（1 人）").click();
    });
    await settle(() => callsOf(log, "/api/practice/teaching/courses", "POST").length === 1);
    await flush();
    const courseBody = JSON.parse(callsOf(log, "/api/practice/teaching/courses", "POST")[0].body);
    expect(courseBody.student_ids).toEqual(["s-1"]);

    await act(async () => {
      clickText("上课").click();
    });
    await settle(() => document.getElementById("session-plan"));
    await act(async () => {
      setValue(document.getElementById("session-plan"), "tplan-1");
      setValue(document.getElementById("session-title"), "第1节");
      [...document.querySelectorAll("form button")].find((item) => item.textContent === "新建课次").click();
    });
    await settle(() => document.body.textContent.includes("看学生薄弱点"));
    const sessionBody = JSON.parse(callsOf(log, "/api/practice/teaching/sessions", "POST")[0].body);
    expect(sessionBody.source_plan_id).toBe("tplan-1");

    await act(async () => {
      clickText("看学生薄弱点").click();
    });
    await settle(() => document.body.textContent.includes("只读预览，不记录为实际上课"));
    expect(document.getElementById("preview-panel").textContent).toMatch(/人错过：/);
    expect(callsOf(log, "/api/practice/teaching/sessions/tses-1/prep-preview", "GET").length).toBe(1);

    await act(async () => {
      document.querySelector('[data-attend="s-1"] [data-value="present"]').click();
      clickText("保存出勤").click();
    });
    await settle(() => log.some((item) => item.path.endsWith("/attendance")));

    await act(async () => {
      clickText("发起课堂练习").click();
    });
    await settle(() => document.getElementById("response-verdict"));
    await act(async () => {
      setValue(document.getElementById("response-verdict"), "correct");
      clickText("保存课堂记录").click();
    });
    expect(document.body.textContent).toContain("本人实作需要作答照片后才能确认结论");
    await act(async () => {
      setValue(document.getElementById("response-kind"), "watched");
      clickText("保存课堂记录").click();
    });
    expect(document.body.textContent).toContain("围观属于听讲、口头观察暂作观察，不能充当评分证据");
  });
});

async function flush() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 20));
  });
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

function clickText(text) {
  const node = [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === text);
  if (!node) throw new Error("missing " + text);
  return node;
}

function setValue(node, value) {
  const proto = node.tagName === "SELECT" ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
  setter.call(node, value);
  node.dispatchEvent(new Event("input", { bubbles: true }));
  node.dispatchEvent(new Event("change", { bubbles: true }));
}
