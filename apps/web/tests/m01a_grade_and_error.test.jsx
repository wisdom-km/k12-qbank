import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { dropSession } from "../src/auth.js";
import { GradePage } from "../src/grade_page.jsx";
import { preparePhoto } from "../src/intake_decode.js";
import { TeacherPage } from "../src/teacher_page.jsx";

vi.mock("../src/intake_decode.js", () => ({
  preparePhoto: vi.fn(async () => ({ payload: "", blob: new Blob(["jpeg"], { type: "image/jpeg" }), thumb: "" })),
}));

const STEM_A = "甲卷题干-唯一";
const STEM_B = "乙卷题干-唯一";

let cleanup = () => {};

beforeEach(() => {
  dropSession();
  preparePhoto.mockReset();
  preparePhoto.mockResolvedValue({ payload: "", blob: new Blob(["jpeg"], { type: "image/jpeg" }), thumb: "" });
});

afterEach(() => {
  cleanup();
  cleanup = () => {};
  vi.unstubAllGlobals();
  dropSession();
});

function suggestion(extra) {
  return {
    run_id: "run-m01a",
    transcription: "2",
    confidence: 0.91,
    verdict: "correct",
    reason: "与标准答案一致",
    judged_by: "local",
    unreadable: false,
    needs_review: false,
    ...extra,
  };
}

function item(orderNo, stem) {
  return {
    order_no: orderNo,
    question_type: "solution",
    stem,
    standard_answer: "2",
    page_no: 1,
    intake_status: "received",
    stale: false,
    suggestion: suggestion(),
    decision: null,
  };
}

function review(paperId, stem, extra) {
  const items = [item(1, stem)];
  return {
    paper_id: paperId,
    student_id: "student-hidden",
    threshold: 0.6,
    confirmed: 0,
    total: items.length,
    correct: 0,
    done: false,
    mismatch_pages: [],
    items,
    ...extra,
  };
}

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((next, fail) => {
    resolve = next;
    reject = fail;
  });
  return { promise, resolve, reject };
}

function setControl(element, value) {
  const prototype = Object.getPrototypeOf(element);
  const setter = Object.getOwnPropertyDescriptor(prototype, "value").set;
  setter.call(element, value);
  element.dispatchEvent(new Event("input", { bubbles: true }));
  element.dispatchEvent(new Event("change", { bubbles: true }));
}

async function flush() {
  await act(async () => {
    for (let step = 0; step < 12; step += 1) await Promise.resolve();
  });
}

function mount(node) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  cleanup = () => {
    act(() => root.unmount());
    host.remove();
  };
  return { host, root };
}

async function renderGrade(paperId, call) {
  const view = mount(
    <MemoryRouter>
      <GradePage paperId={paperId} call={call} />
    </MemoryRouter>,
  );
  await act(async () => {
    view.root.render(
      <MemoryRouter>
        <GradePage paperId={paperId} call={call} />
      </MemoryRouter>,
    );
  });
  return view;
}

async function showPaper(view, paperId, call) {
  await act(async () => {
    view.root.render(
      <MemoryRouter>
        <GradePage paperId={paperId} call={call} />
      </MemoryRouter>,
    );
  });
}

function deskCall(log, reviewOf) {
  return async (url, options) => {
    const path = String(url);
    const method = (options && options.method) || "GET";
    log.push({ url: path, method });
    if (path.endsWith("/review")) return reviewOf(path.split("/")[4], path);
    if (path.endsWith("/papers")) return { papers: [] };
    if (path.endsWith("/students")) return { students: [] };
    if (path.includes("/intake") && method === "GET") return { pages: [] };
    return {};
  };
}

function writesTo(log, paperId) {
  return log.filter((row) => row.method !== "GET" && row.url.includes("/papers/" + paperId + "/"));
}

describe("P0-01 grade paper switch", () => {
  it("drops paper A stems and adopt buttons when paper B review is still pending", async () => {
    const log = [];
    const held = { B: deferred() };
    const call = deskCall(log, (paperId) => (paperId === "B" ? held.B.promise : review("A", STEM_A)));
    const view = await renderGrade("A", call);
    await flush();
    expect(view.host.textContent).toContain(STEM_A);
    await showPaper(view, "B", call);
    expect(view.host.textContent).not.toContain(STEM_A);
    expect([...view.host.querySelectorAll("button")].some((button) => button.textContent === "对采纳建议")).toBe(false);
    expect(view.host.textContent).toContain("正在载入纸卷批改内容");
    const adopt = [...view.host.querySelectorAll("button")].find((button) => button.textContent === "对采纳建议");
    if (adopt) {
      await act(async () => {
        adopt.click();
      });
    }
    expect(writesTo(log, "B").map((row) => row.url)).toEqual([]);
    held.B.resolve(review("B", STEM_B));
    await flush();
    expect(view.host.textContent).toContain(STEM_B);
    expect(view.host.textContent).not.toContain(STEM_A);
  });

  it("shows the load error and no paper A card when paper B review fails", async () => {
    const log = [];
    const call = deskCall(log, (paperId) => {
      if (paperId === "B") return Promise.reject(new TypeError("Failed to fetch"));
      return review("A", STEM_A);
    });
    const view = await renderGrade("A", call);
    await flush();
    await showPaper(view, "B", call);
    await flush();
    expect(view.host.textContent).not.toContain(STEM_A);
    expect(view.host.textContent).not.toContain("Failed to fetch");
    expect(view.host.textContent).toContain("无法连接到服务，请检查网络后重试");
    expect([...view.host.querySelectorAll("button")].some((button) => button.textContent === "重试")).toBe(true);
    expect([...view.host.querySelectorAll("button")].some((button) => button.textContent === "对采纳建议")).toBe(false);
    expect(writesTo(log, "B")).toEqual([]);
  });

  it("ignores paper A's late refresh when the desk has already moved to paper B", async () => {
    const log = [];
    const late = deferred();
    let readsA = 0;
    const call = deskCall(log, (paperId) => {
      if (paperId === "A") {
        readsA += 1;
        return readsA > 1 ? late.promise : review("A", STEM_A);
      }
      return review("B", STEM_B);
    });
    const view = await renderGrade("A", call);
    await flush();
    const adopt = [...view.host.querySelectorAll("button")].find((button) => button.textContent === "对采纳建议");
    await act(async () => {
      adopt.click();
    });
    await showPaper(view, "B", call);
    await flush();
    late.resolve(review("A", STEM_A));
    await flush();
    expect(view.host.textContent).not.toContain(STEM_A);
    expect(view.host.textContent).toContain(STEM_B);
    const decisions = log.filter((row) => row.url.includes("/decision"));
    expect(decisions.map((row) => row.url)).toEqual(["/api/practice/papers/A/items/1/decision"]);
  });

  it("keeps paper A when a late paper B review arrives after switching back", async () => {
    const log = [];
    const held = { B: deferred() };
    const call = deskCall(log, (paperId) => (paperId === "B" ? held.B.promise : review(paperId, paperId === "A" ? STEM_A : STEM_B)));
    const view = await renderGrade("A", call);
    await flush();
    await showPaper(view, "B", call);
    await showPaper(view, "A", call);
    await flush();
    held.B.resolve(review("B", STEM_B));
    await flush();
    expect(view.host.textContent).toContain(STEM_A);
    expect(view.host.textContent).not.toContain(STEM_B);
    expect(writesTo(log, "B")).toEqual([]);
  });

  it("closes the bulk preview and sends no adopt when the paper changes", async () => {
    const log = [];
    const held = { B: deferred() };
    const call = deskCall(log, (paperId) => (paperId === "B" ? held.B.promise : review("A", STEM_A)));
    const view = await renderGrade("A", call);
    await flush();
    const open = [...view.host.querySelectorAll("button")].find((button) => button.textContent.startsWith("一次采用"));
    await act(async () => {
      open.click();
    });
    expect(view.host.querySelector('[aria-label="确认采用"]')).toBeTruthy();
    await showPaper(view, "B", call);
    expect(view.host.querySelector('[aria-label="确认采用"]')).toBeNull();
    expect(view.host.textContent).not.toContain(STEM_A);
    expect(log.filter((row) => row.url.includes("adopt-confident"))).toEqual([]);
    held.B.resolve(review("B", STEM_B));
    await flush();
  });

  it("drops an open revise draft and sends no decision when the paper changes", async () => {
    const log = [];
    const held = { B: deferred() };
    const call = deskCall(log, (paperId) => (paperId === "B" ? held.B.promise : review("A", STEM_A)));
    const view = await renderGrade("A", call);
    await flush();
    const revise = [...view.host.querySelectorAll("button")].find((button) => button.textContent === "写评语");
    await act(async () => {
      revise.click();
    });
    expect(view.host.querySelector('[aria-label="评语"]')).toBeTruthy();
    await showPaper(view, "B", call);
    const save = [...view.host.querySelectorAll("button")].find((button) => button.textContent === "保存改判");
    if (save) {
      await act(async () => {
        save.click();
      });
    }
    expect(view.host.querySelector('[aria-label="评语"]')).toBeNull();
    expect(view.host.textContent).not.toContain(STEM_A);
    expect(log.filter((row) => row.url.includes("/decision")).map((row) => row.url)).toEqual([]);
    held.B.resolve(review("B", STEM_B));
    await flush();
  });
});

describe("P0-02 mismatch page", () => {
  async function openMismatch(pages, nextReview) {
    const log = [];
    let current = review("paper-m", STEM_A, { mismatch_pages: pages });
    const call = deskCall(log, () => (typeof nextReview === "function" ? nextReview() : current));
    const view = await renderGrade("paper-m", call);
    await flush();
    return {
      log,
      view,
      call,
      replace(body) {
        current = body;
      },
    };
  }

  async function chooseFile(host) {
    const input = host.querySelector('input[aria-label="重新定位这张照片"]');
    const file = new File(["img"], "page.jpg", { type: "image/jpeg" });
    Object.defineProperty(input, "files", { configurable: true, value: [file] });
    await act(async () => {
      input.dispatchEvent(new Event("change", { bubbles: true }));
      for (let step = 0; step < 12; step += 1) await Promise.resolve();
    });
    return input;
  }

  it("puts the replacement on page 2 when mismatch is only page 2 and the select was not touched", async () => {
    const desk = await openMismatch([2]);
    const select = desk.view.host.querySelector('[aria-label="重新定位的页"]');
    expect(select.value).toBe("2");
    await chooseFile(desk.view.host);
    const puts = desk.log.filter((row) => row.method === "PUT").map((row) => row.url);
    expect(puts).toEqual(["/api/practice/papers/paper-m/pages/2/intake?located_by=manual&replace=true"]);
    expect(puts.some((url) => url.includes("/pages/1/"))).toBe(false);
  });

  it("blocks the upload until a page is chosen when mismatch has several pages", async () => {
    const desk = await openMismatch([2, 3]);
    const select = desk.view.host.querySelector('[aria-label="重新定位的页"]');
    expect(select.value).toBe("");
    expect(select.options[0].textContent).toBe("请选择异常页");
    const input = await chooseFile(desk.view.host);
    expect(input.disabled).toBe(true);
    expect(desk.log.filter((row) => row.method === "PUT")).toEqual([]);
    expect(desk.view.host.textContent).toContain("请先选择异常页");
    await act(async () => {
      setControl(select, "3");
    });
    input.disabled = false;
    await chooseFile(desk.view.host);
    expect(desk.log.filter((row) => row.method === "PUT").map((row) => row.url)).toEqual([
      "/api/practice/papers/paper-m/pages/3/intake?located_by=manual&replace=true",
    ]);
  });

  it("drops page 1 when mismatch changes from pages 1 and 3 to page 3 while the photo is still being read", async () => {
    const log = [];
    const photo = deferred();
    preparePhoto.mockImplementation(() => photo.promise);
    const call = deskCall(log, () => review("paper-m", STEM_A, { mismatch_pages: [1, 3] }));
    const view = await renderGrade("paper-m", call);
    await flush();
    const select = view.host.querySelector('[aria-label="重新定位的页"]');
    await act(async () => {
      setControl(select, "1");
    });
    const input = view.host.querySelector('input[aria-label="重新定位这张照片"]');
    const file = new File(["img"], "page.jpg", { type: "image/jpeg" });
    Object.defineProperty(input, "files", { configurable: true, value: [file] });
    await act(async () => {
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
    const next = deskCall(log, () => review("paper-m", STEM_A, { mismatch_pages: [3] }));
    await showPaper(view, "paper-m", next);
    await flush();
    await act(async () => {
      photo.resolve({ payload: "", blob: new Blob(["jpeg"], { type: "image/jpeg" }), thumb: "" });
      for (let step = 0; step < 12; step += 1) await Promise.resolve();
    });
    expect(log.filter((row) => row.method === "PUT")).toEqual([]);
    expect(view.host.textContent).toContain("纸卷或异常页已变化，请重新确认后再上传");
    expect(view.host.querySelector('[aria-label="重新定位的页"]').value).toBe("3");
  });

  it("sends no intake when the paper changes while the photo is still being read", async () => {
    const log = [];
    const photo = deferred();
    const heldB = deferred();
    preparePhoto.mockImplementation(() => photo.promise);
    const call = deskCall(log, (paperId) => {
      if (paperId === "B") return heldB.promise;
      return review("A", STEM_A, { mismatch_pages: [2] });
    });
    const view = await renderGrade("A", call);
    await flush();
    const input = view.host.querySelector('input[aria-label="重新定位这张照片"]');
    const file = new File(["img"], "page.jpg", { type: "image/jpeg" });
    Object.defineProperty(input, "files", { configurable: true, value: [file] });
    await act(async () => {
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
    expect(preparePhoto).toHaveBeenCalledTimes(1);
    await showPaper(view, "B", call);
    await act(async () => {
      photo.resolve({ payload: "", blob: new Blob(["jpeg"], { type: "image/jpeg" }), thumb: "" });
      for (let step = 0; step < 12; step += 1) await Promise.resolve();
    });
    expect(log.filter((row) => row.method === "PUT")).toEqual([]);
    expect(view.host.textContent).toContain("纸卷或异常页已变化，请重新确认后再上传");
    expect(view.host.textContent).not.toContain(STEM_A);
    heldB.resolve(review("B", STEM_B, { mismatch_pages: [] }));
    await flush();
    expect(log.filter((row) => row.method === "PUT")).toEqual([]);
  });
});

function jsonResponse(body) {
  return {
    ok: true,
    status: 200,
    headers: { get: () => "" },
    text: async () => JSON.stringify(body),
  };
}

const teacher = {
  role: "teacher",
  display_name: "teacher-synth",
  csrf_token: "csrf-test",
  actor_teacher_id: "teacher-synth",
  user_id: "teacher-synth",
  student_ids: ["student-synth"],
  question_version_id: "q-v1",
};

const catalogRow = {
  question_version_id: "q-v1",
  subject_id: "math",
  stem: "已恢复题干",
  answer_text: "2",
  question_approved: true,
  answer_approved: true,
  retired: false,
};

function teacherBody(path, session) {
  if (path === "/api/session") return { ...teacher, ...session };
  if (path === "/api/catalog") return { items: [catalogRow] };
  if (path.startsWith("/api/catalog/")) return catalogRow;
  if (path.split("?")[0] === "/api/practice/papers") return { count: 0, papers: [] };
  if (path === "/api/students") return { students: [] };
  if (path === "/api/knowledge/points") return { points: [] };
  if (path === "/api/layout/templates") return { templates: [] };
  return {};
}

describe("ENG-03 teacher load error", () => {
  it("shows a Chinese retry and no fake zero when the first load throws Failed to fetch", async () => {
    let fail = true;
    vi.stubGlobal("fetch", vi.fn(async (path) => {
      if (fail) throw new TypeError("Failed to fetch");
      return jsonResponse(teacherBody(String(path), { legacy_confirm_enabled: false }));
    }));
    const view = mount(
      <MemoryRouter>
        <TeacherPage />
      </MemoryRouter>,
    );
    await act(async () => {
      view.root.render(
        <MemoryRouter>
          <TeacherPage />
        </MemoryRouter>,
      );
    });
    await flush();
    expect(view.host.textContent).not.toContain("Failed to fetch");
    expect(view.host.textContent).not.toContain("Load failed");
    expect(view.host.textContent).not.toContain("NetworkError");
    expect(view.host.textContent).toContain("无法连接到服务，请检查网络或本地证书后重试");
    expect([...view.host.querySelectorAll("h2")].some((node) => node.textContent === "确认")).toBe(false);
    expect(view.host.textContent).not.toContain("可出卷 (0)");
    expect(view.host.textContent).not.toContain("待核验 (0)");
    const reload = [...view.host.querySelectorAll("button")].find((button) => button.textContent === "重新加载");
    expect(reload).toBeTruthy();
    const issue = [...view.host.querySelectorAll("button")].find((button) => button.textContent === "出卷");
    expect(issue.disabled).toBe(true);
    const title = view.host.querySelector('[aria-label="纸卷名称"]');
    await act(async () => {
      setControl(title, "草稿卷名");
    });
    await act(async () => {
      reload.click();
    });
    await flush();
    expect(view.host.querySelector('[aria-label="纸卷名称"]').value).toBe("草稿卷名");
    fail = false;
    const again = [...view.host.querySelectorAll("button")].find((button) => button.textContent === "重新加载");
    await act(async () => {
      again.click();
    });
    await flush();
    expect(view.host.textContent).toContain("已恢复题干");
    expect(view.host.textContent).toContain("可出卷 (1)");
    expect(view.host.textContent).not.toContain("无法连接到服务，请检查网络或本地证书后重试");
    expect([...view.host.querySelectorAll("h2")].some((node) => node.textContent === "确认")).toBe(false);
    expect(view.host.querySelector('[aria-label="纸卷名称"]').value).toBe("草稿卷名");
  });

  it("keeps the legacy confirm panel when a development session still allows it", async () => {
    vi.stubGlobal("fetch", vi.fn(async (path) => jsonResponse(teacherBody(String(path), { legacy_confirm_enabled: true }))));
    const view = mount(
      <MemoryRouter>
        <TeacherPage />
      </MemoryRouter>,
    );
    await act(async () => {
      view.root.render(
        <MemoryRouter>
          <TeacherPage />
        </MemoryRouter>,
      );
    });
    await flush();
    expect(view.host.textContent).toContain("当前老师：teacher-synth");
    expect([...view.host.querySelectorAll("h2")].some((node) => node.textContent === "确认")).toBe(true);
    expect(view.host.textContent).not.toContain("Failed to fetch");
  });

  it("hides the legacy confirm panel when a development session turns it off", async () => {
    vi.stubGlobal("fetch", vi.fn(async (path) => jsonResponse(teacherBody(String(path), { legacy_confirm_enabled: false }))));
    const view = mount(
      <MemoryRouter>
        <TeacherPage />
      </MemoryRouter>,
    );
    await act(async () => {
      view.root.render(
        <MemoryRouter>
          <TeacherPage />
        </MemoryRouter>,
      );
    });
    await flush();
    expect(view.host.textContent).toContain("当前老师：teacher-synth");
    expect([...view.host.querySelectorAll("h2")].some((node) => node.textContent === "确认")).toBe(false);
    expect(view.host.textContent).toContain("可出卷 (1)");
  });
});
