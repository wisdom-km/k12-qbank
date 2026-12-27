import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { invalidateAcademicCache } from "../src/academic_subjects.js";
import { KnowledgeStudio } from "../src/knowledge_studio.jsx";
import { MathRichText } from "../src/math_rich_text.jsx";
import { TeacherPage } from "../src/teacher_page.jsx";
import katex from "katex";

const ABS = String.raw`数轴上，一个数到原点的距离叫做这个数的绝对值。

$$|a| = \begin{cases} a, & a > 0 \\ 0, & a = 0 \\ -a, & a < 0 \end{cases}$$

行内 $-\frac{3}{4} + \frac{1}{2}$，乘方 $(-2)^3 = -8$。`;

function jsonResponse(status, body, extraHeaders) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: {
      get: (name) => {
        const key = String(name).toLowerCase();
        if (extraHeaders && extraHeaders[key]) return extraHeaders[key];
        if (key === "x-request-id") return "req-m04b";
        return null;
      },
    },
    text: async () => JSON.stringify(body),
    blob: async () => new Blob([JSON.stringify(body)], { type: "application/json" }),
  };
}

function point(id, name, parent, priors) {
  return {
    point_id: id,
    subject_id: "math",
    name,
    grade_band: "junior",
    parent_id: parent,
    prerequisite_ids: priors,
    chapter_name: "第一章 有理数",
    status: "approved",
    current_version: 1,
    merged_into_id: "",
  };
}

const points = [
  point("g7a-rational", "有理数总纲", "", []),
  point("g7a-opposite", "相反数", "g7a-rational", ["g7a-number-line"]),
  point("g7a-absolute", "绝对值", "g7a-rational", ["g7a-opposite"]),
];

const nodes = [
  { node_id: "sec-12", subject_id: "math", edition: "人教版", volume: "七年级上册", parent_id: "", node_type: "section", title: "1.2 有理数", sort_order: 2, status: "approved", point_ids: [] },
  { node_id: "les-12-ex", subject_id: "math", edition: "人教版", volume: "七年级上册", parent_id: "sec-12", node_type: "lesson", title: "习题课", sort_order: 3, status: "approved", point_ids: ["g7a-absolute"] },
  { node_id: "sec-13", subject_id: "math", edition: "人教版", volume: "七年级上册", parent_id: "", node_type: "section", title: "1.3 有理数的加减法", sort_order: 3, status: "approved", point_ids: [] },
  { node_id: "les-13-ex", subject_id: "math", edition: "人教版", volume: "七年级上册", parent_id: "sec-13", node_type: "lesson", title: "习题课", sort_order: 3, status: "approved", point_ids: ["g7a-add"] },
];

const methods = [
  { method_id: "g7a-case-split", subject_id: "math", display_name: "分类讨论法", status: "approved", current_version: 1 },
];

function cardRecord() {
  return {
    card: {
      card_id: "g7a-card-abs",
      card_type: "formula",
      subject_id: "math",
      title: "绝对值",
      scope: "org_standard",
      owner_user_id: "",
      point_ids: ["g7a-absolute"],
      method_id: "g7a-case-split",
      status: "approved",
      active_version_no: 1,
      latest_version_no: 1,
      origin: "import",
      source_ref: "",
      created_by: "admin",
      created_at: "2026-12-15T00:00:00Z",
    },
    versions: [
      {
        version_no: 1,
        title: "绝对值",
        review_status: "approved",
        is_major_revision: false,
        created_at: "2026-12-15T00:00:00Z",
        approved_by: "admin",
        approved_at: "2026-12-15T00:00:00Z",
        sections: [{ heading: "分段定义", body: ABS }],
        source_book: "人教版义务教育教科书数学七年级上册",
        source_page: "12",
      },
    ],
  };
}

let calls = [];
let packDelay = null;
let commitStatus = 200;
let store;

function resetStore() {
  store = { card: cardRecord(), created: [] };
}

function detailOf(record) {
  const versions = record.versions;
  const latest = versions[versions.length - 1];
  const active = versions.find((row) => row.version_no === record.card.active_version_no) || latest;
  return { card: record.card, active_version: active, latest_version: latest, versions };
}

function previewBody(name) {
  return {
    valid: true,
    errors: [],
    diff: {
      points: { create: 9, update: 0, unchanged: 0 },
      methods: { create: 2, update: 0, unchanged: 0 },
      textbook_nodes: { create: 14, update: 0, unchanged: 0 },
      cards: { create: 5, update: 0, unchanged: 0 },
      question_tags: { create: 0, update: 0, unchanged: 0 },
    },
    pack_sha256: "sha-" + name,
    knowledge_revision: "rev-" + name,
    plan_digest: "plan-" + name,
    preview_token: "token-" + name,
  };
}

function installFetch() {
  calls = [];
  vi.stubGlobal("fetch", vi.fn((path, options) => {
    const record = { path: String(path), options: options || {} };
    calls.push(record);
    return Promise.resolve(handle(record.path, record.options));
  }));
}

function handle(path, options) {
  const method = String((options && options.method) || "GET").toUpperCase();
  const url = new URL(path, "http://127.0.0.1");
  if (url.pathname === "/api/institution/academic") {
    return jsonResponse(200, { enabled_subjects: [{ id: "math", label: "数学" }], max_grade_code: 9 });
  }
  if (url.pathname === "/api/knowledge/review-queue") return jsonResponse(200, { items: [] });
  if (url.pathname === "/api/knowledge/points" && method === "GET") return jsonResponse(200, { points });
  if (url.pathname === "/api/knowledge/points" && method === "POST") return jsonResponse(200, point("g7a-new", "新增点", "", []));
  if (/^\/api\/knowledge\/points\/[^/]+\/impact$/.test(url.pathname)) {
    return jsonResponse(200, {
      point_id: "g7a-absolute",
      question_count: 4,
      textbook_lesson_count: 2,
      card_count: 1,
      child_point_count: 0,
      dependent_point_count: 3,
    });
  }
  if (/^\/api\/knowledge\/points\/[^/]+\/retire$/.test(url.pathname)) return jsonResponse(200, points[2]);
  if (/^\/api\/knowledge\/points\/[^/]+\/merge$/.test(url.pathname)) return jsonResponse(200, { ...points[2], merged_into_id: "g7a-opposite", status: "retired" });
  if (/^\/api\/knowledge\/points\/[^/]+$/.test(url.pathname) && method === "PUT") {
    const body = JSON.parse(options.body || "{}");
    if (body.parent_id && body.parent_id === body.point_id) {
      return jsonResponse(409, { code: "knowledge_cycle_detected", message: "knowledge_cycle_detected" });
    }
    return jsonResponse(200, { ...points[2], ...body });
  }
  if (/^\/api\/knowledge\/points\/[^/]+$/.test(url.pathname) && method === "DELETE") {
    return jsonResponse(409, { code: "referenced", message: "referenced" });
  }
  if (url.pathname === "/api/knowledge/methods" && method === "GET") return jsonResponse(200, { methods });
  if (url.pathname === "/api/knowledge/methods" && method === "POST") return jsonResponse(200, { method_id: "g7a-new-method", display_name: "新方法", status: "approved", current_version: 1 });
  if (/^\/api\/knowledge\/methods\/[^/]+$/.test(url.pathname) && method === "PUT") return jsonResponse(200, methods[0]);
  if (/^\/api\/knowledge\/methods\/[^/]+\/retire$/.test(url.pathname)) return jsonResponse(200, { ...methods[0], status: "retired" });
  if (/^\/api\/knowledge\/methods\/[^/]+$/.test(url.pathname) && method === "DELETE") return jsonResponse(200, { deleted: true });
  if (url.pathname === "/api/knowledge/textbook/tree") return jsonResponse(200, { nodes });
  if (url.pathname === "/api/knowledge/textbook/nodes" && method === "POST") return jsonResponse(200, nodes[0]);
  if (/^\/api\/knowledge\/textbook\/nodes\/[^/]+\/points$/.test(url.pathname)) return jsonResponse(200, { point_ids: ["g7a-absolute"] });
  if (/^\/api\/knowledge\/textbook\/nodes\/[^/]+$/.test(url.pathname) && method === "PUT") return jsonResponse(200, nodes[1]);
  if (/^\/api\/knowledge\/textbook\/nodes\/[^/]+$/.test(url.pathname) && method === "DELETE") {
    return jsonResponse(409, { code: "referenced", message: "referenced" });
  }
  if (url.pathname === "/api/knowledge/cards" && method === "GET") {
    const pointId = url.searchParams.get("point_id") || "";
    const rows = [store.card.card].concat(store.created.map((row) => row.card));
    const filtered = pointId ? rows.filter((row) => (row.point_ids || []).includes(pointId)) : rows;
    return jsonResponse(200, { cards: filtered });
  }
  if (url.pathname === "/api/knowledge/cards" && method === "POST") {
    const body = JSON.parse(options.body || "{}");
    const created = {
      card: {
        card_id: body.card_id,
        card_type: body.card_type,
        subject_id: body.subject_id,
        title: body.title,
        scope: body.scope,
        status: body.scope === "teacher_private" ? "draft" : "draft",
        point_ids: body.point_ids || [],
        active_version_no: 0,
        latest_version_no: 1,
      },
      versions: [{ version_no: 1, title: body.title, review_status: "draft", sections: body.sections || [], source_book: "", source_page: "", created_at: "2026-12-15T01:00:00Z", approved_by: "" }],
    };
    store.created.push(created);
    return jsonResponse(200, detailOf(created));
  }
  const cardMatch = /^\/api\/knowledge\/cards\/([^/]+)$/.exec(url.pathname);
  if (cardMatch && method === "GET") {
    const found = [store.card].concat(store.created).find((row) => row.card.card_id === decodeURIComponent(cardMatch[1]));
    return jsonResponse(200, detailOf(found || store.card));
  }
  const versionMatch = /^\/api\/knowledge\/cards\/([^/]+)\/versions$/.exec(url.pathname);
  if (versionMatch && method === "POST") {
    const body = JSON.parse(options.body || "{}");
    const found = [store.card].concat(store.created).find((row) => row.card.card_id === decodeURIComponent(versionMatch[1])) || store.card;
    const nextNo = found.versions.length + 1;
    const review = options.headers && options.headers["X-K12-CSRF"] === "teacher" ? "pending_review" : "pending_review";
    found.versions.push({
      version_no: nextNo,
      title: body.title,
      review_status: review,
      sections: body.sections,
      source_book: body.source_book || "",
      source_page: body.source_page || "",
      created_at: "2026-12-15T02:00:00Z",
      approved_by: "",
    });
    found.card.latest_version_no = nextNo;
    return jsonResponse(200, detailOf(found));
  }
  const approveMatch = /^\/api\/knowledge\/cards\/([^/]+)\/versions\/(\d+)\/approve$/.exec(url.pathname);
  if (approveMatch) {
    const found = [store.card].concat(store.created).find((row) => row.card.card_id === decodeURIComponent(approveMatch[1])) || store.card;
    const version = found.versions.find((row) => row.version_no === Number(approveMatch[2]));
    if (version) {
      version.review_status = "approved";
      version.approved_by = "admin";
    }
    found.card.active_version_no = Number(approveMatch[2]);
    found.card.status = "approved";
    return jsonResponse(200, detailOf(found));
  }
  if (/^\/api\/knowledge\/cards\/[^/]+\/retire$/.test(url.pathname)) {
    store.card.card.status = "retired";
    return jsonResponse(200, store.card.card);
  }
  if (url.pathname === "/api/admin/knowledge/pack/export") {
    return {
      ok: true,
      status: 200,
      headers: { get: (name) => (String(name).toLowerCase() === "content-disposition" ? 'attachment; filename="knowledge-math.zip"' : null) },
      blob: async () => new Blob(["PK"], { type: "application/zip" }),
      text: async () => "",
    };
  }
  if (url.pathname === "/api/admin/knowledge/pack/import") {
    const data = options.body;
    const file = data && data.get ? data.get("file") : null;
    const name = file && file.name ? file.name : "pack.zip";
    if (url.searchParams.get("dry_run") === "1") {
      if (packDelay) return packDelay(name, previewBody(name));
      return jsonResponse(200, previewBody(name));
    }
    if (commitStatus === 409) return jsonResponse(409, { code: "pack_preview_changed", message: "pack_preview_changed" });
    return jsonResponse(200, { ...previewBody(name), applied: true, publish: Number(url.searchParams.get("publish") || 0) });
  }
  if (path.startsWith("/api/catalog?")) return jsonResponse(200, { items: filterCatalog(url) });
  if (url.pathname === "/api/catalog") return jsonResponse(200, { items: catalogItems() });
  if (url.pathname.startsWith("/api/catalog/")) return jsonResponse(200, catalogItems()[0]);
  if (url.pathname === "/api/session") {
    return jsonResponse(200, {
      role: "teacher",
      user_id: "teacher-m04b",
      display_name: "teacher-m04b",
      csrf_token: "csrf-m04b",
      student_ids: ["student-m04b"],
      question_version_id: "q-tagged",
    });
  }
  if (url.pathname === "/api/students") return jsonResponse(200, { students: [{ student_id: "student-m04b", external_id: "m-01", name: "合成生" }] });
  if (url.pathname === "/api/layout/templates") return jsonResponse(200, { templates: [] });
  if (url.pathname === "/api/practice/papers") return jsonResponse(200, { papers: [], count: 0 });
  return jsonResponse(404, { code: "not_found", message: "not_found" });
}

function catalogItems() {
  return [
    { question_version_id: "q-tagged", subject_id: "math", stem: "已标有理数", answer_text: "1", question_approved: true, answer_approved: true, retired: false, type: "single_choice", difficulty: "basic", chapter_title: "有理数", point_ids: ["kp-1"] },
    { question_version_id: "q-plain", subject_id: "math", stem: "未标知识点", answer_text: "2", question_approved: true, answer_approved: true, retired: false, type: "fill_blank", difficulty: "", chapter_title: "有理数", point_ids: [] },
  ];
}

function filterCatalog(url) {
  const pointId = url.searchParams.get("point_id") || "";
  return catalogItems().filter((row) => !pointId || (row.point_ids || []).includes(pointId));
}

let cleanup = () => {};

beforeEach(() => {
  document.body.innerHTML = "";
  window.history.pushState({}, "", "/");
  invalidateAcademicCache();
  resetStore();
  packDelay = null;
  commitStatus = 200;
  installFetch();
});

afterEach(() => {
  cleanup();
  cleanup = () => {};
  vi.unstubAllGlobals();
});

async function settle(predicate) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    if (predicate()) return;
    await act(async () => {
      await Promise.resolve();
    });
  }
  throw new Error(document.body.textContent);
}

function buttonNamed(text) {
  const found = [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === text);
  if (!found) throw new Error("missing " + text);
  return found;
}

function setValue(input, value) {
  const proto = input instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, "value").set.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
  input.dispatchEvent(new Event("change", { bubbles: true }));
}

function setSelect(select, value) {
  Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set.call(select, value);
  select.dispatchEvent(new Event("change", { bubbles: true }));
}

async function renderStudio(role) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(
      <MemoryRouter>
        <KnowledgeStudio role={role} showPack={role === "admin"} csrfToken="csrf-m04b" />
      </MemoryRouter>,
    );
  });
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
}

describe("MathRichText", () => {
  it("renders formulas as katex and keeps markup as text", async () => {
    const spy = vi.spyOn(katex, "renderToString");
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    await act(async () => {
      root.render(<MathRichText text={"## 绝对值\n\n- 一项\n\n" + ABS + "\n\n段落 **加粗** 与 `代码` 以及 <script>alert(1)</script> <img src=x onerror=\"alert(1)\">"} />);
    });
    expect(host.querySelectorAll(".katex").length).toBeGreaterThan(0);
    expect(host.querySelector("h2").textContent).toContain("绝对值");
    expect(host.querySelector("li").textContent).toContain("一项");
    expect(host.querySelector("strong").textContent).toBe("加粗");
    expect(host.querySelector("code").textContent).toBe("代码");
    expect(host.querySelector("script")).toBeNull();
    expect(host.querySelector("img")).toBeNull();
    expect(host.textContent).toContain("<script>alert(1)</script>");
    expect(host.textContent).toContain("onerror");
    expect(spy).toHaveBeenCalledWith(expect.any(String), expect.objectContaining({ trust: false, throwOnError: false, strict: "ignore" }));
    await act(async () => {
      root.render(<MathRichText text={"未闭合 $5\n$$|a|"} />);
    });
    expect(host.textContent).toContain("$5");
    expect(host.textContent).toContain("$$|a|");
    spy.mockRestore();
    root.unmount();
    host.remove();
  });
});

describe("knowledge studio", () => {
  it("keeps same-title lessons apart and maintains points, methods, and nodes", async () => {
    await renderStudio("admin");
    await settle(() => document.body.textContent.includes("这里改的是全机构共用的标准库") && document.querySelector('[data-point-id="g7a-absolute"]'));
    expect(document.body.textContent).toContain("+ 新增知识点");
    await act(async () => {
      buttonNamed("教材目录树").click();
    });
    await settle(() => document.querySelectorAll("[data-node-id]").length >= 2);
    const lessons = [...document.querySelectorAll("[data-node-id]")].filter((item) => item.textContent.includes("习题课"));
    expect(lessons.map((item) => item.getAttribute("data-node-id")).sort()).toEqual(["les-12-ex", "les-13-ex"]);
    expect(document.body.textContent).toContain("+ 新增目录节点");
    await act(async () => {
      buttonNamed("+ 新增目录节点").click();
    });
    setValue(document.querySelector("input[name=new-node-id]"), "les-new");
    setValue(document.querySelector("input[name=new-node-title]"), "新课时");
    await act(async () => {
      buttonNamed("创建目录节点").click();
    });
    await settle(() => calls.some((row) => row.path === "/api/knowledge/textbook/nodes" && row.options.method === "POST"));
    await act(async () => {
      document.querySelector('[data-node-id="les-12-ex"]').click();
    });
    await settle(() => document.querySelector("input[name=node-title]"));
    setValue(document.querySelector("input[name=node-title]"), "习题课甲");
    await act(async () => {
      buttonNamed("保存节点").click();
    });
    await settle(() => calls.some((row) => row.path.includes("/api/knowledge/textbook/nodes/les-12-ex") && row.options.method === "PUT"));
    await act(async () => {
      buttonNamed("保存课时知识点").click();
    });
    await act(async () => {
      buttonNamed("学科知识图谱").click();
    });
    await act(async () => {
      document.querySelector('[data-point-id="g7a-absolute"]').click();
    });
    await settle(() => document.body.textContent.includes("关联题目数") && document.body.textContent.includes("后继先修依赖数"));
    expect(document.body.textContent).toContain("4");
    expect(document.querySelector('a[href="/?point_id=g7a-absolute"]')).not.toBeNull();
    setSelect(document.querySelector("select[name=point-parent]"), "g7a-absolute");
    await act(async () => {
      buttonNamed("保存知识点").click();
    });
    await settle(() => document.body.textContent.includes("目录成环，已拒绝保存"));
    await act(async () => {
      buttonNamed("停用知识点").click();
    });
    setSelect(document.querySelector("select[name=merge-target]"), "g7a-opposite");
    await act(async () => {
      buttonNamed("准备合并").click();
    });
    await settle(() => document.body.textContent.includes("再次确认后才会合并"));
    await act(async () => {
      buttonNamed("确认合并").click();
    });
    await settle(() => calls.some((row) => row.path.includes("/merge")));
    await act(async () => {
      buttonNamed("删除知识点").click();
    });
    await settle(() => document.body.textContent.includes("不能删除"));
    await act(async () => {
      buttonNamed("+ 新增解题方法").click();
    });
    setValue(document.querySelector("input[name=new-method-id]"), "g7a-new-method");
    setValue(document.querySelector("input[name=new-method-name]"), "新方法");
    await act(async () => {
      buttonNamed("保存解题方法").click();
    });
    await settle(() => calls.some((row) => row.path === "/api/knowledge/methods" && row.options.method === "POST"));
    await act(async () => {
      document.querySelector('[data-method-id="g7a-case-split"]').click();
    });
    await settle(() => document.querySelector("input[name=method-name]"));
    await act(async () => {
      buttonNamed("停用方法").click();
    });
    await settle(() => calls.some((row) => row.path.includes("/api/knowledge/methods/g7a-case-split/retire")));
  });

  it("edits a card with live preview and keeps the old version", async () => {
    await renderStudio("admin");
    await settle(() => document.querySelector('[data-card-id="g7a-card-abs"]'));
    await act(async () => {
      document.querySelector('[data-card-id="g7a-card-abs"]').click();
    });
    await settle(() => document.querySelectorAll(".katex").length > 0 && document.querySelector("textarea[name=section-body-0]"));
    const area = document.querySelector("textarea[name=section-body-0]");
    expect(area.value).toContain("距离叫做");
    setValue(area, "新版本正文标记 $(-2)^3 = -8$");
    await settle(() => document.body.textContent.includes("新版本正文标记"));
    await act(async () => {
      buttonNamed("保存为新版本").click();
    });
    await settle(() => document.body.textContent.includes("v2"));
    await act(async () => {
      buttonNamed("v1 已核准").click();
    });
    await settle(() => document.querySelector("textarea[name=section-body-0]").value.includes("距离叫做"));
    expect(document.querySelector("textarea[name=section-body-0]").value).not.toContain("新版本正文标记");
    expect(document.querySelector("textarea[name=section-body-0]").disabled).toBe(true);
    await act(async () => {
      buttonNamed("核准此版本").click();
    });
    await settle(() => document.body.textContent.includes("已核准发布"));
  });

  it("lets a teacher keep a private card and hides admin controls", async () => {
    await renderStudio("teacher");
    await settle(() => document.body.textContent.includes("标准库由管理员维护") && document.querySelector('[data-card-id="g7a-card-abs"]'));
    expect(document.body.textContent).not.toContain("这里改的是全机构共用的标准库");
    expect(document.body.textContent).not.toContain("+ 新增知识点");
    expect(document.body.textContent).not.toContain("+ 新增目录节点");
    expect(document.body.textContent).not.toContain("新建机构标准卡");
    expect(document.body.textContent).not.toContain("导出当前学科知识包");
    expect(document.body.textContent).not.toContain("导入并发布");
    expect(document.body.textContent).not.toContain("导入为草稿");
    await act(async () => {
      document.querySelector('[data-card-id="g7a-card-abs"]').click();
    });
    await settle(() => document.querySelectorAll(".katex").length > 0);
    expect(document.body.textContent).not.toContain("核准此版本");
    expect(document.body.textContent).not.toContain("停用卡片");
    expect(document.body.textContent).not.toContain("停用知识点");
    expect(document.body.textContent).not.toContain("准备合并");
    await act(async () => {
      buttonNamed("提交修改建议").click();
    });
    await settle(() => document.body.textContent.includes("已提交审核，不影响当前已发布版本"));
    await act(async () => {
      buttonNamed("新建个人备课卡").click();
    });
    setValue(document.querySelector("input[name=new-card-id]"), "private-1");
    setValue(document.querySelector("input[name=new-card-title]"), "我的备课");
    await act(async () => {
      buttonNamed("创建个人备课卡").click();
    });
    await settle(() => calls.some((row) => {
      if (row.path !== "/api/knowledge/cards" || row.options.method !== "POST") return false;
      return JSON.parse(row.options.body).scope === "teacher_private";
    }));
  });

  it("drops a late pack preview and commits the frozen token", async () => {
    const pending = [];
    packDelay = (name, body) => new Promise((resolve) => pending.push({ name, resolve, body }));
    URL.createObjectURL = () => "blob:pack";
    URL.revokeObjectURL = () => {};
    await renderStudio("admin");
    await settle(() => document.body.textContent.includes("导出当前学科知识包"));
    await act(async () => {
      buttonNamed("导出当前学科知识包 (.zip)").click();
    });
    await settle(() => calls.some((row) => row.path.startsWith("/api/admin/knowledge/pack/export?subject_id=math")));

    async function pick(name) {
      const input = document.querySelector("input[name=knowledge-pack]");
      const file = new File(["zip"], name, { type: "application/zip" });
      await act(async () => {
        Object.defineProperty(input, "files", { configurable: true, value: { 0: file, length: 1 } });
        input.dispatchEvent(new Event("change", { bubbles: true }));
      });
    }

    await pick("late.zip");
    await pick("next.zip");
    expect(document.querySelector("[data-preview-token]").getAttribute("data-preview-token")).toBe("");
    const next = pending.find((item) => item.name === "next.zip");
    const late = pending.find((item) => item.name === "late.zip");
    await act(async () => {
      next.resolve(jsonResponse(200, next.body));
    });
    await settle(() => document.querySelector("[data-preview-token]").getAttribute("data-preview-token") === "token-next.zip");
    expect(document.body.textContent).toContain("预演通过");
    expect(document.body.textContent).toContain("知识点");
    await act(async () => {
      late.resolve(jsonResponse(200, late.body));
      await Promise.resolve();
    });
    expect(document.querySelector("[data-preview-token]").getAttribute("data-preview-token")).toBe("token-next.zip");
    await act(async () => {
      buttonNamed("导入并发布 (publish=1)").click();
    });
    await settle(() => document.body.textContent.includes("已导入并发布当前学科知识包"));
    const commit = calls.find((row) => row.path.includes("/api/admin/knowledge/pack/import?dry_run=0&publish=1"));
    expect(commit.options.body.get("preview_token")).toBe("token-next.zip");
    expect(commit.options.body.get("expected_pack_sha256")).toBe("sha-next.zip");
    expect(commit.options.body.get("expected_knowledge_revision")).toBe("rev-next.zip");
    expect(commit.options.body.get("expected_plan_digest")).toBe("plan-next.zip");
    expect(commit.options.body.get("operation_key")).toBeTruthy();
  });

  it("clears the pack binding when the preview has changed", async () => {
    commitStatus = 409;
    URL.createObjectURL = () => "blob:pack";
    URL.revokeObjectURL = () => {};
    await renderStudio("admin");
    await settle(() => document.querySelector("input[name=knowledge-pack]"));
    const input = document.querySelector("input[name=knowledge-pack]");
    const file = new File(["zip"], "one.zip", { type: "application/zip" });
    await act(async () => {
      Object.defineProperty(input, "files", { configurable: true, value: { 0: file, length: 1 } });
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await settle(() => document.querySelector("[data-preview-token]").getAttribute("data-preview-token") === "token-one.zip");
    await act(async () => {
      buttonNamed("导入为草稿 (publish=0)").click();
    });
    await settle(() => document.body.textContent.includes("知识包或库内容已变化，旧预演已作废"));
    expect(document.querySelector("[data-preview-token]").getAttribute("data-preview-token")).toBe("");
  });
});

describe("question bank point link", () => {
  it("applies point_id from the address bar", async () => {
    window.history.pushState({}, "", "/?point_id=kp-1");
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    await act(async () => {
      root.render(<TeacherPage />);
    });
    cleanup = () => {
      act(() => root.unmount());
      host.remove();
    };
    await settle(() => document.body.textContent.includes("按知识点检索仅展示已标该知识点的已核准题目"));
    await settle(() => document.body.textContent.includes("已标有理数") && !document.body.textContent.includes("未标知识点"));
    expect(calls.some((row) => row.path.startsWith("/api/catalog?point_id=kp-1"))).toBe(true);
  });
});
