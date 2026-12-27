import { act } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { HandoverPanel } from "../src/admin_handover.jsx";
import { AdminPage } from "../src/admin_page.jsx";
import { GradePhotos } from "../src/grade_photos.jsx";
import { TeachingPresentPage } from "../src/teaching_present_page.jsx";
import { focusAdminView, getAdminView, resetAdminView } from "../src/nav_state.js";

let cleanup = () => {};

afterEach(() => {
  cleanup();
  cleanup = () => {};
  resetAdminView();
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

async function render(node) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => root.render(<MemoryRouter>{node}</MemoryRouter>));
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
  throw new Error(document.body.textContent.slice(0, 600));
}

function emptyServer() {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ items: [], teachers: [], students: [], grants: [], subjects: [] }), { status: 200, headers: { "content-type": "application/json" } })));
}

describe("administrator desk", () => {
  it("shows one people group at a time and keeps a half-typed form when the group changes", async () => {
    emptyServer();
    focusAdminView("people");
    await render(<AdminPage />);
    await settle(() => document.querySelector('[data-people="teachers"]'));
    const name = document.querySelector('input[name="teacher-username"]');
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    await act(async () => {
      setter.call(name, "li-laoshi");
      name.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await act(async () => document.querySelector('[data-people="students"]').click());
    expect(document.querySelector('[data-people="students"]').getAttribute("aria-pressed")).toBe("true");
    expect(name.closest(".hidden")).toBeTruthy();
    await act(async () => document.querySelector('[data-people="teachers"]').click());
    expect(name.closest(".hidden")).toBeNull();
    expect(name.value).toBe("li-laoshi");
  });

  it("returns to the same desk when the page is refreshed", async () => {
    focusAdminView("people");
    vi.resetModules();
    const fresh = await import("../src/nav_state.js");
    expect(getAdminView()).toBe("people");
    expect(fresh.getAdminView()).toBe("people");
  });
});

describe("paper switcher", () => {
  it("names the student when the paper carries no printed number", async () => {
    const call = async () => ({ pages: [] });
    const papers = [
      { paper_id: "paper-aaaa1111", student_id: "stu-internal-1", paper_title: "周练" },
      { paper_id: "paper-bbbb2222", student_id: "stu-internal-2", paper_title: "周练" },
    ];
    const roster = [{ student_id: "stu-internal-1", external_id: "S01", name: "林一" }, { student_id: "stu-internal-2", external_id: "S02", name: "周二" }];
    await render(<GradePhotos paperId="paper-aaaa1111" call={call} papers={papers} roster={roster} onSwitch={() => {}} />);
    await settle(() => document.querySelector("select option"));
    const text = [...document.querySelectorAll("select option")].map((item) => item.textContent).join("|");
    expect(text).toContain("S01 · 林一 · 周练");
    expect(text).not.toContain("stu-internal");
  });
});

describe("handing students to another teacher", () => {
  it("says how many ungraded papers move along and sends that choice", async () => {
    const sent = [];
    vi.stubGlobal("fetch", vi.fn(async (path, options) => {
      sent.push([path, JSON.parse(options.body)]);
      const body = path.endsWith("/preview") ? { open_papers: 3 } : { count: 1, papers_moved: 3 };
      return new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
    }));
    await render(
      <HandoverPanel
        teachers={[{ user_id: "t1", username: "wang" }, { user_id: "t2", username: "li" }]}
        students={[]}
        grants={[{ teacher_id: "t1", student_id: "s1", subject_id: "math" }]}
      />,
    );
    await choose("源老师", "t1");
    await choose("移交学科", "math");
    await choose("目标老师", "t2");
    await settle(() => document.body.textContent.includes("把 3 份没批完的卷一起交给目标老师"));
    await act(async () => button("移交 1 名学生").click());
    await settle(() => document.body.textContent.includes("3 份没批完的卷已交给目标老师"));
    const [path, body] = sent[sent.length - 1];
    expect(path).toBe("/api/admin/grants/handover");
    expect(body.move_open_papers).toBe(true);
  });
});

describe("projection on a weak network", () => {
  const slide = (index) => ({
    title: "公开课", safe_cover: false, step_count: 2, current_step_index: index, zoom_percent: 100,
    revealed_step_ids: [], revealed_substep_counts: {},
    steps: [1, 2].map((n) => ({ step_id: "s" + n, step_type: "note", title: "第" + n + "页", public_content: "", substeps: { items: [], total_substeps: 0 } })),
  });

  async function show(failures) {
    vi.useFakeTimers();
    let left = 0;
    const call = vi.fn(async (_path, options) => {
      if (options && left > 0) {
        left -= 1;
        throw failures[failures.length - left - 1];
      }
      return slide(options ? JSON.parse(options.body).current_step_index || 0 : 0);
    });
    await render(<TeachingPresentPage sessionId="x" call={call} />);
    await act(async () => document.querySelector("#present-enter").click());
    left = failures.length;
    await act(async () => document.querySelector("#present-next").click());
    return call;
  }

  afterEach(() => vi.useRealTimers());
  const dropped = () => Object.assign(new Error("x"), { status: 0 });

  it("keeps the slide and moves on when the line comes back", async () => {
    await show([dropped(), dropped()]);
    expect(document.querySelector("#present-slide").textContent).toContain("第1页");
    expect(document.querySelector("#present-waiting")).toBeTruthy();
    await act(async () => vi.advanceTimersByTimeAsync(2100));
    expect(document.querySelector("#present-slide").textContent).toContain("第2页");
    expect(document.querySelector("#present-waiting")).toBeNull();
  });

  it("returns to the cover and says why when the third try fails", async () => {
    await show([dropped(), dropped(), dropped()]);
    await act(async () => vi.advanceTimersByTimeAsync(2100));
    expect(document.querySelector("#present-slide")).toBeNull();
    expect(document.querySelector("#present-notice").textContent).toContain("网络断开");
  });

  it("does not try again when the server refuses", async () => {
    await show([Object.assign(new Error("x"), { status: 403 })]);
    expect(document.querySelector("#present-cover")).toBeTruthy();
  });
});

function button(text) {
  return [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === text);
}

async function choose(label, value) {
  const select = document.querySelector('select[aria-label="' + label + '"]');
  await act(async () => {
    select.value = value;
    select.dispatchEvent(new Event("change", { bubbles: true }));
  });
}
