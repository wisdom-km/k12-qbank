import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { MistakesPage } from "../src/mistakes_page.jsx";

const students = [
  { student_id: "s1", external_id: "001", name: "甲", class_name: "c1", grade: "g7", subject_id: "math" },
  { student_id: "s2", external_id: "002", name: "乙", class_name: "c1", grade: "g7", subject_id: "math" },
];
const weak = {
  subject_id: "math",
  max_points: 12,
  all_points: [{ point_id: "k1", name: "绝对值" }, { point_id: "k2", name: "数轴" }, { point_id: "k3", name: "相反数" }],
  points: [{ point_id: "k1", name: "绝对值", student_count: 2 }, { point_id: "k2", name: "数轴", student_count: 1 }],
  students: [
    { student_id: "s1", mistake_count: 3, points: [{ point_id: "k1", name: "绝对值", wrong_count: 2 }], unlabeled_count: 1, waiting_count: 0, recheck_count: 0 },
    { student_id: "s2", mistake_count: 2, points: [{ point_id: "k1", name: "绝对值", wrong_count: 1 }, { point_id: "k2", name: "数轴", wrong_count: 1 }], unlabeled_count: 0, waiting_count: 0, recheck_count: 0 },
  ],
};
const mistakes = {
  items: [
    { mistake_id: "m1", student_id: "s1", subject_id: "math", first_verdict: "incorrect", lifecycle_status: "pending_correction", stem: "题一", point_ids: ["k1"], events: [] },
    { mistake_id: "m2", student_id: "s2", subject_id: "math", first_verdict: "blank", lifecycle_status: "pending_correction", stem: "题二", point_ids: ["k2"], events: [] },
  ],
  total: 2,
  summary: { total_mistakes: 2 },
  facets: {},
};
const sheetOf = (id) => ({
  student_id: id,
  point_ids: ["k1"],
  items: [
    { question_version_id: "q1", kind: "redo", mistake_id: "m-" + id, point_id: "k1", point_name: "绝对值", stem: "原题", difficulty: "basic", prerequisite_of: "" },
    { question_version_id: "q2", kind: "practice", mistake_id: "", point_id: "k1", point_name: "绝对值", stem: "新题", difficulty: "medium", prerequisite_of: "" },
  ],
  gaps: [{ point_id: "k1", name: "绝对值", missing_count: 1, lacks: ["basic"] }],
  prerequisites: [{ point_id: "k3", name: "相反数", weak: false }],
  trimmed: false,
  withdrawn_count: 0,
  waiting_count: 0,
});

let calls = [];
let papers = [];
let cleanup = () => {};
let host;

function answer(status, body) {
  return { ok: status < 300, status, headers: { get: () => "req" }, text: async () => JSON.stringify(body), blob: async () => new Blob(["%PDF"]) };
}

async function open(path) {
  calls = [];
  vi.stubGlobal("fetch", vi.fn(async (url, options) => {
    const body = options && options.body ? JSON.parse(options.body) : null;
    calls.push({ url: String(url), body });
    if (url.includes("students/summary")) return answer(200, { students });
    if (url.includes("weak-points")) return answer(200, weak);
    if (url.includes("consolidation/preview")) return answer(200, { students: body.students.map((row) => sheetOf(row.student_id)) });
    if (url.includes("consolidation/papers")) return answer(200, papers.shift());
    if (url.includes("print-bundle")) return answer(200, {});
    if (url.startsWith("/api/practice/mistakes/")) return answer(200, mistakes.items[0]);
    if (url.startsWith("/api/practice/mistakes")) return answer(200, mistakes);
    return answer(200, {});
  }));
  URL.createObjectURL = vi.fn(() => "blob:sheet");
  URL.revokeObjectURL = vi.fn();
  host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => root.render(<MemoryRouter initialEntries={[path]}><MistakesPage /></MemoryRouter>));
  await act(async () => {});
  cleanup = () => { act(() => root.unmount()); host.remove(); };
}

function button(text) {
  return [...host.querySelectorAll("button")].find((node) => node.textContent.includes(text));
}

async function press(node) {
  await act(async () => node.click());
  await act(async () => {});
}

const sent = (part) => calls.filter((row) => row.url.includes(part)).map((row) => row.body);

describe("practice sheets from mistakes", () => {
  afterEach(() => {
    cleanup();
    dropSession();
    vi.unstubAllGlobals();
  });

  it("starts with the students and points from the link, and the teacher can change both", async () => {
    await open("/mistakes?view=points&student=s2");
    const row = host.querySelector('[data-student-id="s2"]');
    expect(row.querySelector("input").checked).toBe(true);
    expect(host.querySelector('[data-student-id="s1"] input').checked).toBe(false);
    expect(host.textContent).toContain("1 道错题没标知识点");
    await press([...row.querySelectorAll("button")].find((node) => node.textContent.includes("数轴")));
    await press(button("预览题目"));
    expect(sent("preview")[0].students).toEqual([{ student_id: "s2", point_ids: ["k1"], mistake_ids: [] }]);
    expect(host.textContent).toContain("还缺 1 道没做过的题，缺的是基础题");
    await press(button("加上 相反数"));
    expect(sent("preview")[1].students[0].point_ids).toEqual(["k1", "k3"]);
  });

  it("prints once per student, and a retry after a partial failure keeps the same key", async () => {
    papers = [
      { results: [{ student_id: "s1", paper_id: "p1" }, { student_id: "s2", paper_id: "", message: "学生已停用" }], unlinked: {}, heading_printed: true },
      { results: [{ student_id: "s1", paper_id: "p1" }, { student_id: "s2", paper_id: "p2" }], unlinked: { s2: 1 }, heading_printed: true },
    ];
    await open("/mistakes?view=points");
    await press(button("绝对值　2 人"));
    await press(button("预览题目"));
    await press(host.querySelector('[aria-label="移除第 2 题"]'));
    await press(button("生成 PDF（2 份）"));
    expect(host.textContent).toContain("学生已停用");
    await press(button("补出没成功的 1 份"));
    const [one, two] = sent("consolidation/papers");
    expect(two).toEqual(one);
    expect(one.students[0].items).toEqual([{ question_version_id: "q1", kind: "redo", mistake_id: "m-s1" }]);
    expect(sent("print-bundle").pop()).toEqual({ paper_ids: ["p1", "p2"] });
    expect(host.querySelector("iframe").getAttribute("src")).toBe("blob:sheet");
    expect(host.textContent).toContain("1 道错题在预览之后已经另外出过卷");
    expect(button("生成 PDF")).toBeUndefined();
  });

  it("turns ticked mistakes into sheets grouped by student", async () => {
    await open("/mistakes");
    await press(button("多选出巩固单"));
    await press(button("选中列表里的 2 条"));
    expect(host.textContent).toContain("已选 2 条，2 名学生");
    await press(button("按学生出巩固单"));
    await press(button("预览题目（2 人）"));
    expect(sent("preview")[0].students).toEqual([
      { student_id: "s1", point_ids: ["k1"], mistake_ids: ["m1"] },
      { student_id: "s2", point_ids: ["k2"], mistake_ids: ["m2"] },
    ]);
  });
});
