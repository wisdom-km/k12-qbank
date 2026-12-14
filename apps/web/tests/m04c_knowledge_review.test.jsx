import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { invalidateAcademicCache } from "../src/academic_subjects.js";
import { KnowledgeStudio } from "../src/knowledge_studio.jsx";

const FORMULA = "数轴上到原点的距离。\n\n$$|a| = a$$";

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (String(name).toLowerCase() === "x-request-id" ? "req-m04c" : null) },
    text: async () => JSON.stringify(body),
    blob: async () => new Blob([JSON.stringify(body)], { type: "application/json" }),
  };
}

function imageResponse() {
  return {
    ok: true,
    status: 200,
    headers: { get: (name) => (String(name).toLowerCase() === "content-type" ? "image/png" : null) },
    text: async () => "",
    blob: async () => new Blob([Uint8Array.from([0x89, 0x50, 0x4e, 0x47])], { type: "image/png" }),
  };
}

function point(id, name) {
  return {
    point_id: id,
    subject_id: "math",
    name,
    grade_band: "junior",
    parent_id: "",
    prerequisite_ids: [],
    chapter_name: "第一章 有理数",
    status: "approved",
    current_version: 1,
    merged_into_id: "",
  };
}

function queueItem(card, pending, active, similar) {
  return { card, pending_version: pending, active_version: active, similar_points: similar };
}

let calls = [];
let queue = [];
let points = [];
let methods = [];

function seed() {
  points = [point("g7a-absolute", "绝对值")];
  methods = [{ method_id: "g7a-case", subject_id: "math", display_name: "分类讨论", status: "approved", current_version: 1 }];
  queue = [
    queueItem(
      {
        card_id: "ocr-abs",
        card_type: "concept",
        subject_id: "math",
        title: "绝对值",
        scope: "org_standard",
        owner_user_id: "",
        point_ids: [],
        method_id: "",
        status: "pending_review",
        active_version_no: 0,
        latest_version_no: 1,
        origin: "ocr",
        source_ref: "",
        created_by: "admin",
        created_at: "2026-12-15T00:00:00Z",
      },
      {
        version_no: 1,
        title: "绝对值",
        review_status: "pending_review",
        sections: [{ heading: "识别正文", body: FORMULA }],
        source_book: "七上",
        source_page: "12",
        ocr_crop_file_id: "file-abc",
        has_crop_image: true,
        confidence: 0.42,
        uncertainty_reason: "符号不清",
        created_by: "admin",
        created_at: "2026-12-15T00:00:00Z",
      },
      null,
      [{ point_id: "g7a-absolute", name: "绝对值", chapter_name: "第一章 有理数", match_kind: "exact" }],
    ),
    queueItem(
      {
        card_id: "sug-live",
        card_type: "concept",
        subject_id: "math",
        title: "已发布绝对值",
        scope: "org_standard",
        owner_user_id: "",
        point_ids: ["g7a-absolute"],
        method_id: "",
        status: "approved",
        active_version_no: 1,
        latest_version_no: 2,
        origin: "manual",
        source_ref: "",
        created_by: "admin",
        created_at: "2026-12-15T00:00:00Z",
      },
      {
        version_no: 2,
        title: "建议改标题",
        review_status: "pending_review",
        sections: [{ heading: "正文", body: "没有公式" }],
        source_book: "",
        source_page: "",
        ocr_crop_file_id: "",
        has_crop_image: false,
        confidence: null,
        uncertainty_reason: "",
        created_by: "teacher",
        created_at: "2026-12-15T01:00:00Z",
      },
      { version_no: 1, title: "已发布绝对值", review_status: "approved", sections: [{ heading: "正文", body: "v1" }] },
      [],
    ),
  ];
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
  if (url.pathname === "/api/knowledge/review-queue") return jsonResponse(200, { items: queue });
  if (url.pathname === "/api/knowledge/points" && method === "GET") return jsonResponse(200, { points });
  if (url.pathname === "/api/knowledge/points" && method === "POST") {
    const body = JSON.parse(options.body || "{}");
    if (body.parent_id && body.parent_id === body.point_id) {
      return jsonResponse(409, { code: "knowledge_cycle_detected", message: "knowledge_cycle_detected" });
    }
    const created = point(body.point_id, body.name);
    points = points.concat(created);
    return jsonResponse(200, created);
  }
  if (url.pathname === "/api/knowledge/methods" && method === "GET") return jsonResponse(200, { methods });
  if (url.pathname === "/api/knowledge/textbook/tree") return jsonResponse(200, { nodes: [] });
  if (url.pathname === "/api/knowledge/cards" && method === "GET") return jsonResponse(200, { cards: [] });
  if (url.pathname === "/api/knowledge/cards" && method === "POST") {
    const body = JSON.parse(options.body || "{}");
    queue = queue.concat(queueItem(
      {
        card_id: body.card_id,
        card_type: body.card_type,
        subject_id: body.subject_id,
        title: body.title,
        scope: "org_standard",
        point_ids: [],
        method_id: "",
        status: "pending_review",
        active_version_no: 0,
        origin: body.origin,
      },
      {
        version_no: 1,
        title: body.title,
        sections: body.sections || [],
        source_book: body.source_book || "",
        source_page: body.source_page || "",
        ocr_crop_file_id: body.ocr_crop_file_id || "",
        has_crop_image: Boolean(body.ocr_crop_file_id),
        confidence: body.confidence,
        uncertainty_reason: body.uncertainty_reason || "",
        review_status: "pending_review",
      },
      null,
      [],
    ));
    return jsonResponse(200, { card: { card_id: body.card_id, status: "pending_review" }, latest_version: { version_no: 1, review_status: "pending_review" } });
  }
  if (url.pathname === "/api/knowledge/crop-images" && method === "POST") {
    return jsonResponse(200, { file_id: "file-uploaded" });
  }
  const crop = /^\/api\/knowledge\/cards\/([^/]+)\/versions\/(\d+)\/crop-image$/.exec(url.pathname);
  if (crop && method === "GET") return imageResponse();
  const binding = /^\/api\/knowledge\/cards\/([^/]+)\/binding$/.exec(url.pathname);
  if (binding && method === "PUT") {
    const body = JSON.parse(options.body || "{}");
    const cardId = decodeURIComponent(binding[1]);
    queue = queue.map((item) => (item.card.card_id === cardId ? { ...item, card: { ...item.card, point_ids: body.point_ids, method_id: body.method_id } } : item));
    return jsonResponse(200, { card: { card_id: cardId, point_ids: body.point_ids, method_id: body.method_id, status: "pending_review" } });
  }
  const versions = /^\/api\/knowledge\/cards\/([^/]+)\/versions$/.exec(url.pathname);
  if (versions && method === "POST") {
    const body = JSON.parse(options.body || "{}");
    const cardId = decodeURIComponent(versions[1]);
    queue = queue.map((item) => {
      if (item.card.card_id !== cardId) return item;
      const nextNo = item.pending_version.version_no + 1;
      return {
        ...item,
        pending_version: { ...item.pending_version, version_no: nextNo, title: body.title, sections: body.sections, source_book: body.source_book, source_page: body.source_page },
      };
    });
    const saved = queue.find((item) => item.card.card_id === cardId);
    return jsonResponse(200, { latest_version: { version_no: saved.pending_version.version_no } });
  }
  const approve = /^\/api\/knowledge\/cards\/([^/]+)\/versions\/(\d+)\/approve$/.exec(url.pathname);
  if (approve && method === "POST") {
    queue = queue.filter((item) => item.card.card_id !== decodeURIComponent(approve[1]));
    return jsonResponse(200, { card: { status: "approved", active_version_no: Number(approve[2]) } });
  }
  const reject = /^\/api\/knowledge\/cards\/([^/]+)\/versions\/(\d+)\/reject$/.exec(url.pathname);
  if (reject && method === "POST") {
    queue = queue.filter((item) => item.card.card_id !== decodeURIComponent(reject[1]));
    return jsonResponse(200, { card: { status: "approved" } });
  }
  return jsonResponse(404, { code: "not_found", message: "not_found" });
}

let cleanup = () => {};
let sizeGetters = [];

beforeEach(() => {
  document.body.innerHTML = "";
  invalidateAcademicCache();
  seed();
  installFetch();
  URL.createObjectURL = () => "blob:m04c-crop";
  URL.revokeObjectURL = () => {};
  sizeGetters = ["clientWidth", "clientHeight"].map((name) => {
    const previous = Object.getOwnPropertyDescriptor(HTMLElement.prototype, name);
    Object.defineProperty(HTMLElement.prototype, name, {
      configurable: true,
      get() {
        const wide = this.closest && this.closest("[data-crop-fullscreen]");
        if (this.hasAttribute && this.hasAttribute("data-crop-fit")) return name === "clientWidth" ? 400 : 300;
        if (wide && String(this.className).includes("overflow-auto")) return name === "clientWidth" ? 640 : 480;
        return 0;
      },
    });
    return { name, previous };
  });
});

afterEach(() => {
  cleanup();
  cleanup = () => {};
  for (const item of sizeGetters) {
    if (item.previous) Object.defineProperty(HTMLElement.prototype, item.name, item.previous);
  }
  sizeGetters = [];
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

async function renderStudio(role) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(
      <MemoryRouter>
        <KnowledgeStudio role={role} showPack={role === "admin"} csrfToken="csrf-m04c" />
      </MemoryRouter>,
    );
  });
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
}

async function openReview() {
  await renderStudio("admin");
  await settle(() => document.body.textContent.includes("待核验草稿箱 (2)"));
  await act(async () => {
    buttonNamed("待核验草稿箱 (2)").click();
  });
  await settle(() => document.querySelector("[data-review-workbench]"));
}

function loadCrop() {
  const image = document.querySelector("[data-crop-image='1']");
  Object.defineProperty(image, "naturalWidth", { configurable: true, value: 200 });
  Object.defineProperty(image, "naturalHeight", { configurable: true, value: 100 });
  act(() => {
    image.dispatchEvent(new Event("load"));
  });
}

describe("knowledge review workbench", () => {
  it("shows the draft box only to an admin", async () => {
    await renderStudio("teacher");
    await settle(() => document.body.textContent.includes("标准库查阅 + 个人备课补充模式"));
    expect(document.body.textContent).not.toContain("待核验草稿箱");
    expect(calls.some((row) => row.path.includes("/api/knowledge/review-queue"))).toBe(false);

    cleanup();
    calls = [];
    await renderStudio("admin");
    await settle(() => document.querySelector("[data-review-entry]"));
    expect(document.querySelector("[data-review-entry]").textContent).toContain("待核验草稿箱 (2)");
    expect(calls.some((row) => row.path.includes("/api/knowledge/review-queue"))).toBe(true);
  });

  it("reviews a crop beside the formula and links a similar point", async () => {
    await openReview();
    await settle(() => document.querySelector("[data-crop-image='1']"));
    expect(document.body.textContent).toContain("OCR 识别");
    expect(document.body.textContent).toContain("42%");
    expect(document.querySelector("[data-uncertainty]").textContent).toBe("不确定原因：符号不清");
    expect(document.querySelector("[data-review-preview] .katex")).not.toBeNull();
    expect(document.querySelector("[data-similar-points]").textContent).toContain("绝对值");

    loadCrop();
    const image = document.querySelector("[data-crop-image='1']");
    expect(image.getAttribute("width")).toBe("400");
    expect(image.getAttribute("height")).toBe("200");
    await act(async () => {
      buttonNamed("50%").click();
    });
    expect(image.getAttribute("width")).toBe("200");
    expect(image.getAttribute("height")).toBe("100");
    await act(async () => {
      buttonNamed("全屏放大").click();
    });
    expect(document.querySelector("[data-crop-fullscreen]")).not.toBeNull();
    const full = document.querySelector("[data-crop-image='full']");
    expect(full.getAttribute("width")).toBe("640");
    expect(full.getAttribute("height")).toBe("320");
    await act(async () => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    });
    expect(document.querySelector("[data-crop-fullscreen]")).toBeNull();
    await act(async () => {
      buttonNamed("重置适配").click();
    });
    expect(document.querySelector("[data-crop-fit]").getAttribute("data-crop-fit")).toBe("1");
    expect(image.getAttribute("width")).toBe("400");

    const link = document.querySelector("[data-similar-point='g7a-absolute'] button");
    await act(async () => {
      link.click();
    });
    await settle(() => calls.some((row) => row.path.includes("/binding") && row.options.method === "PUT"));
    const bound = calls.filter((row) => row.path.includes("/binding")).pop();
    expect(JSON.parse(bound.options.body).point_ids).toContain("g7a-absolute");

    await act(async () => {
      buttonNamed("新建知识点并关联").click();
    });
    setValue(document.querySelector("[name=review-point-id]"), "g7a-loop");
    setValue(document.querySelector("[name=review-point-name]"), "回路点");
    setValue(document.querySelector("[name=review-point-parent]"), "g7a-loop");
    await act(async () => {
      buttonNamed("创建并关联").click();
    });
    await settle(() => document.body.textContent.includes("目录成环，已拒绝保存。请调整父级或先修，避免指向自己或形成回路。"));
    setValue(document.querySelector("[name=review-point-parent]"), "");
    await act(async () => {
      buttonNamed("创建并关联").click();
    });
    await settle(() => calls.filter((row) => row.path === "/api/knowledge/points" && row.options.method === "POST").length >= 2);

    setValue(document.querySelector("[name=review-body-0]"), FORMULA + "\n\n修订");
    await act(async () => {
      buttonNamed("保存修改（保留待核验）").click();
    });
    await settle(() => calls.some((row) => row.path === "/api/knowledge/cards/ocr-abs/versions" && row.options.method === "POST"));
    expect(document.body.textContent).toContain("待核验草稿箱 (2)");

    await act(async () => {
      document.querySelector("[data-review-card='sug-live']").click();
    });
    await settle(() => document.querySelector("[data-crop-empty]"));
    expect(document.querySelector("[data-crop-empty]").textContent).toBe("该草稿未附带原图切片，可对照书目页码直接核验");
    expect(document.querySelector("[data-published-guard]").textContent).toBe("当前已发布为 v1，核验退回或暂存不会影响已发布版本");
    expect(document.body.textContent).toContain("教师建议");
    setValue(document.querySelector("[name=review-reject-reason]"), "看不清");
    await act(async () => {
      buttonNamed("退回草稿").click();
    });
    await settle(() => calls.some((row) => row.path.includes("/sug-live/versions/2/reject")));
    const rejected = calls.filter((row) => row.path.includes("/reject")).pop();
    expect(JSON.parse(rejected.options.body).reason).toBe("看不清");
    await settle(() => document.body.textContent.includes("待核验草稿箱 (1)"));

    await act(async () => {
      document.querySelector("[data-review-card='ocr-abs']").click();
    });
    setValue(document.querySelector("[name=review-title]"), "绝对值（核验后）");
    await act(async () => {
      buttonNamed("核准并发布").click();
    });
    await settle(() => calls.some((row) => /\/ocr-abs\/versions\/\d+\/approve$/.test(new URL(row.path, "http://127.0.0.1").pathname)));
    await settle(() => document.body.textContent.includes("待核验草稿箱 (0)"));
    expect(document.body.textContent).toContain("当前学科没有待核验草稿");
  });

  it("accepts a local crop when an admin files an OCR draft", async () => {
    await openReview();
    await act(async () => {
      buttonNamed("+ 录入 OCR / AI 草稿").click();
    });
    setValue(document.querySelector("[name=draft-title]"), "绝对值草稿");
    setValue(document.querySelector("[name=draft-body]"), "$$|a|$$");
    setValue(document.querySelector("[name=draft-confidence]"), "0.42");
    setValue(document.querySelector("[name=draft-uncertainty]"), "笔画粘连");
    const input = document.querySelector("[name=draft-crop]");
    const file = new File([Uint8Array.from([0x89, 0x50, 0x4e, 0x47])], "crop.png", { type: "image/png" });
    Object.defineProperty(input, "files", { configurable: true, value: [file] });
    input.dispatchEvent(new Event("change", { bubbles: true }));
    await act(async () => {
      buttonNamed("保存为待核验草稿").click();
    });
    await settle(() => calls.some((row) => row.path === "/api/knowledge/crop-images"));
    const upload = calls.find((row) => row.path === "/api/knowledge/crop-images");
    expect(upload.options.body).toBeInstanceOf(FormData);
    expect(String((upload.options.headers || {})["Content-Type"] || "")).not.toContain("application/json");
    await settle(() => calls.some((row) => row.path === "/api/knowledge/cards" && row.options.method === "POST"));
    const created = calls.find((row) => row.path === "/api/knowledge/cards" && row.options.method === "POST");
    const body = JSON.parse(created.options.body);
    expect(body.origin).toBe("ocr");
    expect(body.ocr_crop_file_id).toBe("file-uploaded");
    expect(body.confidence).toBe(0.42);
    expect(body.uncertainty_reason).toBe("笔画粘连");
    expect(body.status).toBe("pending_review");
  });

  it("saves an edited body as v2 before approving that version", async () => {
    await openReview();
    await settle(() => document.querySelector("[name=review-body-0]"));
    setValue(document.querySelector("[name=review-body-0]"), FORMULA + "\n\n核验修订");
    await act(async () => {
      buttonNamed("核准并发布").click();
    });
    await settle(() => calls.some((row) => /\/ocr-abs\/versions\/2\/approve$/.test(new URL(row.path, "http://127.0.0.1").pathname)));
    const versionCall = calls.findIndex((row) => row.path === "/api/knowledge/cards/ocr-abs/versions" && row.options.method === "POST");
    const approveCall = calls.findIndex((row) => /\/ocr-abs\/versions\/2\/approve$/.test(new URL(row.path, "http://127.0.0.1").pathname) && String((row.options && row.options.method) || "GET").toUpperCase() === "POST");
    expect(versionCall).toBeGreaterThanOrEqual(0);
    expect(approveCall).toBeGreaterThan(versionCall);
    expect(JSON.parse(calls[versionCall].options.body).sections[0].body).toContain("核验修订");
    await settle(() => document.body.textContent.includes("待核验草稿箱 (1)"));
    expect(document.querySelector("[data-review-card='ocr-abs']")).toBeNull();
    expect(document.querySelector("[data-review-card='sug-live']")).not.toBeNull();
  });

  it("creates and links a point when no similar point is listed", async () => {
    await openReview();
    await act(async () => {
      document.querySelector("[data-review-card='sug-live']").click();
    });
    await settle(() => document.querySelector("[data-similar-empty='1']"));
    expect(document.querySelector("[data-similar-empty='1']").textContent).toBe("当前标题未匹配到已有知识点，可直接新建并关联");
    await act(async () => {
      buttonNamed("新建知识点并关联").click();
    });
    setValue(document.querySelector("[name=review-point-id]"), "g7a-fresh");
    setValue(document.querySelector("[name=review-point-name]"), "新知识点");
    await act(async () => {
      buttonNamed("创建并关联").click();
    });
    await settle(() => calls.some((row) => row.path.includes("/sug-live/binding") && row.options.method === "PUT"));
    const pointCall = calls.findIndex((row) => row.path === "/api/knowledge/points" && row.options.method === "POST");
    const bindCall = calls.findIndex((row) => row.path.includes("/sug-live/binding") && row.options.method === "PUT");
    expect(pointCall).toBeGreaterThanOrEqual(0);
    expect(bindCall).toBeGreaterThan(pointCall);
    expect(JSON.parse(calls[pointCall].options.body).point_id).toBe("g7a-fresh");
    expect(JSON.parse(calls[bindCall].options.body).point_ids).toContain("g7a-fresh");
  });
});
