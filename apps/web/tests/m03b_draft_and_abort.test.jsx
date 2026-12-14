import { createRoot } from "react-dom/client";
import { act } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { dropSession } from "../src/auth.js";
import { saveComposeDraft } from "../src/compose_draft.js";
import { ClassAnalyticsPage } from "../src/class_analytics_page.jsx";
import { GradePhotos } from "../src/grade_photos.jsx";
import { AppRoutes } from "../src/routes.jsx";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-m03b" : null) },
    text: async () => JSON.stringify(body),
    blob: async () => new Blob([JSON.stringify(body)], { type: "application/json" }),
  };
}

const brand = {
  org_name: "合成机构",
  org_slogan: "合成标语",
  has_logo: false,
  logo_url: null,
  updated_at: "2026-12-14T00:00:00Z",
};

function sessionFor(userId, studentIds) {
  return {
    role: "teacher",
    display_name: userId,
    csrf_token: "csrf-m03b",
    actor_teacher_id: userId,
    user_id: userId,
    username: userId,
    student_ids: studentIds,
    student_roster_scope: "none",
    question_version_id: "q-m03b-1",
    legacy_confirm_enabled: false,
  };
}

function question(id, stem, retired) {
  return {
    question_version_id: id,
    subject_id: "math",
    stem,
    answer_text: "1",
    question_approved: !retired,
    answer_approved: !retired,
    retired: Boolean(retired),
    type: "fill_blank",
    difficulty: "basic",
    chapter_title: "",
    point_ids: [],
  };
}

function classPayload(title) {
  return {
    filters: {
      groups: [{ key: "全部", label: "全部", student_count: 1 }],
      dates: [],
      batches: [],
    },
    selected: { group: "全部", issued_on: "", view: "current" },
    summary: {
      student_total: 1,
      active_students: 1,
      confirmed_items: 1,
      avg_score: 10,
      class_avg_correct_rate: 10,
      overall_correct_rate: 10,
      max_score: 10,
      min_score: 10,
      pass_rate: 10,
    },
    distribution: [
      { label: "<60", count: 0 },
      { label: "60-70", count: 0 },
      { label: "70-80", count: 0 },
      { label: "80-90", count: 0 },
      { label: "90-95", count: 0 },
      { label: "≥95", count: 1 },
    ],
    mastery_overview: {
      avg_mastery: 10,
      mastered_pct: 0,
      basic_pct: 0,
      weak_pct: 0,
      lesson_count: 1,
    },
    lessons: [
      {
        group_key: "book|" + title,
        book_id: "book",
        lesson_title: title,
        confirmed_count: 1,
        correct_count: 1,
        mastery_rate: 10,
      },
    ],
    focus_students: [],
  };
}

const readyQuestions = [question("q-m03b-1", "题干甲", false), question("q-m03b-2", "题干乙", false)];

let actor = sessionFor("teacher-m03b", ["stu-m03b"]);
let catalog = readyQuestions.slice();
let students = [{ student_id: "stu-m03b", external_id: "m03b-01", name: "合成生", status: "active", subject_id: "math" }];
let batchStatus = "completed";
let cleanup = () => {};

function installFetch() {
  vi.stubGlobal("fetch", vi.fn((path, options) => {
    const url = String(path);
    const method = String((options && options.method) || "GET").toUpperCase();
    if (url === "/api/session") return Promise.resolve(jsonResponse(200, actor));
    if (url === "/api/branding") return Promise.resolve(jsonResponse(200, brand));
    if (url === "/api/logout" && method === "POST") return Promise.resolve(jsonResponse(200, {}));
    if (url === "/api/students") return Promise.resolve(jsonResponse(200, { students }));
    if (url === "/api/knowledge/points") return Promise.resolve(jsonResponse(200, { points: [] }));
    if (url === "/api/layout/templates") {
      return Promise.resolve(jsonResponse(200, { templates: [{ template_id: "builtin-default", name: "系统默认 A4", is_default: true }] }));
    }
    if (url === "/api/catalog") return Promise.resolve(jsonResponse(200, { items: catalog }));
    if (url.startsWith("/api/catalog/")) return Promise.resolve(jsonResponse(200, catalog[0] || question("q-m03b-1", "题干甲", false)));
    if (url.split("?")[0] === "/api/practice/papers" && method === "GET") {
      return Promise.resolve(jsonResponse(200, {
        count: 0,
        total: 0,
        papers: [],
        nav_badges: { grading_ready_papers: 0, intake_missing_papers: 0, recheck_papers: 0 },
      }));
    }
    if (url === "/api/practice/papers" && method === "POST") {
      return Promise.resolve(jsonResponse(200, {
        paper_id: "paper-m03b",
        status: "可打印",
        file_id: "file-m03b",
        student_id: "stu-m03b",
        page_count: 1,
      }));
    }
    if (url === "/api/practice/papers/batch" && method === "POST") {
      return Promise.resolve(jsonResponse(200, {
        status: batchStatus,
        succeeded_count: batchStatus === "completed" ? 2 : 1,
        failed_count: batchStatus === "completed" ? 0 : 1,
        count: 1,
        papers: [{ paper_id: "paper-part", status: "可打印", student_id: "stu-m03b", file_id: "file-part", page_count: 1 }],
      }));
    }
    if (url.startsWith("/api/practice/analytics/class")) return Promise.resolve(jsonResponse(200, classPayload("有理数")));
    if (url === "/api/ai/status") return Promise.resolve(jsonResponse(200, { remaining: 1, limit: 1 }));
    return Promise.resolve(jsonResponse(404, { code: "not_found", message: "not_found" }));
  }));
}

async function renderApp() {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/"]}>
        <AppRoutes />
      </MemoryRouter>,
    );
  });
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
}

async function settle(predicate) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    if (predicate()) return;
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  throw new Error(document.body.textContent);
}

function buttonNamed(text) {
  const nodes = [...document.querySelectorAll("button,a")];
  return nodes.find((item) => item.textContent.trim() === text) || nodes.find((item) => item.textContent.includes(text));
}

async function chooseQuestions(count) {
  await settle(() => document.querySelectorAll(".catalog-tree input[type=checkbox]").length >= count);
  const boxes = [...document.querySelectorAll(".catalog-tree input[type=checkbox]")];
  for (let index = 0; index < count; index += 1) {
    await act(async () => {
      boxes[index].click();
    });
  }
}

function setSelect(label, value) {
  const select = document.querySelector("[aria-label=" + label + "]");
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set;
  setter.call(select, value);
  select.dispatchEvent(new Event("change", { bubbles: true }));
}

function draftKeys() {
  const keys = [];
  for (let index = 0; index < sessionStorage.length; index += 1) {
    const key = sessionStorage.key(index);
    if (key && key.startsWith("k12.compose.draft.")) keys.push(key);
  }
  return keys;
}

describe("m03b compose draft and stale reads", () => {
  beforeEach(() => {
    dropSession();
    sessionStorage.clear();
    actor = sessionFor("teacher-m03b", ["stu-m03b"]);
    catalog = readyQuestions.slice();
    students = [{ student_id: "stu-m03b", external_id: "m03b-01", name: "合成生", status: "active", subject_id: "math" }];
    batchStatus = "completed";
    cleanup = () => {};
    installFetch();
  });

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    dropSession();
    sessionStorage.clear();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("restores the unsubmitted basket after leaving for analytics and clears it on logout", async () => {
    await renderApp();
    await chooseQuestions(2);
    await act(async () => {
      buttonNamed("全选").click();
    });
    await settle(() => document.body.textContent.includes("组卷篮 (2 题)") && document.body.textContent.includes("已选 1 名学生"));
    await settle(() => {
      const raw = sessionStorage.getItem("k12.compose.draft.user.teacher-m03b") || "";
      return raw.includes("q-m03b-1") && raw.includes("q-m03b-2") && raw.includes("stu-m03b");
    });
    await act(async () => {
      buttonNamed("学生学情").click();
    });
    await settle(() => document.body.textContent.includes("班级平均完全正确率"));
    await act(async () => {
      buttonNamed("题库与组卷").click();
    });
    await settle(() => document.body.textContent.includes("组卷篮 (2 题)") && document.body.textContent.includes("已选 1 名学生"));
    expect(sessionStorage.getItem("k12.compose.draft.user.teacher-m03b")).toContain("q-m03b-1");
    await act(async () => {
      buttonNamed("退出登录").click();
    });
    await settle(() => document.body.textContent.includes("机构账号登录"));
    expect(draftKeys().some((key) => key.startsWith("k12.compose.draft.user."))).toBe(false);
  });

  it("drops retired questions and revoked students while restoring", async () => {
    actor = sessionFor("teacher-m03b", ["stu-ok", "stu-arch"]);
    catalog = [question("q-ok", "仍可用", false), question("q-retired", "已停用", true)];
    students = [
      { student_id: "stu-ok", external_id: "ok-01", name: "在册生", status: "active", subject_id: "math" },
      { student_id: "stu-arch", external_id: "arch-01", name: "归档生", status: "archived", subject_id: "math" },
    ];
    saveComposeDraft(sessionStorage, "teacher-m03b", {
      chosen: ["q-ok", "q-retired", "q-missing"],
      selectedStudentIds: ["stu-ok", "stu-arch"],
      paperTitle: "草稿甲",
      templateId: "builtin-default",
    });
    await renderApp();
    await settle(() => document.body.textContent.includes("组卷篮 (1 题)"));
    expect(document.body.textContent).toContain("已去掉 2 道停用、未核准或当前目录中没有的题目");
    expect(document.body.textContent).toContain("已去掉 1 名不在当前可见名单里的学生");
    expect(document.body.textContent).toContain("已选 1 名学生");
    const raw = sessionStorage.getItem("k12.compose.draft.user.teacher-m03b") || "";
    expect(raw).toContain("q-ok");
    expect(raw).not.toContain("q-retired");
    expect(raw).not.toContain("stu-arch");
  });

  it("clears the previous account draft when another teacher signs in", async () => {
    saveComposeDraft(sessionStorage, "teacher-a", {
      chosen: ["q-m03b-1", "q-m03b-2"],
      selectedStudentIds: ["stu-m03b"],
      paperTitle: "甲老师草稿",
      templateId: "builtin-default",
    });
    actor = sessionFor("teacher-b", ["stu-b"]);
    students = [{ student_id: "stu-b", external_id: "b-01", name: "乙生", status: "active", subject_id: "math" }];
    await renderApp();
    await settle(() => document.body.textContent.includes("组卷篮 (0 题)"));
    expect(sessionStorage.getItem("k12.compose.draft.user.teacher-a")).toBeNull();
    expect(document.body.textContent).not.toContain("甲老师草稿");
    expect(document.body.textContent).toContain("已选 0 名学生");
  });

  it("clears a finished single issue and keeps a partial batch", async () => {
    await renderApp();
    await chooseQuestions(2);
    await act(async () => {
      buttonNamed("全选").click();
    });
    await settle(() => document.body.textContent.includes("组卷篮 (2 题)"));
    const issue = [...document.querySelectorAll("button")].find((node) => node.textContent === "出卷");
    await act(async () => {
      issue.click();
    });
    await settle(() => document.body.textContent.includes("组卷篮 (0 题)"));
    expect(sessionStorage.getItem("k12.compose.draft.user.teacher-m03b")).toBeNull();
  });

  it("keeps the draft when the batch is only partly done", async () => {
    actor = sessionFor("teacher-m03b", ["stu-m03b", "stu-m03b-2"]);
    students = [
      { student_id: "stu-m03b", external_id: "m03b-01", name: "合成生", status: "active", subject_id: "math" },
      { student_id: "stu-m03b-2", external_id: "m03b-02", name: "合成生二", status: "active", subject_id: "math" },
    ];
    batchStatus = "partial_failed";
    await renderApp();
    await chooseQuestions(2);
    await act(async () => {
      buttonNamed("全选").click();
    });
    await settle(() => document.body.textContent.includes("批量出卷"));
    const issue = [...document.querySelectorAll("button")].find((node) => node.textContent.includes("批量出卷"));
    await act(async () => {
      issue.click();
    });
    await settle(() => document.body.textContent.includes("成功 1 份、失败 1 份"));
    expect(document.body.textContent).toContain("组卷篮 (2 题)");
    expect(sessionStorage.getItem("k12.compose.draft.user.teacher-m03b")).toContain("q-m03b-1");
  });

  it("aborts the previous photo fetch when the page or paper changes", async () => {
    const imageCalls = [];
    vi.stubGlobal("fetch", vi.fn((path, options) => {
      const signal = options && options.signal;
      imageCalls.push({ path: String(path), signal });
      return new Promise((resolve, reject) => {
        if (!signal) return;
        signal.addEventListener("abort", () => {
          const error = new Error("aborted");
          error.name = "AbortError";
          reject(error);
        });
      });
    }));
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    const call = vi.fn(async (path) => {
      if (String(path).includes("paper-2")) {
        return { pages: [{ page_no: 1, received: true, intake_id: "in-b" }] };
      }
      return {
        pages: [
          { page_no: 1, received: true, intake_id: "in-1" },
          { page_no: 2, received: true, intake_id: "in-2" },
        ],
      };
    });
    await act(async () => {
      root.render(<GradePhotos paperId="paper-1" call={call} />);
    });
    await settle(() => imageCalls.length === 1);
    await act(async () => {
      buttonNamed("第 2 页").click();
    });
    await settle(() => imageCalls.length === 2);
    expect(imageCalls[0].signal.aborted).toBe(true);
    expect(document.body.textContent).not.toContain("原图暂时打不开");
    await act(async () => {
      root.render(<GradePhotos paperId="paper-2" call={call} />);
    });
    await settle(() => imageCalls.some((row) => String(row.path).includes("in-b")));
    expect(imageCalls[1].signal.aborted).toBe(true);
    expect(document.body.textContent).not.toContain("原图暂时打不开");
    await act(async () => {
      root.render(<GradePhotos paperId="paper-empty" call={async () => ({ pages: [] })} />);
    });
    await settle(() => document.body.textContent.includes("请先收卷拍照后再批改"));
    expect(document.body.textContent).not.toContain("可以先手评");
    act(() => root.unmount());
    host.remove();
  });

  it("ignores a late class filter after a newer one has arrived", async () => {
    const pending = [];
    vi.stubGlobal("fetch", vi.fn((path, options) => {
      const url = String(path);
      if (!url.startsWith("/api/practice/analytics/class")) {
        return Promise.resolve(jsonResponse(404, { code: "not_found", message: "not_found" }));
      }
      return new Promise((resolve) => {
        pending.push({
          url,
          signal: options && options.signal,
          resolve,
        });
      });
    }));
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    await act(async () => {
      root.render(
        <MemoryRouter>
          <ClassAnalyticsPage />
        </MemoryRouter>,
      );
    });
    await settle(() => pending.length === 1);
    await act(async () => {
      setSelect("统计视角", "snapshot");
    });
    await settle(() => pending.length === 2);
    expect(pending[0].signal.aborted).toBe(true);
    await act(async () => {
      pending[1].resolve(jsonResponse(200, classPayload("新筛选")));
    });
    await settle(() => document.body.textContent.includes("新筛选"));
    await act(async () => {
      pending[0].resolve(jsonResponse(200, classPayload("旧筛选")));
    });
    await act(async () => {
      await Promise.resolve();
    });
    expect(document.body.textContent).toContain("新筛选");
    expect(document.body.textContent).not.toContain("旧筛选");
    act(() => root.unmount());
    host.remove();
  });
});
