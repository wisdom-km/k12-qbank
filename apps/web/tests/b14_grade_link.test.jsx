import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { GradePage } from "../src/grade_page.jsx";
import { expandBox } from "../src/grade_boxes.js";

let cleanup = () => {};

afterEach(() => {
  cleanup();
  cleanup = () => {};
  vi.unstubAllGlobals();
});

function item(orderNo, extra) {
  return {
    order_no: orderNo,
    question_type: "solution",
    stem: "计算",
    standard_answer: "2",
    page_no: extra.page_no || 1,
    intake_status: "received",
    stale: false,
    suggestion: extra.suggestion === undefined ? { verdict: "unsure", confidence: 0.2, needs_review: true, judged_by: "model", transcription: "", unreadable: true } : extra.suggestion,
    decision: extra.decision || null,
    boxes: extra.boxes || [],
  };
}

function review() {
  return {
    paper_id: "paper-b14",
    threshold: 0.6,
    confirmed: 1,
    total: 3,
    correct: 1,
    done: false,
    mismatch_pages: [],
    items: [
      item(1, { page_no: 1, boxes: [], suggestion: null }),
      item(2, {
        page_no: 2,
        boxes: [{ page_no: 2, box_no: 1, x: 0.2, y: 0.3, w: 0.4, h: 0.15, kind: "large" }],
      }),
      item(3, {
        page_no: 2,
        boxes: [{ page_no: 2, box_no: 1, x: 0.1, y: 0.1, w: 0.2, h: 0.1, kind: "large" }],
        suggestion: { verdict: "correct", confidence: 0.95, needs_review: false, judged_by: "local", transcription: "2", unreadable: false },
        decision: { verdict: "correct", source: "adopted", comment: "" },
      }),
    ],
  };
}

async function renderGrade() {
  vi.stubGlobal(
    "Image",
    class {
      set src(value) {
        this.current = value;
        queueMicrotask(() => this.onload && this.onload());
      }
      naturalWidth = 120;
      naturalHeight = 80;
    },
  );
  HTMLCanvasElement.prototype.getContext = () => ({ drawImage() {} });
  HTMLCanvasElement.prototype.toDataURL = () => "data:image/jpeg;base64,/9j/aa";
  URL.createObjectURL = () => "blob:b14";
  URL.revokeObjectURL = () => {};
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      status: 200,
      blob: async () => new Blob([Uint8Array.from([255, 216, 255, 217])], { type: "image/jpeg" }),
    })),
  );
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  const body = review();
  const call = async (path) => {
    if (String(path).endsWith("/review")) return body;
    if (String(path).endsWith("/intake")) {
      return {
        pages: [
          { page_no: 1, received: true, intake_id: "in-1" },
          { page_no: 2, received: true, intake_id: "in-2" },
        ],
      };
    }
    return { papers: [], students: [] };
  };
  await act(async () => {
    root.render(
      <MemoryRouter>
        <GradePage paperId="paper-b14" call={call} />
      </MemoryRouter>,
    );
  });
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
  await act(async () => {
    await Promise.resolve();
    await Promise.resolve();
  });
  return host;
}

describe("grade box linking", () => {
  it("switches the photo when a card asks to locate, and a box focuses that card", async () => {
    const host = await renderGrade();
    await act(async () => {
      await Promise.resolve();
    });
    const card2 = host.querySelector("#grade-card-2");
    expect(card2.textContent).not.toContain("作答区域特写");
    await act(async () => {
      [...card2.querySelectorAll("button")].find((node) => node.textContent === "定位到原图").click();
    });
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    const page2 = [...host.querySelectorAll('[role="tab"]')].find((node) => node.textContent.includes("第 2 页"));
    expect(page2.getAttribute("aria-selected")).toBe("true");
    const box = host.querySelector('[data-answer-box][data-order-no="2"]');
    expect(box).toBeTruthy();
    expect(box.getAttribute("data-selected")).toBe("true");
    expect(box.className).toContain("border-2");
    expect(box.className).toContain("border-light-primary");
    expect(host.querySelector("#grade-card-1").textContent).not.toContain("作答区域特写");
    expect(host.querySelector("#grade-card-1").textContent).not.toContain("定位到原图");
    await act(async () => {
      [...host.querySelectorAll('[role="tab"]')].find((node) => node.textContent.includes("第 2 页")).click();
    });
    await act(async () => {
      host.querySelector('[data-answer-box][data-order-no="3"]').click();
    });
    expect(host.querySelector("#grade-card-3").className).toContain("border-2");
    expect(host.querySelector("#grade-card-3").className).toContain("border-light-primary");
  });

  it("hides the close-up when a paper has no boxes", async () => {
    const host = await renderGrade();
    expect(host.querySelector("#grade-card-1").textContent).not.toContain("作答区域特写");
    expect(() => host.querySelector("#grade-card-1").textContent).not.toThrow();
  });

  it("expands a box and clamps the padding", () => {
    expect(expandBox({ x: 0.1, y: 0.2, w: 0.3, h: 0.4 })).toEqual({ x: 0.07, y: 0.18, w: 0.36, h: 0.44 });
    expect(expandBox({ x: 0, y: 0, w: 1, h: 1 })).toEqual({ x: 0, y: 0, w: 1, h: 1 });
  });
});
