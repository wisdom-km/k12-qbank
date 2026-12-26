import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { AppShell } from "../src/app_shell.jsx";
import { dropSession, login } from "../src/auth.js";
import { GradingHub } from "../src/grading_hub.jsx";
import { IntakePage } from "../src/intake_page.jsx";
import { IntakePanel } from "../src/intake_panel.jsx";
import { setGradingBadge, setIntakeBadge } from "../src/nav_state.js";

const INTAKE = /\/api\/practice\/papers\/[^/?]+\/intake$/;

function jsonResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: () => null },
    text: async () => JSON.stringify(body),
  };
}

function paper(index) {
  const id = "p" + String(index).padStart(4, "0");
  return {
    paper_id: id,
    status: "已发放",
    issued_on: "2026-12-01",
    page_count: 2,
    received_pages: 1,
    missing_pages: 1,
    has_received: true,
    recheck_count: 0,
    printed_external_id: "n" + index,
    student_id: "student-hidden-m03a",
  };
}

function intakePaths(calls) {
  return calls.filter((path) => INTAKE.test(String(path)));
}

let cleanup = () => {};

beforeEach(() => {
  dropSession();
  setIntakeBadge(0);
  setGradingBadge(0);
  vi.stubGlobal("ResizeObserver", class {
    observe() {}
    unobserve() {}
    disconnect() {}
  });
  cleanup = () => {};
});

afterEach(() => {
  cleanup();
  cleanup = () => {};
  dropSession();
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
});

async function render(node) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(node);
  });
  await act(async () => {
    await Promise.resolve();
    await Promise.resolve();
  });
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
  return host;
}

describe("m03a paper screens do not fan out intake", () => {
  it("reads nav badges from one list call and never requests each paper", async () => {
    const seen = [];
    vi.stubGlobal("fetch", vi.fn(async (path) => {
      const url = String(path);
      seen.push(url);
      if (url === "/api/login" || url === "/api/session") {
        return jsonResponse({
          csrf_token: "csrf-m03a",
          role: "teacher",
          user_id: "teacher-m03a",
          username: "teacher-m03a",
          student_roster_scope: "own",
        });
      }
      if (url === "/api/branding") {
        return jsonResponse({ org_name: "番茄教育", org_slogan: "", has_logo: false, logo_url: "" });
      }
      if (url.startsWith("/api/practice/papers?")) {
        return jsonResponse({
          count: 1,
          papers: [paper(0)],
          total: 100,
          limit: 1,
          offset: 0,
          has_more: true,
          nav_badges: { grading_ready_papers: 7, intake_missing_papers: 3, recheck_papers: 1 },
        });
      }
      return jsonResponse({});
    }));
    await login("teacher-m03a", "pw");
    const host = await render(
      <MemoryRouter>
        <AppShell><p>desk</p></AppShell>
      </MemoryRouter>,
    );
    const intake = [...host.querySelectorAll("a")].find((item) => item.textContent.includes("收卷与缺页"));
    const grade = [...host.querySelectorAll("a")].find((item) => item.textContent.includes("AI 批改台"));
    expect(intake.textContent).toContain("3");
    expect(grade.textContent).toContain("7");
    expect(seen.filter((url) => url.startsWith("/api/practice/papers?"))).toHaveLength(1);
    expect(intakePaths(seen)).toHaveLength(0);
  });

  it("opens only the active paper intake from a hundred-paper grading list", async () => {
    const seen = [];
    const page = Array.from({ length: 30 }, (_, index) => paper(index));
    const call = (path) => {
      const url = String(path);
      seen.push(url);
      if (url.startsWith("/api/practice/papers?")) {
        return Promise.resolve({
          count: page.length,
          papers: page,
          total: 100,
          limit: 30,
          offset: 0,
          has_more: true,
          nav_badges: { grading_ready_papers: 100, intake_missing_papers: 40, recheck_papers: 2 },
        });
      }
      if (INTAKE.test(url)) return Promise.resolve({ page_count: 2, pages: [] });
      if (url.endsWith("/review")) return Promise.resolve({ paper_id: "p0000", items: [] });
      if (url === "/api/students") return Promise.resolve({ students: [] });
      return Promise.resolve({});
    };
    await render(
      <MemoryRouter>
        <GradingHub call={call} />
      </MemoryRouter>,
    );
    expect(seen.filter((url) => url.startsWith("/api/practice/papers?"))).toEqual([
      "/api/practice/papers?limit=30&offset=0",
      "/api/practice/papers?limit=30&offset=0&intake_filter=to_grade",
    ]);
    expect(intakePaths(seen)).toEqual(["/api/practice/papers/p0000/intake"]);
  });

  it("requests intake for the selected paper only", async () => {
    const seen = [];
    const rows = Array.from({ length: 100 }, (_, index) => paper(index));
    const call = (path) => {
      const url = String(path);
      seen.push(url);
      if (INTAKE.test(url)) return Promise.resolve({ page_count: 2, pages: [{ page_no: 1, received: true }, { page_no: 2, received: false }] });
      return Promise.resolve({});
    };
    const host = await render(
      <MemoryRouter>
        <IntakePanel papers={rows} call={call} students={[]} serverFilter filter="missing" badgeCount={40} />
      </MemoryRouter>,
    );
    expect(host.textContent).toContain("学号 n0");
    expect(intakePaths(seen)).toEqual(["/api/practice/papers/p0000/intake"]);
  });

  it("keeps the intake desk to one page plus the selected paper at a thousand-paper scale", async () => {
    const seen = [];
    const rows = Array.from({ length: 30 }, (_, index) => paper(index));
    vi.stubGlobal("fetch", vi.fn(async (path) => {
      const url = String(path);
      seen.push(url);
      if (url === "/api/students") return jsonResponse({ students: [] });
      if (url.startsWith("/api/practice/papers?")) {
        return jsonResponse({
          count: rows.length,
          papers: rows,
          total: 1000,
          limit: 30,
          offset: 0,
          has_more: true,
          nav_badges: { grading_ready_papers: 1000, intake_missing_papers: 400, recheck_papers: 10 },
        });
      }
      if (INTAKE.test(url)) {
        return jsonResponse({ page_count: 2, pages: [{ page_no: 1, received: true }, { page_no: 2, received: false }] });
      }
      return jsonResponse({});
    }));
    const host = await render(
      <MemoryRouter>
        <IntakePage />
      </MemoryRouter>,
    );
    expect(host.textContent).toContain("学号 n0");
    expect(seen.filter((url) => url.startsWith("/api/practice/papers?"))).toHaveLength(1);
    expect(seen.some((url) => url.includes("limit=30") && url.includes("intake_filter=missing"))).toBe(true);
    expect(intakePaths(seen)).toEqual(["/api/practice/papers/p0000/intake"]);
  });

  it("shows exact missing pages for papers that were not selected", async () => {
    const seen = [];
    const rows = [
      {
        ...paper(0),
        missing_pages: 0,
        missing_page_nos: [],
        received_pages: 2,
        latest_uploaded_at: "2026-12-01T00:00:00Z",
      },
      {
        ...paper(1),
        missing_page_nos: [2],
        latest_uploaded_at: "2026-12-14T08:00:00Z",
      },
      {
        ...paper(2),
        missing_page_nos: [1],
        latest_uploaded_at: "2026-12-14T09:30:00Z",
      },
      {
        ...paper(3),
        page_count: 3,
        received_pages: 1,
        missing_pages: 2,
        missing_page_nos: [1, 3],
        latest_uploaded_at: "2026-12-14T10:00:00Z",
      },
    ];
    const call = (path) => {
      const url = String(path);
      seen.push(url);
      if (INTAKE.test(url)) {
        return Promise.resolve({
          page_count: 2,
          pages: [
            { page_no: 1, received: true, uploaded_at: "2026-12-01T00:00:00Z" },
            { page_no: 2, received: true, uploaded_at: "2026-12-01T01:00:00Z" },
          ],
        });
      }
      return Promise.resolve({});
    };
    const host = await render(
      <MemoryRouter>
        <IntakePanel papers={rows} call={call} students={[]} serverFilter filter="missing" badgeCount={3} />
      </MemoryRouter>,
    );
    expect(host.textContent).toContain("缺第 2 页");
    expect(host.textContent).toContain("缺第 1 页");
    expect(host.textContent).toContain("缺第 1、3 页");
    expect(host.textContent).not.toContain("缺 1 页");
    expect(host.textContent).not.toContain("缺 2 页");
    expect(host.textContent).toContain("2026-12-14 16:00:00");
    expect(host.textContent).toContain("2026-12-14 17:30:00");
    expect(host.textContent).toContain("2026-12-14 18:00:00");
    expect(intakePaths(seen).length).toBeLessThanOrEqual(1);
    expect(intakePaths(seen)).toEqual(["/api/practice/papers/p0000/intake"]);
  });
});
