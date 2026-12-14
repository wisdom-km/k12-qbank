import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { invalidateAcademicCache } from "../src/academic_subjects.js";
import { dropSession } from "../src/auth.js";
import { RosterImportCard } from "../src/roster_import_card.jsx";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-m02a" : null) },
    text: async () => JSON.stringify(body),
    blob: async () => new Blob(),
  };
}

const brand = { org_name: "番茄教育", org_slogan: "", has_logo: false, logo_url: null, updated_at: "2026-12-14T00:00:00Z" };
const teacher = {
  role: "teacher",
  display_name: "teacher-synth",
  csrf_token: "csrf-test",
  actor_teacher_id: "teacher-synth",
  user_id: "teacher-synth",
  student_roster_scope: "school",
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
];
const students = {
  students: [
    { student_id: "student-synth", external_id: "synth-0001", name: "hidden-name-synth", grade: "", subject_id: "math", status: "active" },
    { student_id: "student-synth-2", external_id: "synth-0002", name: "hidden-name-synth-2", grade: "", subject_id: "math", status: "active" },
  ],
};

let cleanup = () => {};
const posts = [];

function buttonNamed(text) {
  return [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === text);
}

async function flush() {
  await act(async () => {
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
}

function chooseFile(name, text) {
  const input = document.querySelector('input[name="roster-file"]');
  const file = new File([text], name, { type: "text/csv" });
  Object.defineProperty(input, "files", { configurable: true, value: [file] });
  act(() => {
    input.dispatchEvent(new Event("change", { bubbles: true }));
  });
  return file;
}

describe("m02a batch roster import", () => {
  beforeEach(() => {
    dropSession();
    invalidateAcademicCache();
    posts.length = 0;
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

  it("keeps a created student when the following list refresh fails", async () => {
    let listReads = 0;
    vi.stubGlobal("fetch", vi.fn((path, options) => {
      const url = String(path);
      const method = String((options && options.method) || "GET").toUpperCase();
      if (url === "/api/session") return Promise.resolve(jsonResponse(200, teacher));
      if (url === "/api/branding") return Promise.resolve(jsonResponse(200, brand));
      if (url === "/api/institution/academic") {
        return Promise.resolve(jsonResponse(200, {
          role: "teacher",
          student_roster_scope: "school",
          max_grade_code: 9,
          enabled_subjects: ["math"],
        }));
      }
      if (url.split("?")[0] === "/api/practice/papers") return Promise.resolve(jsonResponse(200, { count: 0, papers: [] }));
      if (url === "/api/students?status=active") {
        listReads += 1;
        if (listReads > 1) return Promise.resolve(jsonResponse(503, { code: "store_failed", message: "名册暂时不可用" }));
        return Promise.resolve(jsonResponse(200, { students: [] }));
      }
      if (url === "/api/students?status=archived") return Promise.resolve(jsonResponse(200, { students: [] }));
      if (url === "/api/students" && method === "POST") {
        posts.push(JSON.parse(options.body));
        return Promise.resolve(jsonResponse(200, {
          student_id: "s-new",
          external_id: "AUTO-88",
          name: "新同学",
          class_name: "1班",
          grade_label: "七年级",
          status: "active",
          subject_ids: ["math"],
        }));
      }
      return Promise.resolve(jsonResponse(404, { code: "not_found", message: "not_found" }));
    }));
    await renderAt("/roster");
    await settle(() => buttonNamed("新增学生"));
    await act(async () => {
      buttonNamed("新增学生").click();
    });
    await settle(() => document.querySelector('[aria-label="学生姓名"]'));
    const name = document.querySelector('[aria-label="学生姓名"]');
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    await act(async () => {
      setter.call(name, "新同学");
      name.dispatchEvent(new Event("input", { bubbles: true }));
    });
    const panel = document.querySelector('[aria-label="新增学生"]');
    await act(async () => {
      [...panel.querySelectorAll("button")].find((item) => item.textContent.trim() === "新增学生").click();
    });
    await settle(() => document.body.textContent.includes("学生已新增"));
    expect(document.body.textContent).toContain("学生已新增（学号：AUTO-88）");
    expect(document.body.textContent).toContain("名册列表暂时刷新失败");
    expect(document.body.textContent).not.toContain("新增失败");
    expect(buttonNamed("仅刷新列表")).toBeTruthy();
    expect(posts).toHaveLength(1);
    expect(posts[0].operation_key).toBeTruthy();
    const postedKey = posts[0].operation_key;
    await act(async () => {
      buttonNamed("仅刷新列表").click();
    });
    await flush();
    expect(posts).toHaveLength(1);
    expect(posts[0].operation_key).toBe(postedKey);
  });

  it("drops a late preview and voids the old file as soon as a new file is chosen", async () => {
    const waits = [];
    vi.stubGlobal("fetch", vi.fn((path) => {
      const url = String(path);
      if (!url.includes("/api/students/import")) {
        return Promise.resolve(jsonResponse(404, { code: "not_found", message: "not_found" }));
      }
      return new Promise((resolve) => {
        waits.push(resolve);
      });
    }));
    await renderNode(<RosterImportCard />);
    chooseFile("a.csv", "alpha");
    chooseFile("b.csv", "beta");
    expect(document.body.textContent).not.toContain("文件甲");
    expect(buttonNamed("确认写入数据库")).toBeUndefined();
    const preview = (name) => jsonResponse(200, {
      total_rows: 1,
      errors: [],
      to_create: [{ row: 1, name }],
      to_reactivate_or_update: [],
      applied: false,
      file_sha256: "sha-" + name,
      roster_revision: "rev-" + name,
      plan_digest: "plan-" + name,
      preview_token: "token-" + name,
    });
    await act(async () => {
      waits[1](preview("文件乙"));
    });
    await settle(() => document.body.textContent.includes("文件乙"));
    await act(async () => {
      waits[0](preview("文件甲"));
    });
    await flush();
    expect(document.body.textContent).toContain("文件乙");
    expect(document.body.textContent).not.toContain("文件甲");
    const confirm = buttonNamed("确认写入数据库");
    expect(confirm).toBeTruthy();
    await act(async () => {
      confirm.click();
    });
    await act(async () => {
      waits[2](jsonResponse(409, { code: "import_preview_changed", message: "import_preview_changed" }));
    });
    await flush();
    expect(document.body.textContent).toContain("文件内容或名册已变化，请重新预演后再确认写入");
    expect(document.body.textContent).not.toContain("文件乙");
    const sent = [...document.querySelectorAll("input")];
    expect(waits.length).toBeGreaterThanOrEqual(3);
    expect(sent).toBeTruthy();
  });

  it("shows partial batch results and an unknown result that can be queried", async () => {
    let batchPosts = 0;
    vi.stubGlobal("fetch", vi.fn((path, options) => {
      const url = String(path);
      const method = String((options && options.method) || "GET").toUpperCase();
      if (url === "/api/session") return Promise.resolve(jsonResponse(200, teacher));
      if (url === "/api/branding") return Promise.resolve(jsonResponse(200, brand));
      if (url === "/api/students") return Promise.resolve(jsonResponse(200, students));
      if (url === "/api/catalog") return Promise.resolve(jsonResponse(200, { items: questions }));
      if (url === "/api/catalog/q-v1") return Promise.resolve(jsonResponse(200, questions[0]));
      if (url === "/api/layout/templates") {
        return Promise.resolve(jsonResponse(200, {
          templates: [{ template_id: "builtin-default", name: "系统默认 A4", is_default: true }],
        }));
      }
      if (url.split("?")[0] === "/api/practice/papers") return Promise.resolve(jsonResponse(200, { count: 0, papers: [] }));
      if (url === "/api/practice/papers/batch" && method === "POST") {
        batchPosts += 1;
        const body = JSON.parse(options.body);
        posts.push(body);
        if (batchPosts === 1) {
          return Promise.resolve(jsonResponse(200, {
            count: 1,
            operation_key: body.operation_key,
            batch_id: "batch-m02a",
            status: "partial_failed",
            succeeded_count: 1,
            failed_count: 1,
            retryable_student_ids: ["student-synth-2"],
            papers: [{
              paper_id: "paper-batch-1",
              student_id: "student-synth",
              printed_external_id: "synth-0001",
              status: "可打印",
              page_count: 1,
              file_id: "file-batch-1",
            }],
            results: [],
          }));
        }
        return Promise.resolve(jsonResponse(200, {
          count: 2,
          operation_key: body.operation_key,
          status: "completed",
          succeeded_count: 2,
          failed_count: 0,
          retryable_student_ids: [],
          papers: [
            { paper_id: "paper-batch-1", student_id: "student-synth", printed_external_id: "synth-0001", status: "可打印", page_count: 1, file_id: "file-batch-1" },
            { paper_id: "paper-batch-2", student_id: "student-synth-2", printed_external_id: "synth-0002", status: "可打印", page_count: 1, file_id: "file-batch-2" },
          ],
        }));
      }
      if (url.startsWith("/api/practice/papers/batch/") && method === "GET") {
        return Promise.resolve(jsonResponse(200, {
          operation_key: decodeURIComponent(url.split("/").pop()),
          status: "partial_failed",
          succeeded_count: 1,
          failed_count: 1,
          retryable_student_ids: ["student-synth-2"],
          papers: [],
        }));
      }
      if (String(url).endsWith("/intake")) return Promise.resolve(jsonResponse(200, { pages: [] }));
      return Promise.resolve(jsonResponse(404, { code: "not_found", message: "not_found" }));
    }));
    await renderAt("/");
    await settle(() => buttonNamed("全选"));
    await act(async () => {
      buttonNamed("全选").click();
    });
    await settle(() => buttonNamed("批量出卷（2 名学生）"));
    await act(async () => {
      buttonNamed("批量出卷（2 名学生）").click();
    });
    await settle(() => document.body.textContent.includes("成功 1 份"));
    expect(document.body.textContent).toContain("失败 1 份");
    expect(buttonNamed("只补发失败学生")).toBeTruthy();
    const firstKey = posts[0].operation_key;
    expect(firstKey).toBeTruthy();
    await act(async () => {
      buttonNamed("只补发失败学生").click();
    });
    await settle(() => document.body.textContent.includes("已批量出卷 2 份") || document.body.textContent.includes("成功 2 份"));
    expect(posts[1].operation_key).toBe(firstKey);
    expect(posts[1].student_ids).toEqual(["student-synth", "student-synth-2"]);
  });

  it("asks to query an unknown batch instead of issuing another one", async () => {
    let queried = 0;
    vi.stubGlobal("fetch", vi.fn((path, options) => {
      const url = String(path);
      const method = String((options && options.method) || "GET").toUpperCase();
      if (url === "/api/session") return Promise.resolve(jsonResponse(200, teacher));
      if (url === "/api/branding") return Promise.resolve(jsonResponse(200, brand));
      if (url === "/api/students") return Promise.resolve(jsonResponse(200, students));
      if (url === "/api/catalog") return Promise.resolve(jsonResponse(200, { items: questions }));
      if (url === "/api/catalog/q-v1") return Promise.resolve(jsonResponse(200, questions[0]));
      if (url === "/api/layout/templates") {
        return Promise.resolve(jsonResponse(200, { templates: [{ template_id: "builtin-default", name: "系统默认 A4", is_default: true }] }));
      }
      if (url.split("?")[0] === "/api/practice/papers") return Promise.resolve(jsonResponse(200, { count: 0, papers: [] }));
      if (url === "/api/practice/papers/batch" && method === "POST") {
        posts.push(JSON.parse(options.body));
        return Promise.reject(new TypeError("Failed to fetch"));
      }
      if (url.startsWith("/api/practice/papers/batch/") && method === "GET") {
        queried += 1;
        return Promise.resolve(jsonResponse(200, {
          operation_key: posts[0].operation_key,
          status: "partial_failed",
          succeeded_count: 1,
          failed_count: 1,
          retryable_student_ids: ["student-synth-2"],
          papers: [{
            paper_id: "paper-batch-1",
            student_id: "student-synth",
            printed_external_id: "synth-0001",
            status: "可打印",
            page_count: 1,
            file_id: "file-batch-1",
          }],
        }));
      }
      if (String(url).endsWith("/intake")) return Promise.resolve(jsonResponse(200, { pages: [] }));
      return Promise.resolve(jsonResponse(404, { code: "not_found", message: "not_found" }));
    }));
    await renderAt("/");
    await settle(() => buttonNamed("全选"));
    await act(async () => {
      buttonNamed("全选").click();
    });
    await act(async () => {
      buttonNamed("批量出卷（2 名学生）").click();
    });
    await settle(() => document.body.textContent.includes("结果待查"));
    expect(document.body.textContent).toContain("结果待查（请勿直接重建新批次）");
    expect(buttonNamed("查询出卷状态")).toBeTruthy();
    expect(posts).toHaveLength(1);
    await act(async () => {
      buttonNamed("查询出卷状态").click();
    });
    await settle(() => queried === 1 && buttonNamed("只补发失败学生"));
    expect(posts).toHaveLength(1);
  });
});
