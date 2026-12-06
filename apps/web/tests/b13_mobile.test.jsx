import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { IntakePanel } from "../src/intake_panel.jsx";
import { GradePhotos } from "../src/grade_photos.jsx";
import { LearningReportPage } from "../src/learning_report_page.jsx";
import { ParentSharePage } from "../src/parent_share_page.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-b13" : null) },
    text: async () => JSON.stringify(body),
  };
}

let cleanup = () => {};

async function renderNode(node) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(node);
  });
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
  return host;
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

function setValue(node, value) {
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
  setter.call(node, value);
  node.dispatchEvent(new Event("input", { bubbles: true }));
  node.dispatchEvent(new Event("change", { bubbles: true }));
}

describe("b13 mobile parity", () => {
  beforeEach(() => {
    cleanup = () => {};
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("keeps the grading photo compact and opens a fullscreen viewer", async () => {
    URL.createObjectURL = vi.fn(() => "blob:photo-b13");
    URL.revokeObjectURL = vi.fn();
    vi.stubGlobal("fetch", vi.fn(async () => ({
      ok: true,
      status: 200,
      blob: async () => new Blob([Uint8Array.from([1, 2, 3])], { type: "image/jpeg" }),
    })));
    const host = await renderNode(
      <GradePhotos paperId="paper-b13" call={async () => ({ pages: [{ page_no: 1, received: true, intake_id: "in-1" }] })} confirmed={7} total={9} />,
    );
    await settle(() => host.querySelector("img"));
    const frame = host.querySelector("[data-photo-frame]");
    expect(frame.className).toContain("max-h-[38vh]");
    expect(host.textContent).toContain("已确认 7/9");
    expect(host.querySelectorAll('[aria-label="放大"]').length).toBe(1);
    await act(async () => {
      [...host.querySelectorAll("button")].find((item) => item.textContent.includes("全屏看原图")).click();
    });
    const dialog = host.querySelector('[role="dialog"][aria-label="全屏看原图"]');
    expect(dialog).toBeTruthy();
    expect(dialog.querySelector("[data-photo-frame]")).toBeTruthy();
    await act(async () => {
      dialog.querySelector('[aria-label="放大"]').click();
    });
    expect(dialog.querySelector("[data-photo-frame]").className).toContain("overflow-x-scroll");
    expect(dialog.querySelector("[data-photo-frame]").className).toContain("overflow-y-scroll");
  });

  it("puts the capture card first in source order classes and stacks list cards", async () => {
    const host = await renderNode(
      <IntakePanel
        papers={[{
          paper_id: "paper-b13-intake",
          paper_title: "合成纸卷",
          printed_external_id: "ext-1",
          student_id: "stu-1",
          status: "已发放",
          page_count: 2,
          issued_on: "2026-12-06",
        }]}
        students={[{ student_id: "stu-1", name: "合成甲" }]}
        call={async () => ({
          page_count: 2,
          pages: [
            { page_no: 1, received: false },
            { page_no: 2, received: true, intake_id: "in-9", uploaded_at: "2026-12-06T02:03:00Z" },
          ],
        })}
      />,
    );
    await settle(() => host.textContent.includes("去批改"));
    const capture = host.querySelector("aside");
    const list = capture.previousElementSibling;
    expect(capture.className).toContain("order-1");
    expect(list.className).toContain("order-2");
    expect(host.textContent).toContain("拍照收卷");
    expect(host.textContent).toContain("从相册选图");
    expect(host.textContent).toContain("合成纸卷");
    expect(host.textContent).toContain("学号 ext-1 · 合成甲");
    const article = host.querySelector("article");
    expect(article.className).toContain("lg:flex-row");
    expect(article.className).not.toContain("sm:flex-row");
    expect([...host.querySelectorAll("a")].some((item) => item.textContent === "去批改")).toBe(true);
  });

  it("offers a mobile student selector and a scrolling subject row", async () => {
    vi.stubGlobal("fetch", vi.fn(async (path) => {
      const url = String(path);
      if (url.startsWith("/api/practice/reports/students")) {
        return jsonResponse(200, {
          students: [
            { student_id: "stu-a", external_id: "ext-a", name: "合成甲", latest_score: 80, delta: 1, teacher_rating: 70 },
            { student_id: "stu-b", external_id: "ext-b", name: "合成乙", latest_score: null, delta: null, teacher_rating: null },
          ],
        });
      }
      if (url.includes("/report")) {
        return jsonResponse(200, {
          student: { student_id: "stu-a", external_id: "ext-a", name: "合成甲", grade: "七年级", class_name: "1班" },
          subject_id: "math",
          trajectory: [],
          summary: { delta: null, latest_score: null, confirmed_items: 0, avg_paper_rate: null },
          abilities: { dimensions: [] },
          review: { teacher_rating: null, strengths: "", weaknesses: "", suggestions: "" },
          auto_summary: { strengths: "", weaknesses: "", suggestions: "" },
          available_terms: [{ term_key: "2026-autumn", label: "2026 秋" }],
          weak_points: [],
          prerequisites: [],
        });
      }
      return jsonResponse(404, { code: "not_found", message: "not_found" });
    }));
    const host = await renderNode(
      <MemoryRouter initialEntries={["/reports/stu-a"]}>
        <Routes>
          <Route path="/reports/:studentId" element={<LearningReportPage />} />
        </Routes>
      </MemoryRouter>,
    );
    await settle(() => host.querySelector('[aria-label="当前学生"]'));
    const picker = host.querySelector('[aria-label="当前学生"]');
    expect([...picker.options].map((item) => item.textContent)).toEqual(["选择学生", "ext-a · 合成甲", "ext-b · 合成乙"]);
    const subjects = host.querySelector('[aria-label="学科切换"]');
    expect(subjects.className).toContain("overflow-x-auto");
    expect(subjects.className).toContain("no-scrollbar");
    expect(host.textContent).toContain("单学期");
    expect(host.querySelector('[aria-label="选择学期"]')).toBeTruthy();
  });

  it("draws the parent unlock boxes and the report cards", async () => {
    vi.stubGlobal("fetch", vi.fn(async (path, init) => {
      const url = String(path);
      expect(init && init.credentials).toBe("omit");
      if (url.endsWith("/meta")) {
        return jsonResponse(200, { org_name: "合成机构", org_slogan: "合成标语", status: "valid", needs_passcode: true });
      }
      const payload = JSON.parse(init.body);
      if (payload.passcode !== "2468") return jsonResponse(400, { code: "passcode_rejected", message: "访问码不正确" });
      return jsonResponse(200, {
        brand: { org_name: "合成机构", org_slogan: "合成标语" },
        student_label: "学号 ext-a",
        subject_name: "数学",
        period_label: "2026 秋",
        summary: { confirmed_items: 4, avg_paper_rate: 80, delta: 3 },
        trajectory: [{ title: "纸卷一", date: "2026-10-01", pct_score: 70, source: "paper" }],
        abilities: ["concept", "calculation", "reasoning", "presentation", "reading", "application"].map((key, index) => ({
          key,
          label: ["概念基础", "运算准确", "逻辑思维", "解答规范", "读题审题", "综合应用"][index],
          score: 60,
        })),
        review: { strengths: "计算稳定", weaknesses: "审题偏快", suggestions: "先列条件" },
        weak_points: [{ name: "二次函数" }],
        prerequisites: [{ prerequisite_name: "因式分解", hint: "先复习因式分解" }],
      });
    }));
    const host = await renderNode(
      <MemoryRouter initialEntries={["/share/tok-b13"]}>
        <Routes>
          <Route path="/share/:token" element={<ParentSharePage />} />
        </Routes>
      </MemoryRouter>,
    );
    await settle(() => host.querySelector("input[name=passcode]"));
    expect(host.querySelectorAll('[aria-hidden="true"] span').length).toBeGreaterThanOrEqual(4);
    expect(host.textContent).not.toContain("题库与组卷");
    setValue(host.querySelector("input[name=passcode]"), "0000");
    await act(async () => {
      host.querySelector("form").requestSubmit();
    });
    await settle(() => host.textContent.includes("访问码不正确"));
    expect(host.querySelector('[role="alert"]')).toBeTruthy();
    setValue(host.querySelector("input[name=passcode]"), "2468");
    await act(async () => {
      host.querySelector("form").requestSubmit();
    });
    await settle(() => host.textContent.includes("优势亮点"));
    expect(host.textContent).toContain("薄弱环节");
    expect(host.textContent).toContain("改进建议");
    expect(host.textContent).toContain("较首次变化");
    expect(host.textContent).toContain("已确认");
    expect(host.textContent).toContain("正确率");
    expect(host.textContent).not.toContain("题库与组卷");
  });
});
