import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { ALL_POINTS, SOLO, audienceBody, booksOf, chaptersOf, mergeSteps, togglePoints } from "../src/lesson_builder_state.js";
import { TeachingPage } from "../src/teaching_page.jsx";

const node = (id, parent, type, title, points = [], edition = "人教版") => ({ node_id: id, parent_id: parent, node_type: type, edition, volume: "七年级上册", title, point_ids: points });
const CONTENT = {
  nodes: [
    node("c1", "", "chapter", "第一章 有理数"),
    node("s1", "c1", "section", "1.2 有理数"),
    node("l1", "s1", "lesson", "数轴与绝对值", ["line", "abs"]),
    node("u1", "", "chapter", "Unit 7", [], "Grade 7"),
    node("u2", "u1", "lesson", "Lesson 1", ["abs"], "Grade 7"),
  ],
  points: [
    { point_id: "line", name: "数轴", chapter_name: "有理数", card_count: 1, question_count: 0, widget: "number_line" },
    { point_id: "abs", name: "绝对值", chapter_name: "有理数", card_count: 1, question_count: 2, widget: "number_line" },
    { point_id: "root", name: "无理数", chapter_name: "实数", card_count: 0, question_count: 0, widget: "" },
  ],
  widgets: [{ key: "number_line", label: "数轴与绝对值" }],
  max_points: 2,
};
const step = (point, kind, id) => ({ point_id: point, step_type: kind, title: kind + " " + id, card_id: kind === "card" ? id : "", question_version_id: kind === "question" ? id : "", widget: "", preview: "" });
const STEPS = { line: [step("line", "card", "c-line")], abs: [step("abs", "card", "c-abs"), step("abs", "question", "q-abs")], root: [{ ...step("root", "note", ""), title: "无理数" }] };

let root = null;
let calls = [];
let gone = [];

function answer(path, method, body) {
  if (path.startsWith("/api/practice/teaching/content")) return CONTENT;
  if (path.endsWith("/weak-points")) return { student_count: 2, points: [{ point_id: "line", name: "数轴", student_count: 2 }], unlabeled_question_count: 1, pending_recheck_count: 0 };
  if (path.endsWith("/draft")) {
    return {
      title: "这节课",
      steps: body.point_ids.flatMap((id) => STEPS[id]),
      lacking: body.point_ids.includes("root") ? [{ point_id: "root", name: "无理数", lacks: ["card", "question"] }] : [],
      prerequisites: body.point_ids.includes("line") ? [] : [{ point_id: "line", name: "数轴", student_count: 2 }],
      trimmed: false,
    };
  }
  if (path.startsWith("/api/practice/teaching/plans")) return method === "POST" ? { plan_id: "p-1", title: body.title, steps: body.steps, scope: "teacher_private" } : { plans: [] };
  if (path.startsWith("/api/practice/teaching/courses")) return { courses: [{ course_id: "k-1", title: "周三班", student_ids: ["s-1", "s-2"] }] };
  if (path === "/api/practice/teaching/sessions") return { session_id: "t-1", course_id: body.course_id, subject_id: "math", title: body.title, scheduled_on: body.scheduled_on, planned_steps: [], taught_step_ids: [] };
  if (path.startsWith("/api/practice/teaching/sessions?")) return { sessions: [] };
  if (path.startsWith("/api/practice/teaching/sessions/t-1")) return { session_id: "t-1", course_id: "", subject_id: "math", attendance: [] };
  if (path.startsWith("/api/students")) return { students: [{ student_id: "s-1", name: "合成安一", subject_id: "math" }] };
  if (path.startsWith("/api/catalog")) return { items: [{ question_version_id: "q-9", subject_id: "math", stem: "另一道题", question_approved: true, answer_approved: true, retired: false }] };
  return {};
}

async function call(path, options = {}) {
  const method = options.method || "GET";
  const body = options.body ? JSON.parse(options.body) : null;
  calls.push({ path, method, body });
  return answer(path, method, body);
}

async function settle() {
  for (let turn = 0; turn < 10; turn += 1) await act(async () => { await Promise.resolve(); });
}

async function mount(url = "/teaching") {
  window.history.replaceState(null, "", url);
  const host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  await act(async () => root.render(<TeachingPage call={call} navigate={(path) => gone.push(path)} />));
  await settle();
  return host;
}

const button = (host, text) => Array.from(host.querySelectorAll("button")).find((item) => item.textContent.startsWith(text));
async function press(target) {
  await act(async () => target.click());
  await settle();
}
async function choose(target, value) {
  await act(async () => {
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(target), "value").set.call(target, value);
    target.dispatchEvent(new Event(target.tagName === "SELECT" ? "change" : "input", { bubbles: true }));
  });
  await settle();
}
const sent = (end) => calls.filter((row) => row.method === "POST" && row.path.endsWith(end)).map((row) => row.body);

beforeEach(() => {
  calls = [];
  gone = [];
});

afterEach(async () => {
  if (root) await act(async () => root.unmount());
  root = null;
  document.body.innerHTML = "";
  window.history.replaceState(null, "", "/");
});

describe("lesson content rules", () => {
  it("keeps two textbooks apart and finds points across chapters", () => {
    const books = booksOf(CONTENT.nodes);
    expect(books.map((row) => row.label)).toEqual(["人教版 七年级上册", "Grade 7 七年级上册"]);
    const pep = chaptersOf(CONTENT, books[0].key, "");
    expect(pep.map((row) => row.title)).toEqual(["第一章 有理数"]);
    expect(pep[0].units[0].title).toBe("1.2 有理数 · 数轴与绝对值");
    expect(chaptersOf(CONTENT, books[1].key, "")[0].units[0].points.map((row) => row.point_id)).toEqual(["abs"]);
    expect(chaptersOf(CONTENT, ALL_POINTS, "无理数").flatMap((row) => row.units[0].points.map((item) => item.point_id))).toEqual(["root"]);
    expect(togglePoints(["a"], ["b", "c"], 2)).toEqual(["a", "b"]);
    expect(audienceBody("student:s:1")).toEqual({ course_id: "", student_ids: ["s:1"] });
  });

  it("does not bring back a step the teacher removed", () => {
    const current = [STEPS.abs[0]];
    const next = mergeSteps(current, STEPS.abs.concat(STEPS.line), { edited: true, before: ["abs"], after: ["abs", "line"] });
    expect(next.map((row) => row.card_id || row.question_version_id)).toEqual(["c-abs", "c-line"]);
    expect(mergeSteps(next, STEPS.line, { edited: true, before: ["abs", "line"], after: ["line"] })).toEqual(STEPS.line);
  });
});

describe("lesson builder", () => {
  it("goes from a picked point straight to the classroom screen, without a class", async () => {
    const host = await mount();
    expect(host.textContent).toContain("不用先建小班也能直接上课");
    await press(button(host, "绝对值"));
    expect(host.textContent).toContain("需要先会");
    await press(host.querySelector('[aria-label="去掉第 1 步"]'));
    await press(button(host, "直接开讲"));
    const lesson = sent("/sessions")[0];
    expect(lesson.course_id).toBe("");
    expect(lesson.planned_steps.map((row) => row.question_version_id)).toEqual(["q-abs"]);
    expect(sent("/presentation/start").length).toBe(1);
    expect(gone).toEqual(["/teaching/sessions/t-1/present"]);
  });

  it("offers the points a class keeps missing and says what is not ready", async () => {
    const host = await mount();
    await choose(host.querySelector('[aria-label="给谁讲"]'), "course:k-1");
    expect(sent("/weak-points")[0]).toEqual({ subject_id: "math", course_id: "k-1", student_ids: [] });
    expect(host.textContent).toContain("另有 1 道错题没标知识点");
    await press(button(host.querySelector('[aria-label="常错的知识点"]'), "数轴"));
    await choose(host.querySelector('[aria-label="教材"]'), ALL_POINTS);
    await press(button(host, "无理数"));
    expect(host.textContent).toContain("「无理数」还没有知识卡和例题");
    expect(button(host, "绝对值").disabled).toBe(true);
    await press(button(host, "存成教案"));
    const plan = sent("/plans")[0];
    expect(plan.point_ids).toEqual(["line", "root"]);
    expect(plan.steps.length).toBe(2);
    expect(host.textContent).toContain("已存成教案");
  });

  it("lets the teacher add a question from the bank and pick another day", async () => {
    const host = await mount();
    await press(button(host, "绝对值"));
    await press(button(host, "例题"));
    await press(button(host, "另一道题"));
    await choose(host.querySelector('[aria-label="上课日期"]'), "2027-01-04");
    await press(button(host, "排好"));
    const lesson = sent("/sessions")[0];
    expect(lesson.scheduled_on).toBe("2027-01-04");
    expect(lesson.planned_steps.at(-1).question_version_id).toBe("q-9");
    expect(document.getElementById("session-course").value).toBe(SOLO);
  });

  it("comes back to the same lesson after class", async () => {
    await mount("/teaching?session=t-1");
    expect(calls.some((row) => row.path === "/api/practice/teaching/sessions?course_id=&subject_id=math")).toBe(true);
    expect(document.getElementById("session-course").value).toBe(SOLO);
  });
});
