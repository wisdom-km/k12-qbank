import { act } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { StudentList, TeacherList } from "../src/admin_people.jsx";
import { AiPanel } from "../src/ai_panel.jsx";
import { ParentSharePage } from "../src/parent_share_page.jsx";
import { TeachingBoardLayer, TeachingBoardTools, useTeachingBoard } from "../src/teaching_board_canvas.jsx";
import { TeachingPresentPage } from "../src/teaching_present_page.jsx";

let cleanup = () => {};

afterEach(() => {
  cleanup();
  cleanup = () => {};
  document.body.innerHTML = "";
  sessionStorage.clear();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

async function render(node) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => root.render(node));
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
}

async function settle(ready) {
  for (let i = 0; i < 100; i += 1) {
    if (ready()) return;
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  throw new Error(document.body.textContent);
}

async function click(node) {
  await act(async () => node.click());
}

function button(text) {
  return [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === text);
}

function Board({ call }) {
  const board = useTeachingBoard("s-1", call, true);
  return <><TeachingBoardTools board={board} /><TeachingBoardLayer board={board} /></>;
}

async function draw(from) {
  const surface = document.getElementById("board-surface");
  surface.getBoundingClientRect = () => ({ left: 0, top: 0, width: 1000, height: 600 });
  await act(async () => {
    for (const [name, x] of [["pointerdown", from], ["pointermove", from + 40], ["pointerup", from + 40]]) {
      surface.dispatchEvent(new PointerEvent(name, { bubbles: true, clientX: x, clientY: 80, pointerId: 1 }));
    }
  });
}

describe("teaching board", () => {
  it("keeps and sends a stroke drawn while the previous save is on the way", async () => {
    const puts = [];
    const waiting = [];
    const call = (path, options) => {
      if (!options) return Promise.resolve({ strokes: [], board_note: "" });
      const body = JSON.parse(options.body);
      puts.push(body.strokes.length);
      return new Promise((resolve) => waiting.push(() => resolve(body)));
    };
    await render(<Board call={call} />);
    await click(document.getElementById("present-whiteboard"));
    await draw(100);
    await click(document.getElementById("present-board-save"));
    expect(puts).toEqual([1]);
    await draw(300);
    await act(async () => waiting.shift()());
    await settle(() => puts.length === 2);
    expect(puts).toEqual([1, 2]);
    await act(async () => waiting.shift()());
    expect(document.querySelectorAll("#board-surface polyline")).toHaveLength(2);
  });

  it("keeps the ink when the save fails or the teacher declines to clear", async () => {
    const call = (path, options) => (options ? Promise.reject(new Error("offline")) : Promise.resolve({ strokes: [], board_note: "" }));
    await render(<Board call={call} />);
    await click(document.getElementById("present-whiteboard"));
    await draw(100);
    await click(document.getElementById("present-board-save"));
    await settle(() => document.getElementById("board-problem"));
    vi.stubGlobal("confirm", () => false);
    await click(document.getElementById("present-board-clear"));
    expect(document.querySelectorAll("#board-surface polyline")).toHaveLength(1);
  });
});

describe("presentation keys", () => {
  it("does not blank the screen when the letter is typed into the board note", async () => {
    const puts = [];
    const state = { title: "课", safe_cover: false, step_count: 2, current_step_index: 0, steps: [{ step_id: "a", title: "一" }, { step_id: "b", title: "二" }], revealed_step_ids: [], revealed_substep_counts: {} };
    const call = async (path, options) => {
      if (path.endsWith("/board")) return { strokes: [], board_note: "" };
      if (options && options.method === "PUT") puts.push(JSON.parse(options.body));
      return state;
    };
    await render(<TeachingPresentPage sessionId="s-1" call={call} navigate={() => {}} />);
    await settle(() => document.getElementById("present-enter"));
    await click(document.getElementById("present-enter"));
    await settle(() => document.getElementById("present-whiteboard"));
    await click(document.getElementById("present-whiteboard"));
    const press = (target, key) => act(async () => { target.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true })); });
    puts.length = 0;
    await press(document.getElementById("board-note"), "b");
    expect(puts).toEqual([]);
    await press(document.body, "PageDown");
    expect(puts).toEqual([{ current_step_index: 1 }]);
  });
});

describe("recognition progress", () => {
  it("tells the page once when the run finishes and stops asking", async () => {
    vi.useFakeTimers();
    const onFinished = vi.fn();
    const call = vi.fn(async () => ({ run_id: "r-1", status: "succeeded", suggestions: [] }));
    await render(<AiPanel intakeId="i-1" call={call} initialRun={{ run_id: "r-1", status: "running" }} onFinished={onFinished} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(6000); });
    expect(onFinished).toHaveBeenCalledTimes(1);
    expect(call).toHaveBeenCalledTimes(1);
  });

  it("stops and offers to continue when the progress cannot be read", async () => {
    vi.useFakeTimers();
    const call = vi.fn(async () => { throw new Error("offline"); });
    await render(<AiPanel intakeId="i-1" call={call} initialRun={{ run_id: "r-1", status: "running" }} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(30000); });
    expect(call).toHaveBeenCalledTimes(5);
    expect(button("继续查看")).toBeTruthy();
  });
});

describe("parent page", () => {
  it("offers to reopen when the network is down", async () => {
    let down = true;
    vi.stubGlobal("fetch", async () => {
      if (down) throw new TypeError("Failed to fetch");
      return new Response(JSON.stringify({ status: "valid", needs_passcode: true }), { status: 200 });
    });
    await render(<MemoryRouter initialEntries={["/share/t-1"]}><Routes><Route path="/share/:token" element={<ParentSharePage />} /></Routes></MemoryRouter>);
    await settle(() => button("重新打开"));
    down = false;
    await click(button("重新打开"));
    await settle(() => button("解锁"));
  });
});

describe("admin people", () => {
  it("does nothing when the admin declines to archive or disable", async () => {
    vi.stubGlobal("confirm", () => false);
    const onArchive = vi.fn();
    const onDisable = vi.fn();
    await render(<><StudentList rows={[{ student_id: "s", external_id: "1", name: "甲" }]} onArchive={onArchive} /><TeacherList rows={[{ user_id: "t", username: "teacher", status: "active" }]} onDisable={onDisable} /></>);
    await click(button("归档"));
    await click(button("停用"));
    expect(onArchive).not.toHaveBeenCalled();
    expect(onDisable).not.toHaveBeenCalled();
  });

  it("keeps the new password in the form when the reset is refused", async () => {
    await render(<TeacherList rows={[{ user_id: "t", username: "teacher", status: "active" }]} onReset={async () => false} />);
    await click(button("重置密码"));
    const input = document.querySelector("input[type=password]");
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, "abcde12345");
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await click(button("确认保存"));
    expect(document.querySelector("input[type=password]").value).toBe("abcde12345");
  });
});
