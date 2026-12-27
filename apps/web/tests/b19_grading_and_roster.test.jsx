import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { invalidateAcademicCache } from "../src/academic_subjects.js";
import { dropSession } from "../src/auth.js";
import { applyBranding, DEFAULT_BRAND } from "../src/branding.js";
import { GradePhotos } from "../src/grade_photos.jsx";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-b19" : null) },
    text: async () => JSON.stringify(body),
    blob: async () => new Blob([Uint8Array.from([1, 2, 3])], { type: "image/jpeg" }),
  };
}

const brand = { org_name: "番茄教育", org_slogan: "合成标语", has_logo: false, logo_url: null, updated_at: "2026-12-07T00:00:00Z" };
const schoolSession = {
  role: "teacher",
  display_name: "teacher-b19",
  csrf_token: "csrf-b19",
  user_id: "teacher-b19",
  student_roster_scope: "school",
};
const noneSession = {
  role: "teacher",
  display_name: "teacher-none",
  csrf_token: "csrf-none",
  user_id: "teacher-none",
  student_roster_scope: "none",
};
const academic = {
  role: "teacher",
  student_roster_scope: "school",
  max_grade_code: 9,
  enabled_subjects: ["math"],
};
const activeStudents = [
  { student_id: "s-live", external_id: "A001", name: "在读甲", class_name: "1班", grade_label: "七年级", status: "active", subject_ids: ["math"] },
];
const archivedStudents = [
  { student_id: "s-gone", external_id: "B002", name: "归档乙", class_name: "2班", grade_label: "八年级", status: "archived", subject_ids: ["math"] },
];
const summaryStudents = [
  { student_id: "stu-a", external_id: "202601", name: "合成甲", grade: "七年级", subject_id: "math", status: "active", confirmed_items: 1, wrong_items: 0, error_rate: 0, paper_count: 1 },
];

class FakeResizeObserver {
  constructor(callback) {
    this.callback = callback;
    FakeResizeObserver.latest = this;
  }

  observe() {}

  unobserve() {}

  disconnect() {}

  fire() {
    this.callback();
  }
}

let cleanup = () => {};

function installFetch(session) {
  vi.stubGlobal("fetch", vi.fn((path) => {
    const url = String(path);
    if (url === "/api/session") return Promise.resolve(jsonResponse(200, session));
    if (url === "/api/branding") return Promise.resolve(jsonResponse(200, brand));
    if (url === "/api/institution/academic") return Promise.resolve(jsonResponse(200, session.student_roster_scope === "none" ? { ...academic, student_roster_scope: "none", role: "teacher" } : academic));
    if (url.split("?")[0] === "/api/practice/papers") return Promise.resolve(jsonResponse(200, { count: 0, papers: [] }));
    if (url === "/api/students?status=active") return Promise.resolve(jsonResponse(200, { students: activeStudents }));
    if (url === "/api/students?status=archived") return Promise.resolve(jsonResponse(200, { students: archivedStudents }));
    if (url === "/api/practice/students/summary") return Promise.resolve(jsonResponse(200, { students: summaryStudents }));
    if (url.includes("/history")) {
      return Promise.resolve(jsonResponse(200, {
        student: summaryStudents[0],
        summary: { confirmed_items: 1, correct_items: 1, wrong_items: 0, error_rate: 0, confirmed_papers: 1, total_papers: 1, top_weak_lesson: null },
        weak_groups: [],
        wrong_questions: [],
        papers: [],
      }));
    }
    if (url.includes("/enrollment-events")) {
      return Promise.resolve(jsonResponse(200, { events: [{ event_id: "e1", event_type: "enrolled", grade_label: "七年级", class_name: "1班", occurred_at: "2026-09-01" }] }));
    }
    return Promise.resolve(jsonResponse(404, { code: "not_found", message: "not_found" }));
  }));
}

async function renderAt(path) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>,
    );
  });
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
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

function buttonNamed(text) {
  return [...document.querySelectorAll("button")].find((item) => item.textContent.includes(text));
}

function setValue(input, value) {
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
  setter.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
}

describe("batch b19 grading fit and roster", () => {
  beforeEach(() => {
    dropSession();
    applyBranding(DEFAULT_BRAND);
    invalidateAcademicCache();
    window.localStorage.clear();
    cleanup = () => {};
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    invalidateAcademicCache();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("fits a portrait original inside a wide frame and keeps the overlay on that box", async () => {
    vi.stubGlobal("ResizeObserver", FakeResizeObserver);
    URL.createObjectURL = vi.fn(() => "blob:photo-b19");
    URL.revokeObjectURL = vi.fn();
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse(200, {})));
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    await act(async () => {
      root.render(
        <GradePhotos
          paperId="paper-b19"
          call={async () => ({ pages: [{ page_no: 1, received: true, intake_id: "in-1" }] })}
          boxes={[{ page_no: 1, order_no: 1, box_no: 1, x: 0.1, y: 0.2, w: 0.3, h: 0.1, tone: "review" }]}
        />,
      );
    });
    cleanup = () => {
      act(() => root.unmount());
      host.remove();
    };
    await settle(() => host.querySelector("img"));
    const frame = host.querySelector("[data-photo-frame]");
    const image = host.querySelector("img");
    Object.defineProperty(frame, "clientWidth", { configurable: true, value: 1150 });
    Object.defineProperty(frame, "clientHeight", { configurable: true, value: 760 });
    Object.defineProperty(image, "naturalWidth", { configurable: true, value: 1200 });
    Object.defineProperty(image, "naturalHeight", { configurable: true, value: 1600 });
    await act(async () => {
      image.dispatchEvent(new Event("load"));
      FakeResizeObserver.latest.fire();
    });
    const box = host.querySelector("[data-photo-fit]");
    expect(box).toBeTruthy();
    expect(box.style.width).toBe("570px");
    expect(box.style.height).toBe("760px");
    expect(Number.parseFloat(box.style.width)).toBeLessThanOrEqual(1150);
    expect(Number.parseFloat(box.style.height)).toBeLessThanOrEqual(760);
    expect(box.querySelector("img").className).toContain("w-full");
    expect(box.querySelector("img").className).toContain("h-full");
    const mark = box.querySelector("[data-answer-box]");
    expect(mark).toBeTruthy();
    expect(mark.style.left).toBe("10%");
    expect(mark.style.top).toBe("20%");
  });

  it("keeps roster tools off the student history page", async () => {
    installFetch(schoolSession);
    await renderAt("/students");
    await settle(() => document.body.textContent.includes("合成甲"));
    expect(document.body.textContent).not.toContain("新增学生");
    expect(document.body.textContent).not.toContain("批量导入名册");
    expect(document.body.textContent).not.toContain("批量导入 (Excel / CSV)");
  });

  it("places 学生名册 under 学习报告 and highlights /roster", async () => {
    installFetch(schoolSession);
    await renderAt("/roster");
    await settle(() => document.body.textContent.includes("在读甲"));
    const labels = [...document.querySelectorAll('nav[aria-label="主导航"] a')].map((item) => item.textContent.trim());
    expect(labels).toEqual(["今日待办", "题库与组卷", "知识库", "备课与课次", "收卷与缺页", "AI 批改台", "错题中心", "学生学情", "学习报告", "学生名册"]);
    expect(labels.indexOf("学生名册")).toBe(labels.indexOf("学习报告") + 1);
    const roster = document.querySelector('nav[aria-label="主导航"] a[href="/roster"]');
    const study = [...document.querySelectorAll('nav[aria-label="主导航"] a')].find((item) => item.textContent.includes("学生学情"));
    expect(roster.getAttribute("aria-current")).toBe("page");
    expect(roster.className).toContain("bg-light-primary");
    expect(study.getAttribute("aria-current")).toBeNull();
    expect(document.querySelector('nav[aria-label="快捷导航"] .grid').className).toContain("grid-cols-5");
    expect(document.body.textContent).toContain("管理在读学生、学籍学科、批量导入名册与休学归档");
    expect(document.body.textContent).toContain("在读学生 (1)");
    expect(document.body.textContent).toContain("已休学归档 (1)");
    expect(document.body.textContent).toContain("在读甲");
    expect(document.querySelector('[aria-label="在读学生"]').textContent).not.toContain("归档乙");
    expect(document.querySelector('[aria-label="学生姓名"]')).toBeNull();
    expect(document.body.textContent).not.toContain("批量导入名册（Excel / CSV）");

    await act(async () => {
      buttonNamed("已休学归档").click();
    });
    expect(document.querySelector('[aria-label="已休学学生"]').textContent).toContain("归档乙");
    expect(document.querySelector('[aria-label="已休学学生"]').textContent).not.toContain("在读甲");

    await act(async () => {
      buttonNamed("在读学生").click();
    });
    const search = document.querySelector('[aria-label="搜学号、姓名或班级"]');
    await act(async () => {
      setValue(search, "2班");
    });
    expect(document.querySelector('[aria-label="在读学生"]').textContent).toContain("没有匹配的学生");
    await act(async () => {
      setValue(search, "A001");
    });
    expect(document.querySelector('[aria-label="在读学生"]').textContent).toContain("在读甲");

    await act(async () => {
      buttonNamed("+ 新增学生").click();
    });
    expect(document.querySelector('[aria-label="学生姓名"]')).toBeTruthy();
    expect(document.querySelector('[aria-label="搜学号、姓名或班级"]')).toBeNull();
    expect(document.querySelector('[aria-label="在读学生"]')).toBeNull();
    await act(async () => {
      buttonNamed("批量导入 (Excel / CSV)").click();
    });
    expect(document.body.textContent).toContain("批量导入名册（Excel / CSV）");
    expect(document.body.textContent).toContain("下载 Excel 模板");
    expect(document.querySelector('[aria-label="学生姓名"]')).toBeNull();
    expect(document.querySelector('[aria-label="在读学生"]')).toBeNull();

    await act(async () => {
      buttonNamed("名册列表").click();
    });
    const liveRow = [...document.querySelectorAll("li")].find((item) => item.textContent.includes("在读甲"));
    await act(async () => {
      [...liveRow.querySelectorAll("button")].find((item) => item.textContent.includes("学籍流水")).click();
    });
    await settle(() => document.body.textContent.includes("入学"));
    expect(document.querySelector('[aria-label="学籍流水"]').textContent).toContain("enrolled");
  });

  it("hides write controls when the roster scope is none", async () => {
    installFetch(noneSession);
    await renderAt("/roster");
    await settle(() => document.querySelector("h1") && document.querySelector("h1").textContent.includes("学生名册"));
    expect(buttonNamed("+ 新增学生")).toBeUndefined();
    expect(buttonNamed("批量导入 (Excel / CSV)")).toBeUndefined();
    expect(document.body.textContent).not.toContain("批量导入名册（Excel / CSV）");
    expect(document.querySelector('nav[aria-label="主导航"] a[href="/roster"]')).toBeNull();
    expect(document.body.textContent).not.toContain("在读名册暂时读不到");
  });
});
