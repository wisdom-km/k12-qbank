import { act } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AdminPage } from "../src/admin_page.jsx";
import { GradePhotos } from "../src/grade_photos.jsx";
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
