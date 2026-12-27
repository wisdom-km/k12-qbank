import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { GradePage } from "../src/grade_page.jsx";
import { IntakePanel } from "../src/intake_panel.jsx";

const PAPER = "paper-m01b";
const OWNED = "这张照片已归属其他试卷或页面，请核对归属";
const DUPLICATE = "这张照片已收过，未重复入库";
const MISSING = "缺作答照片，请先收卷后再批改";

const papers = [
  {
    paper_id: PAPER,
    printed_external_id: "synth-m01b",
    issued_on: "2026-12-13",
    page_count: 1,
    student_id: "student-hidden-m01b",
  },
];

let cleanup = () => {};

afterEach(() => {
  cleanup();
  cleanup = () => {};
});

function item(extra) {
  return {
    order_no: 1,
    question_type: "solution",
    stem: "计算：(-3)+5",
    standard_answer: "2",
    page_no: 1,
    intake_status: "received",
    stale: false,
    suggestion: null,
    decision: null,
    ...extra,
  };
}

function review(row) {
  return {
    paper_id: PAPER,
    student_id: "student-hidden-m01b",
    threshold: 0.6,
    confirmed: row.decision ? 1 : 0,
    total: 1,
    correct: 0,
    done: false,
    mismatch_pages: [],
    items: [row],
  };
}

async function renderGrade(row) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  const body = review(row);
  await act(async () => {
    root.render(
      <MemoryRouter>
        <GradePage paperId={PAPER} call={async () => body} />
      </MemoryRouter>,
    );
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

async function renderShot(call) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(
      <MemoryRouter>
        <IntakePanel
          papers={papers}
          call={call}
          initialShots={[
            {
              id: "shot-m01b",
              thumb: "",
              blob: new Blob([Uint8Array.from([255, 216, 255, 217])], { type: "image/jpeg" }),
              payload: PAPER + "#1",
              paperId: PAPER,
              pageNo: 1,
              phase: "ready",
              note: "",
            },
          ]}
        />
      </MemoryRouter>,
    );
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

function buttonNamed(host, label) {
  return [...host.querySelectorAll("button")].find((node) => node.textContent === label);
}

describe("D01 photo gate", () => {
  it("disables manual grading when the item has no received photo", async () => {
    const host = await renderGrade(item({ intake_status: "missing" }));
    const manual = buttonNamed(host, "写评语");
    expect(manual).toBeTruthy();
    expect(manual.disabled).toBe(true);
    expect(host.textContent).toContain(MISSING);
    await act(async () => {
      manual.click();
    });
    expect(host.querySelector('[aria-label="评语"]')).toBeNull();
    expect([...host.querySelectorAll("[data-verdict]")].every((node) => node.disabled)).toBe(true);
  });

  it("keeps manual grading available when the item photo is received", async () => {
    const host = await renderGrade(item({ intake_status: "received" }));
    const manual = buttonNamed(host, "写评语");
    expect(manual).toBeTruthy();
    expect(manual.disabled).toBe(false);
    expect(host.textContent).not.toContain(MISSING);
    await act(async () => {
      manual.click();
    });
    expect(host.querySelector('[aria-label="评语"]')).toBeTruthy();
    expect([...host.querySelectorAll("[data-verdict]")].map((node) => node.disabled)).toEqual([false, false, false, false]);
  });

  it("shows the saved decision when a historical grade has no photo", async () => {
    const host = await renderGrade(
      item({
        intake_status: "missing",
        decision: { verdict: "incorrect", source: "manual", comment: "步骤未写完" },
      }),
    );
    expect(host.textContent).toContain("老师已确认 · 错");
    expect(host.textContent).toContain("步骤未写完");
    await act(async () => {
      host.querySelector("article").click();
    });
    expect(host.querySelector("[data-verdict]")).toBeNull();
    expect(buttonNamed(host, "写评语")).toBeUndefined();
    expect(host.textContent).not.toContain(MISSING);
  });
});

describe("intake ownership notes", () => {
  it("shows the Chinese ownership note when the upload is refused", async () => {
    const host = await renderShot((path, options) => {
      if (options && options.method === "PUT") {
        const error = new Error("owned");
        error.code = "intake_ownership_conflict";
        return Promise.reject(error);
      }
      return Promise.resolve({ paper_id: PAPER, page_count: 1, pages: [{ page_no: 1, received: false }] });
    });
    expect(host.textContent).toContain(OWNED);
    expect(host.textContent).not.toContain("intake_ownership_conflict");
    expect(host.textContent).not.toContain("student-hidden-m01b");
  });

  it("shows the Chinese duplicate note when the same photo is already stored", async () => {
    const host = await renderShot((path, options) => {
      if (options && options.method === "PUT") {
        return Promise.resolve({
          intake_id: "intake-m01b",
          paper_id: PAPER,
          page_no: 1,
          file_id: "file-m01b",
          duplicate: true,
        });
      }
      return Promise.resolve({ paper_id: PAPER, page_count: 1, pages: [] });
    });
    expect(host.textContent).toContain(DUPLICATE);
    expect(host.textContent).not.toContain("duplicate");
    expect(host.textContent).not.toContain("intake_ownership_conflict");
  });
});
