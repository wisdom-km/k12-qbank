import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { PersonalizedComposePanel, plannedCommonCount } from "../src/personalized_compose_panel.jsx";

const students = [
  { student_id: "s-a", name: "甲", external_id: "ea" },
  { student_id: "s-b", name: "乙", external_id: "eb" },
];

const points = [{ point_id: "kp-abs", name: "绝对值" }];

function previewBody() {
  const common = item("q-common", "common", "班级共性薄弱知识点：绝对值", "共同题");
  const own = item("q-own", "personalized", "针对薄弱知识点：绝对值", "个性题");
  const other = item("q-b", "personalized", "暂无已确认作答证据，按通用均衡候选推荐", "均衡题");
  return {
    mode: "mixed",
    common_count: 1,
    common_items: [common],
    drafts: [
      draft("s-a", [common, own], 2),
      draft("s-b", [common, other], 2),
    ],
    candidate_pool: [
      { id: "q-common", stem: "共同题", type: "fill_blank", difficulty: "medium", point_ids: ["kp-abs"] },
      { id: "q-own", stem: "个性题", type: "fill_blank", difficulty: "medium", point_ids: ["kp-abs"] },
      { id: "q-swap", stem: "替换题", type: "fill_blank", difficulty: "medium", point_ids: ["kp-abs"] },
      { id: "q-b", stem: "均衡题", type: "fill_blank", difficulty: "medium", point_ids: [] },
    ],
    summary: { student_count: 2, untagged_candidate_count: 0, untagged_hint: "" },
  };
}

function item(id, kind, reason, stem) {
  return {
    question_version_id: id,
    slot_kind: kind,
    locked: false,
    reason,
    stem,
    question_type: "fill_blank",
    difficulty: "medium",
    point_ids: ["kp-abs"],
    method_ids: [],
  };
}

function draft(studentId, items, missing) {
  return {
    student_id: studentId,
    items,
    common_count: 1,
    personalized_count: 1,
    requested_total: 4,
    actual_total: items.length,
    gaps: [{ slot_kind: "personalized", missing_count: missing, reason: "该生个性题的已核准候选不足" }],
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

function mount(call, printBundle) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  act(() => {
    root.render(
      <PersonalizedComposePanel
        students={students}
        points={points}
        subjectId="math"
        call={call}
        reviewVersionId="rev-1"
        templateId="builtin-default"
        printBundle={printBundle}
      />,
    );
  });
  return () => {
    act(() => root.unmount());
    host.remove();
  };
}

async function openPanel() {
  await act(async () => {
    document.querySelector("[data-testid='personalized-compose-toggle']").click();
  });
}

async function checkStudents() {
  for (const row of students) {
    const box = document.querySelector("input[data-student-id='" + row.student_id + "']");
    await act(async () => {
      box.click();
    });
  }
}

describe("personalized compose", () => {
  let cleanup = () => {};
  afterEach(() => {
    cleanup();
    cleanup = () => {};
    document.body.innerHTML = "";
  });

  it("rounds the common ratio and switches modes", async () => {
    expect(plannedCommonCount("mixed", 5, "", 0.5)).toBe(3);
    expect(plannedCommonCount("mixed", 5, 1, 0.5)).toBe(1);
    expect(plannedCommonCount("shared", 5, "", 0.5)).toBe(5);
    expect(plannedCommonCount("personalized", 5, "", 0.5)).toBe(0);
    cleanup = mount(async () => ({}));
    await openPanel();
    const total = document.querySelector("[data-testid='personalized-total']");
    const ratio = document.querySelector("[data-testid='personalized-common-ratio']");
    await act(async () => {
      setControl(total, "5");
      setControl(ratio, "0.5");
    });
    expect(document.querySelector("[data-testid='personalized-ratio-preview']").textContent).toContain("3");
    await act(async () => {
      document.querySelector("[data-testid='personalized-mode-personalized']").click();
    });
    expect(document.querySelector("[data-testid='personalized-mode-personalized']").getAttribute("aria-pressed")).toBe("true");
    expect(document.querySelector("[data-testid='personalized-common-ratio']")).toBeNull();
    await act(async () => {
      document.querySelector("[data-testid='personalized-mode-shared']").click();
    });
    expect(document.querySelector("[data-testid='personalized-mode-shared']").getAttribute("aria-pressed")).toBe("true");
    await act(async () => {
      document.querySelector("[data-testid='personalized-mode-mixed']").click();
    });
    expect(document.querySelector("[data-testid='personalized-common-count']")).not.toBeNull();
  });

  it("shows each draft and submits the edited student items", async () => {
    const calls = [];
    cleanup = mount(async (path, options) => {
      const body = JSON.parse(options.body);
      calls.push({ path, body });
      if (path === "/api/practice/papers/personalized-preview") return previewBody();
      return {
        operation_key: body.operation_key,
        status: "completed",
        papers: [{ paper_id: "p-a" }, { paper_id: "p-b" }],
        results: [
          { student_id: "s-a", status: "succeeded", paper_id: "p-a" },
          { student_id: "s-b", status: "succeeded", paper_id: "p-b" },
        ],
      };
    });
    await openPanel();
    await checkStudents();
    await act(async () => {
      document.querySelector("[data-testid='personalized-preview']").click();
    });
    await settle(() => document.body.textContent.includes("当前仅为预览，未生成正式试卷"));
    expect(document.body.textContent).toContain("针对薄弱知识点：绝对值");
    expect(document.body.textContent).toContain("暂无已确认作答证据，按通用均衡候选推荐");
    expect(document.body.textContent).toContain("缺 2 题");
    const cardA = document.querySelector("article[data-student-id='s-a']");
    const cardB = document.querySelector("article[data-student-id='s-b']");
    await act(async () => {
      [...cardA.querySelectorAll("button")].find((button) => button.textContent === "锁定").click();
    });
    expect([...cardA.querySelectorAll("button")].some((button) => button.textContent === "解锁")).toBe(true);
    await act(async () => {
      setControl(cardA.querySelectorAll("select")[1], "q-swap");
    });
    await act(async () => {
      [...cardA.querySelectorAll("button")].filter((button) => button.textContent === "上移")[1].click();
    });
    await act(async () => {
      [...cardB.querySelectorAll("button")].filter((button) => button.textContent === "移除")[1].click();
    });
    await act(async () => {
      document.querySelector("[data-testid='personalized-confirm']").click();
    });
    await settle(() => calls.some((row) => row.path === "/api/practice/papers/batch"));
    const sent = calls.find((row) => row.path === "/api/practice/papers/batch").body;
    expect(sent.operation_key).toBeTruthy();
    expect(sent.student_items).toEqual([
      { student_id: "s-a", items: [{ question_version_id: "q-swap" }, { question_version_id: "q-common" }] },
      { student_id: "s-b", items: [{ question_version_id: "q-common" }] },
    ]);
    expect(document.body.textContent).toContain("成功");
  });

  it("resends the same operation when only the failed students are retried", async () => {
    const calls = [];
    let batches = 0;
    cleanup = mount(async (path, options) => {
      const body = JSON.parse(options.body);
      calls.push({ path, body });
      if (path === "/api/practice/papers/personalized-preview") return previewBody();
      batches += 1;
      if (batches === 1) {
        return {
          operation_key: body.operation_key,
          status: "partial_failed",
          papers: [{ paper_id: "p-a" }],
          results: [
            { student_id: "s-a", status: "succeeded", paper_id: "p-a" },
            { student_id: "s-b", status: "failed", paper_id: "" },
          ],
        };
      }
      return {
        operation_key: body.operation_key,
        status: "completed",
        papers: [{ paper_id: "p-a" }, { paper_id: "p-b" }],
        results: [
          { student_id: "s-a", status: "succeeded", paper_id: "p-a" },
          { student_id: "s-b", status: "succeeded", paper_id: "p-b" },
        ],
      };
    });
    await openPanel();
    await checkStudents();
    await act(async () => {
      document.querySelector("[data-testid='personalized-preview']").click();
    });
    await settle(() => document.querySelector("[data-testid='personalized-confirm']"));
    await act(async () => {
      document.querySelector("[data-testid='personalized-confirm']").click();
    });
    await settle(() => document.querySelector("[data-testid='personalized-retry']"));
    expect(document.body.textContent).toContain("失败");
    await act(async () => {
      document.querySelector("[data-testid='personalized-retry']").click();
    });
    await settle(() => calls.filter((row) => row.path === "/api/practice/papers/batch").length === 2);
    const sent = calls.filter((row) => row.path === "/api/practice/papers/batch");
    expect(sent[1].body).toEqual(sent[0].body);
    expect(sent[1].body.operation_key).toBe(sent[0].body.operation_key);
  });
});
