import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-test" : null) },
    text: async () => JSON.stringify(body),
  };
}

function pdfResponse() {
  const bytes = new Uint8Array([37, 80, 68, 70, 45]);
  return {
    ok: true,
    status: 200,
    headers: { get: () => "application/pdf" },
    blob: async () => new Blob([bytes], { type: "application/pdf" }),
    text: async () => "%PDF-",
  };
}

const teacher = {
  role: "teacher",
  display_name: "teacher-synth",
  csrf_token: "csrf-test",
  actor_teacher_id: "teacher-synth",
  user_id: "teacher-synth",
  student_ids: ["student-synth", "student-synth-2"],
  question_version_id: "q-v1",
};

const questions = [
  {
    question_version_id: "q-v1",
    subject_id: "math",
    stem: "synth-stem-1",
    answer_text: "2",
    question_approved: true,
    answer_approved: true,
    retired: false,
  },
  {
    question_version_id: "q-v2",
    subject_id: "math",
    stem: "synth-stem-2",
    answer_text: "6",
    question_approved: true,
    answer_approved: true,
    retired: false,
  },
];

const students = {
  students: [
    {
      student_id: "student-synth",
      external_id: "synth-0001",
      name: "hidden-name-synth",
      grade: "",
      subject_id: "math",
      status: "active",
    },
    {
      student_id: "student-synth-2",
      external_id: "synth-0002",
      name: "hidden-name-synth-2",
      grade: "",
      subject_id: "math",
      status: "active",
    },
  ],
};

const batchPapers = [
  {
    paper_id: "paper-batch-1",
    student_id: "student-synth",
    printed_external_id: "synth-0001",
    status: "可打印",
    page_count: 1,
    file_id: "file-batch-1",
  },
  {
    paper_id: "paper-batch-2",
    student_id: "student-synth-2",
    printed_external_id: "synth-0002",
    status: "可打印",
    page_count: 1,
    file_id: "file-batch-2",
  },
];

const pending = [];
let cleanup = () => {};
let restoreUrl = () => {};

function installFetch(handler) {
  pending.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      (path, options) =>
        new Promise((resolve) => {
          pending.push(() => resolve(handler(String(path), options || {})));
        }),
    ),
  );
}

async function flush() {
  await act(async () => {
    const batch = pending.splice(0, pending.length);
    for (const run of batch) run();
    for (let step = 0; step < 12; step += 1) await Promise.resolve();
  });
}

async function settle(predicate) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    if (predicate()) return;
    await flush();
  }
  throw new Error(document.body.textContent);
}

function buttonNamed(text) {
  return [...document.querySelectorAll("button")].find((item) => item.textContent === text);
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

function route(path, options) {
  if (path === "/api/session") return jsonResponse(200, teacher);
  if (path === "/api/students") return jsonResponse(200, students);
  if (path === "/api/catalog") return jsonResponse(200, { items: questions });
  if (path === "/api/catalog/q-v1") return jsonResponse(200, questions[0]);
  if (path === "/api/catalog/q-v2") return jsonResponse(200, questions[1]);
  if (path === "/api/layout/templates") {
    return jsonResponse(200, {
      templates: [{ template_id: "builtin-default", name: "系统默认 A4", is_default: true }],
    });
  }
  if (path === "/api/practice/papers/batch" && options.method === "POST") {
    return jsonResponse(200, { count: 2, papers: batchPapers });
  }
  if (path === "/api/practice/papers/print-bundle" && options.method === "POST") return pdfResponse();
  if (String(path).endsWith("/handout") && options.method === "POST") {
    const paperId = String(path).split("/")[4];
    return jsonResponse(200, { paper_id: paperId, status: "已发放" });
  }
  if (path === "/api/practice/papers") {
    return jsonResponse(200, {
      count: 2,
      papers: batchPapers.map((row) => ({ ...row, status: "已发放" })),
    });
  }
  if (String(path).endsWith("/intake")) return jsonResponse(200, { pages: [] });
  return jsonResponse(404, { code: "not_found", message: "not_found", request_id: "req-test" });
}

describe("batch issue", () => {
  beforeEach(() => {
    dropSession();
    cleanup = () => {};
    const create = URL.createObjectURL;
    const revoke = URL.revokeObjectURL;
    URL.createObjectURL = vi.fn(() => "blob:bundle-synth");
    URL.revokeObjectURL = vi.fn();
    restoreUrl = () => {
      URL.createObjectURL = create;
      URL.revokeObjectURL = revoke;
    };
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    document.body.innerHTML = "";
    restoreUrl();
    vi.unstubAllGlobals();
  });

  it("shows the external id and hides the name", async () => {
    installFetch(route);
    await renderAt("/");
    await settle(() => document.body.textContent.includes("synth-0001 · student-synth"));
    expect(document.body.textContent).toContain("synth-0002 · student-synth-2");
    expect(document.body.textContent).not.toContain("hidden-name-synth");
    expect(buttonNamed("出卷")).toBeTruthy();
    expect(document.body.textContent).toContain("已选 0 名学生");
  });

  it("issues the checked students in one batch", async () => {
    installFetch(route);
    await renderAt("/");
    await settle(() => document.querySelectorAll('.catalog-tree input[type="checkbox"]').length === 2);
    const boxes = [...document.querySelectorAll('.catalog-tree input[type="checkbox"]')];
    await act(async () => {
      boxes[0].click();
    });
    await act(async () => {
      boxes[1].click();
    });
    await act(async () => {
      buttonNamed("全选").click();
    });
    expect(document.body.textContent).toContain("已选 2 名学生");
    await act(async () => {
      buttonNamed("批量出卷（2 名学生）").click();
    });
    await settle(() => document.body.textContent.includes("已批量出卷 2 份"));
    const posted = fetch.mock.calls.find(
      (call) => call[0] === "/api/practice/papers/batch" && call[1] && call[1].method === "POST",
    );
    expect(posted[1].headers["X-K12-CSRF"]).toBe("csrf-test");
    expect(JSON.parse(posted[1].body)).toMatchObject({
      student_ids: ["student-synth", "student-synth-2"],
      template_id: "builtin-default",
      items: [{ question_version_id: "q-v1" }, { question_version_id: "q-v2" }],
    });
    expect(document.body.textContent).toContain("paper-batch-1");
    expect(document.body.textContent).toContain("paper-batch-2");
    expect(document.body.textContent).toContain("打开 PDF");
    expect(document.body.textContent).not.toContain("hidden-name-synth");
  });

  it("opens one print file and releases the blob on unmount", async () => {
    installFetch(route);
    await renderAt("/");
    await settle(() => document.body.textContent.includes("synth-0002 · student-synth-2"));
    await act(async () => {
      buttonNamed("全选").click();
    });
    await settle(() => {
      const button = buttonNamed("批量出卷（2 名学生）");
      return button && !button.disabled;
    });
    await act(async () => {
      buttonNamed("批量出卷（2 名学生）").click();
    });
    await settle(() => buttonNamed("合并打开打印 PDF（共 2 份）"));
    await act(async () => {
      buttonNamed("合并打开打印 PDF（共 2 份）").click();
    });
    await settle(() => document.querySelector('iframe[title="批量打印预览"]'));
    const posted = fetch.mock.calls.find((call) => call[0] === "/api/practice/papers/print-bundle");
    expect(posted[1].method).toBe("POST");
    expect(posted[1].credentials).toBe("same-origin");
    expect(posted[1].headers["X-K12-CSRF"]).toBe("csrf-test");
    expect(posted[1].headers.Accept).toBe("application/pdf");
    expect(JSON.parse(posted[1].body)).toEqual({ paper_ids: ["paper-batch-1", "paper-batch-2"] });
    const frame = document.querySelector('iframe[title="批量打印预览"]');
    expect(frame.parentElement.tagName).not.toBe("P");
    expect(frame.getAttribute("src")).toBe("blob:bundle-synth");
    expect(document.body.textContent).toContain("新标签页打开合并 PDF");
    expect(URL.revokeObjectURL).not.toHaveBeenCalled();
    cleanup();
    cleanup = () => {};
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:bundle-synth");
  });

  it("hands out every printable paper in the batch", async () => {
    installFetch(route);
    await renderAt("/");
    await settle(() => document.body.textContent.includes("synth-0002 · student-synth-2"));
    await act(async () => {
      buttonNamed("全选").click();
    });
    await settle(() => {
      const button = buttonNamed("批量出卷（2 名学生）");
      return button && !button.disabled;
    });
    await act(async () => {
      buttonNamed("批量出卷（2 名学生）").click();
    });
    await settle(() => buttonNamed("全部正式发放"));
    await act(async () => {
      buttonNamed("全部正式发放").click();
    });
    await settle(() => document.body.textContent.includes("已正式发放 2 / 2 份"));
    const posts = fetch.mock.calls.filter((call) => String(call[0]).endsWith("/handout"));
    expect(posts.map((call) => call[0])).toEqual([
      "/api/practice/papers/paper-batch-1/handout",
      "/api/practice/papers/paper-batch-2/handout",
    ]);
    expect(posts.every((call) => call[1].headers["X-K12-CSRF"] === "csrf-test")).toBe(true);
    expect(document.body.textContent).toContain("已发放");
  });
});
