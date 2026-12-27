import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import jsQR from "jsqr";
import fixture from "./fixtures/qr_synth.json";
import { call as apiCall, dropSession, login } from "../src/auth.js";
import { decodeQr } from "../src/intake_decode.js";
import { IntakePanel, formatUploaded } from "../src/intake_panel.jsx";

const PAYLOAD = fixture.payload;

function raster(modules, moduleSize, quiet) {
  const count = modules.length;
  const span = count + quiet * 2;
  const width = span * moduleSize;
  const data = new Uint8ClampedArray(width * width * 4);
  for (let y = 0; y < width; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const col = Math.floor(x / moduleSize) - quiet;
      const row = Math.floor(y / moduleSize) - quiet;
      const dark = row >= 0 && col >= 0 && row < count && col < count && modules[row][col] === 1;
      const offset = (y * width + x) * 4;
      const value = dark ? 0 : 255;
      data[offset] = value;
      data[offset + 1] = value;
      data[offset + 2] = value;
      data[offset + 3] = 255;
    }
  }
  return { data, width };
}

function withNoise(data) {
  const copy = new Uint8ClampedArray(data);
  for (let index = 0; index < copy.length; index += 4) {
    const delta = (index / 4) % 5 - 2;
    copy[index] = clamp(copy[index] + delta);
    copy[index + 1] = clamp(copy[index + 1] + delta);
    copy[index + 2] = clamp(copy[index + 2] + delta);
  }
  return copy;
}

function clamp(value) {
  return Math.max(0, Math.min(255, value));
}

const papers = [
  {
    paper_id: "paper-synth-r5",
    printed_external_id: "synth-0001",
    issued_on: "2026-11-24",
    page_count: 2,
    status: "已发放",
    student_id: "student-hidden-r5",
  },
];

let cleanup = () => {};

afterEach(() => {
  cleanup();
  cleanup = () => {};
  dropSession();
  vi.unstubAllGlobals();
});

function jsonResponse(body) {
  return {
    ok: true,
    status: 200,
    headers: { get: () => null },
    text: async () => JSON.stringify(body),
  };
}

async function renderPanel(shots, call, options = {}) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(
      <IntakePanel
        papers={options.papers || papers}
        call={call}
        initialShots={shots}
        onPapersChanged={options.onPapersChanged}
      />,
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

describe("intake qr", () => {
  it("decodes a scaled synth matrix with a quiet zone", () => {
    const image = raster(fixture.modules, 4, 4);
    const hit = jsQR(image.data, image.width, image.width);
    expect(hit && hit.data).toBe(PAYLOAD);
    expect(decodeQr(image.data, image.width, image.width)).toBe(PAYLOAD);
  });

  it("decodes a smaller module size with a little noise", () => {
    const image = raster(fixture.modules, 2, 4);
    const noisy = withNoise(image.data);
    const hit = jsQR(noisy, image.width, image.width);
    expect(hit && hit.data).toBe(PAYLOAD);
  });
});

describe("intake panel", () => {
  it("shows 未识别 and the manual paper and page picks", async () => {
    const host = await renderPanel(
      [
        {
          id: "shot-unread",
          thumb: "",
          blob: null,
          payload: "",
          paperId: "",
          pageNo: 0,
          phase: "unread",
          note: "",
        },
      ],
      async (path) => {
        if (String(path).endsWith("/intake")) {
          return {
            paper_id: "paper-synth-r5",
            page_count: 2,
            pages: [
              { page_no: 1, received: false },
              { page_no: 2, received: true, located_by: "manual", uploaded_at: "2026-11-24T00:00:00Z", intake_id: "intake-synth" },
            ],
          };
        }
        return {};
      },
    );
    const text = host.textContent;
    expect(text).toContain("未识别");
    expect(text).toContain("选择卷");
    expect(text).toContain("选择页");
    expect(text).toContain("学号 synth-0001");
    expect(text).toContain("缺第 1 页");
    expect(text).not.toContain("student-hidden-r5");
    const grade = host.querySelector('a[href="/papers/paper-synth-r5/grade"]');
    expect(grade && grade.textContent).toBe("去批改");
  });

  it("shows the student number and page when the code matches an issued paper", async () => {
    const host = await renderPanel(
      [
        {
          id: "shot-read",
          thumb: "",
          blob: null,
          payload: "paper-synth-r5#1",
          paperId: "paper-synth-r5",
          pageNo: 1,
          phase: "done",
          note: "",
        },
      ],
      async () => ({ paper_id: "paper-synth-r5", page_count: 2, pages: [] }),
    );
    expect(host.textContent).toContain("学号 synth-0001，第 1 / 2 页");
    expect(host.textContent).not.toContain("student-hidden-r5");
  });

  it("asks 替换吗 when the page was already received", async () => {
    const host = await renderPanel(
      [
        {
          id: "shot-replace",
          thumb: "",
          blob: new Blob([Uint8Array.from([1, 2, 3])], { type: "image/jpeg" }),
          payload: "paper-synth-r5#1",
          paperId: "paper-synth-r5",
          pageNo: 1,
          phase: "ready",
          note: "",
        },
      ],
      (path, options) => {
        if (options && options.method === "PUT") {
          const error = new Error("page");
          error.code = "page_already_received";
          return Promise.reject(error);
        }
        return Promise.resolve({
          paper_id: "paper-synth-r5",
          page_count: 2,
          pages: [{ page_no: 1, received: true }, { page_no: 2, received: false }],
        });
      },
    );
    expect(host.textContent).toContain("替换吗");
    const button = [...host.querySelectorAll("button")].find((item) => item.textContent === "替换");
    expect(button).toBeTruthy();
    expect(host.textContent).not.toContain("student-hidden-r5");
  });

  it("shows the newest received page first, with a short code and a grade link", async () => {
    const older = "2026-11-01T00:00:00Z";
    const newer = "2026-12-02T03:04:00Z";
    const host = await renderPanel([], async () => ({
      paper_id: "received-sort-p3a",
      page_count: 2,
      pages: [
        { page_no: 1, received: true, intake_id: "intake-old", uploaded_at: older },
        { page_no: 2, received: true, intake_id: "intake-new", uploaded_at: newer },
      ],
    }), {
      papers: [
        {
          paper_id: "received-sort-p3a",
          printed_external_id: "synth-0008",
          issued_on: "2026-11-24",
          page_count: 2,
          status: "已发放",
          student_id: "student-hidden-sort",
        },
      ],
    });
    await act(async () => {
      [...host.querySelectorAll("button")].find((item) => item.textContent === "已收齐").click();
    });
    const shown = host.textContent;
    expect(shown).toContain("学号 synth-0008");
    expect(shown).toContain("#received");
    expect(shown).toContain(formatUploaded(newer));
    expect(shown).toContain(formatUploaded(older));
    expect(shown.indexOf(formatUploaded(newer))).toBeLessThan(shown.indexOf(formatUploaded(older)));
    expect(shown).not.toContain("student-hidden-sort");
    const grade = [...host.querySelectorAll("a")].find((item) => item.textContent === "去批改");
    expect(grade && grade.getAttribute("href")).toBe("/papers/received-sort-p3a/grade");
  });

  it("filters unissued papers and deletes an empty issued paper after a second click", async () => {
    const rows = [
      {
        paper_id: "issued-open-p3a",
        printed_external_id: "synth-0002",
        issued_on: "2026-11-24",
        page_count: 2,
        received_pages: 1,
        status: "已发放",
        student_id: "student-hidden-open",
      },
      {
        paper_id: "issued-empty-p3a",
        printed_external_id: "synth-0003",
        issued_on: "2026-11-20",
        page_count: 1,
        received_pages: 0,
        status: "已发放",
        student_id: "student-hidden-empty",
      },
      {
        paper_id: "draft-empty-p3a",
        printed_external_id: "synth-0004",
        issued_on: "2026-11-18",
        page_count: 1,
        status: "可打印",
        student_id: "student-hidden-draft",
      },
    ];
    const seen = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path, options) => {
        const method = String((options && options.method) || "GET").toUpperCase();
        seen.push({ path: String(path), method, headers: (options && options.headers) || {} });
        if (path === "/api/login") return jsonResponse({ csrf_token: "csrf-p3a", role: "teacher" });
        if (method === "DELETE") return jsonResponse({ paper_id: "issued-empty-p3a", deleted: true });
        return jsonResponse({
          page_count: String(path).includes("issued-open") ? 2 : 1,
          pages: String(path).includes("issued-open")
            ? [
                { page_no: 1, received: true, intake_id: "intake-open", uploaded_at: "2026-11-24T01:00:00Z" },
                { page_no: 2, received: false },
              ]
            : [{ page_no: 1, received: false }],
        });
      }),
    );
    await login("teacher-synth", "synth-secret");
    let refreshed = 0;
    const host = await renderPanel([], apiCall, {
      papers: rows,
      onPapersChanged: () => {
        refreshed += 1;
      },
    });
    expect(host.textContent).toContain("学号 synth-0002");
    expect(host.textContent).toContain("#issued-o");
    expect(host.textContent).toContain("2026-11-24");
    expect(host.textContent).toContain("已发放");
    expect(host.textContent).toContain("缺第 2 页");
    expect(host.textContent).toContain("学号 synth-0003");
    expect(host.textContent).not.toContain("学号 synth-0004");
    expect(host.textContent).not.toContain("student-hidden-draft");
    const deletes = () => [...host.querySelectorAll("button")].filter((item) => item.textContent === "删除这份空卷");
    expect(deletes()).toHaveLength(0);
    await act(async () => {
      [...host.querySelectorAll("article")].find((item) => item.textContent.includes("synth-0003")).click();
    });
    expect(deletes()).toHaveLength(1);
    await act(async () => {
      deletes()[0].click();
    });
    expect(seen.filter((row) => row.method === "DELETE")).toHaveLength(0);
    const again = [...host.querySelectorAll("button")].find((item) => item.textContent === "再点一次确认删除");
    expect(again).toBeTruthy();
    await act(async () => {
      again.click();
      await Promise.resolve();
      await Promise.resolve();
    });
    const deleted = seen.find((row) => row.method === "DELETE");
    expect(deleted.path).toBe("/api/practice/papers/issued-empty-p3a");
    expect(deleted.headers["X-K12-CSRF"]).toBe("csrf-p3a");
    expect(refreshed).toBe(1);
    const all = [...host.querySelectorAll("button")].find((item) => item.textContent === "全部");
    await act(async () => {
      all.click();
    });
    expect(host.textContent).toContain("学号 synth-0004");
    expect(host.textContent).toContain("#draft-em");
    expect(host.textContent).not.toContain("student-hidden-open");
  });
});
