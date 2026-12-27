import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { importResult } from "../src/book_import_panel.jsx";
import { AdminFirstRun, adminSteps, FirstPasswordPage, TeacherFirstRun, teacherStep } from "../src/first_run.jsx";

const empty = { teachers: 0, students: 0, students_with_teacher: 0, questions: 0, ready_questions: 0, has_paper: false };
let root;

async function show(node) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  await act(async () => root.render(<MemoryRouter>{node}</MemoryRouter>));
  await act(async () => new Promise((resolve) => setTimeout(resolve, 5)));
}

const ids = (change) => adminSteps({ ...empty, ...change }).map((step) => step.id);

describe("first run guide", () => {
  afterEach(async () => {
    if (root) await act(async () => root.unmount());
    root = null;
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("drops each step once it is done", () => {
    expect(ids({})).toEqual(["teachers", "roster", "questions", "paper"]);
    expect(ids({ teachers: 1 })).toEqual(["roster", "questions", "paper"]);
    expect(ids({ teachers: 1, students: 3 })).toEqual(["grants", "questions", "paper"]);
    expect(ids({ teachers: 1, students: 3, students_with_teacher: 3, questions: 9 })).toEqual(["paper"]);
  });

  it("opens the page of the next step and is gone after the first paper", async () => {
    const onGo = vi.fn();
    await show(<AdminFirstRun call={async () => ({ ...empty, teachers: 1 })} onGo={onGo} />);
    expect(document.querySelectorAll("button, a")).toHaveLength(1);
    await act(async () => document.querySelector("[data-first-run=roster]").click());
    expect(onGo).toHaveBeenCalledWith("people", "import");
    await act(async () => root.unmount());
    document.body.innerHTML = "";
    await show(<AdminFirstRun call={async () => ({ ...empty, teachers: 1 })} view="people" tab="import" onGo={onGo} />);
    expect(document.body.textContent).toContain("导入学生名册");
    expect(document.querySelectorAll("button, a")).toHaveLength(0);
    await act(async () => root.unmount());
    document.body.innerHTML = "";
    await show(<AdminFirstRun call={async () => ({ ...empty, teachers: 0, has_paper: true })} onGo={onGo} />);
    expect(document.querySelector("section")).toBeNull();
  });

  it("never calls an import that added nothing a success", () => {
    const clean = { reason: "", conflict: 0, pages: [{ outcome: "ok" }], dry_run: false, staged: 0, kept: 0, skipped: 2 };
    expect(importResult(clean)).toContain("没有新题可以写入，2 题没有配到答案");
    expect(importResult({ ...clean, staged: 3 })).toContain("已写入 3 题");
    expect(importResult({ ...clean, staged: 3, dry_run: true })).toContain("还没有写入");
    expect(importResult({ ...clean, conflict: 1 })).toContain("这次没有写入");
  });

  it("tells a teacher the one next thing", async () => {
    expect(teacherStep(empty, false).action).toBeUndefined();
    expect(teacherStep({ ...empty, students: 1 }, false).action).toBeUndefined();
    expect(teacherStep({ ...empty, students: 1 }, true).to).toBe("/admin");
    expect(teacherStep({ ...empty, students: 1, questions: 5 }, false).action).toBe("去核验");
    expect(teacherStep({ ...empty, students: 1, questions: 5, ready_questions: 2 }, false).action).toBe("去组卷");
    expect(teacherStep({ ...empty, students: 1, questions: 5, ready_questions: 2, has_paper: true }, false)).toBeNull();
    await show(<TeacherFirstRun call={async () => { throw new Error("down"); }} />);
    expect(document.querySelector("section")).toBeNull();
  });

  it("goes on after the first password is replaced", async () => {
    const onChanged = vi.fn();
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, status: 200, headers: { get: () => null }, text: async () => "{}" })));
    await show(<FirstPasswordPage name="admin" onChanged={onChanged} onLeave={() => {}} />);
    await act(async () => document.querySelector("form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })));
    expect(onChanged).toHaveBeenCalledTimes(1);
  });
});
