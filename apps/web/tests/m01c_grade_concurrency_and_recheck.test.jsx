import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { GradePage } from "../src/grade_page.jsx";

let cleanup = () => {};

afterEach(() => {
  cleanup();
  cleanup = () => {};
});

function suggestion(extra) {
  return {
    run_id: "run-m01c",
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

function item(orderNo, extra) {
  return {
    order_no: orderNo,
    question_type: "solution",
    stem: "计算：(-3)+5",
    standard_answer: "2",
    page_no: 1,
    intake_status: "received",
    stale: false,
    needs_recheck: false,
    suggestion: suggestion(),
    decision: null,
    ...extra,
  };
}

function review(items, extra) {
  return {
    paper_id: "paper-m01c",
    student_id: "student-hidden",
    threshold: 0.6,
    confirmed: 0,
    total: items.length,
    correct: 0,
    done: false,
    recheck_count: items.filter((row) => row.needs_recheck).length,
    mismatch_pages: [],
    items,
    ...extra,
  };
}

function decision(extra) {
  return {
    decision_id: "decision-1",
    verdict: "incorrect",
    source: "manual",
    comment: "旧评语",
    corrected_transcription: "旧转写",
    ...extra,
  };
}

async function renderGrade(call) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(
      <MemoryRouter>
        <GradePage paperId="paper-m01c" call={call} />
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

function buttonNamed(host, text) {
  return [...host.querySelectorAll("button")].find((node) => node.textContent === text);
}

function refused(code, message, body) {
  const error = new Error(message);
  error.code = code;
  error.body = { code, message, ...body };
  return error;
}

describe("grade concurrency and recheck", () => {
  it("submits the frozen bulk snapshot and keeps the count on that snapshot", async () => {
    const posts = [];
    const opened = review([
      item(1, { suggestion: suggestion({ verdict: "correct", confidence: 0.95 }) }),
      item(2, { intake_status: "missing", suggestion: suggestion({ confidence: 0.99 }) }),
      item(3, {
        needs_recheck: true,
        decision: decision(),
        suggestion: suggestion({ confidence: 0.99, verdict: "incorrect" }),
      }),
    ]);
    const host = await renderGrade(async (url, options) => {
      if (options && options.method === "POST") {
        posts.push(JSON.parse(options.body));
        return {};
      }
      if (String(url).endsWith("/review")) return opened;
      return { papers: [], students: [], pages: [] };
    });
    const bulk = buttonNamed(host, "采用全部高把握本机判结果 (1 题)");
    expect(bulk).toBeTruthy();
    expect(buttonNamed(host, "采用全部高把握本机判结果 (2 题)")).toBeFalsy();
    expect(buttonNamed(host, "采用全部高把握本机判结果 (3 题)")).toBeFalsy();
    const now = 1700000000000;
    const randoms = [];
    const originalNow = Date.now;
    const originalRandom = Math.random;
    Date.now = () => now;
    Math.random = () => {
      const value = randoms.length === 0 ? 0.123456789 : 0.987654321;
      randoms.push(value);
      return value;
    };
    try {
      await act(async () => {
        bulk.click();
      });
      const dialog = host.querySelector('[role="dialog"]');
      expect(dialog.textContent).toContain("将采用第 1 题");
      expect(dialog.textContent).toContain("第 1 题 · 对");
      expect(dialog.textContent).not.toContain("第 2 题");
      expect(dialog.textContent).not.toContain("第 3 题");
      expect(host.textContent).toContain("采用全部高把握本机判结果 (1 题)");
      opened.items.push(item(4, { suggestion: suggestion({ verdict: "incorrect", confidence: 0.99 }) }));
      opened.items[0].suggestion = suggestion({ verdict: "incorrect", confidence: 0.99 });
      const confirm = buttonNamed(dialog, "确认采用");
      await act(async () => {
        confirm.click();
        await Promise.resolve();
        await Promise.resolve();
      });
    } finally {
      Date.now = originalNow;
      Math.random = originalRandom;
    }
    expect(randoms).toEqual([0.123456789]);
    expect(posts).toHaveLength(1);
    const frozenKey = "op-" + now.toString(36) + "-" + (0.123456789).toString(36).slice(2, 10);
    expect(posts[0].operation_key).toBe(frozenKey);
    expect(posts[0].expected_threshold).toBe(0.6);
    expect(posts[0].items.map((row) => row.order_no)).toEqual([1]);
    expect(posts[0].items[0].verdict).toBe("correct");
  });

  it("disables the bulk confirm button while the frozen snapshot is in flight", async () => {
    let release = () => {};
    const gate = new Promise((resolve) => {
      release = resolve;
    });
    const opened = review([item(1)]);
    const host = await renderGrade(async (url, options) => {
      if (options && options.method === "POST") return gate;
      if (String(url).endsWith("/review")) return opened;
      return { papers: [], students: [], pages: [] };
    });
    await act(async () => {
      buttonNamed(host, "采用全部高把握本机判结果 (1 题)").click();
    });
    const confirm = buttonNamed(host, "确认采用");
    await act(async () => {
      confirm.click();
      await Promise.resolve();
    });
    const pending = buttonNamed(host, "提交中");
    expect(pending).toBeTruthy();
    expect(pending.disabled).toBe(true);
    await act(async () => {
      release({});
      await gate;
    });
  });

  it("closes the bulk dialog, shows the Chinese differences, and reloads review", async () => {
    const calls = [];
    let reads = 0;
    const opened = review([item(1), item(2, { suggestion: suggestion({ verdict: "incorrect" }) })]);
    const refreshed = review([item(1, { stem: "刷新后的题干" })]);
    const host = await renderGrade(async (url, options) => {
      calls.push(String(url));
      if (options && options.method === "POST") {
        throw refused("batch_preview_changed", "预览之后卷面有变化，这一组没有写入", {
          differences: [
            { order_no: 2, reason: "photo_changed" },
            { order_no: 4, reason: "suggestion_changed" },
            { order_no: 5, reason: "decision_changed" },
            { order_no: 6, reason: "photo_missing" },
            { order_no: 7, reason: "set_changed" },
          ],
        });
      }
      if (String(url).endsWith("/review")) {
        reads += 1;
        return reads > 1 ? refreshed : opened;
      }
      return { papers: [], students: [], pages: [] };
    });
    await act(async () => {
      buttonNamed(host, "采用全部高把握本机判结果 (2 题)").click();
    });
    expect(host.querySelector('[role="dialog"]')).toBeTruthy();
    await act(async () => {
      buttonNamed(host, "确认采用").click();
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(host.querySelector('[role="dialog"]')).toBeNull();
    expect(host.textContent).toContain("预览之后卷面有变化，这一组没有写入");
    expect(host.textContent).toContain("第 2 题：原图已更换");
    expect(host.textContent).toContain("第 4 题：AI 建议已更新");
    expect(host.textContent).toContain("第 5 题：教师结论已更新");
    expect(host.textContent).toContain("第 6 题：缺作答照片");
    expect(host.textContent).toContain("第 7 题：可批采题目集合已变化");
    expect(host.textContent).toContain("刷新后的题干");
    expect(reads).toBeGreaterThanOrEqual(2);
    expect(calls.some((url) => url.endsWith("/decisions/adopt-confident"))).toBe(true);
  });

  it("keeps a decision conflict note, reloads review, and sends the expected ids", async () => {
    const posts = [];
    let reads = 0;
    const opened = review([
      item(1, { stem: "冲突前题干", current_intake_id: "intake-old", suggestion: suggestion({ run_id: "run-old" }) }),
    ]);
    const refreshed = review([
      item(1, {
        stem: "冲突后题干",
        current_intake_id: "intake-new",
        decision: decision({ decision_id: "decision-new", verdict: "incorrect" }),
      }),
    ]);
    const host = await renderGrade(async (url, options) => {
      if (options && options.method === "PUT") {
        posts.push(JSON.parse(options.body));
        throw refused("decision_conflict", "这份结论已经更新，请刷新后再改");
      }
      if (String(url).endsWith("/review")) {
        reads += 1;
        return reads > 1 ? refreshed : opened;
      }
      return { papers: [], students: [], pages: [] };
    });
    await act(async () => {
      buttonNamed(host, "确认采纳").click();
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(posts[0].action).toBe("adopt");
    expect(posts[0].expected_decision_id).toBe("");
    expect(posts[0].expected_intake_id).toBe("intake-old");
    expect(posts[0].operation_key).toMatch(/^op-/);
    expect(host.textContent).toContain("这份结论已经更新，请刷新后再改");
    expect(host.textContent).toContain("冲突后题干");
    expect(host.textContent).toContain("老师已确认 · 错");
    expect(reads).toBeGreaterThanOrEqual(2);
  });

  it("keeps an evidence-changed note and closes the stale editor", async () => {
    let reads = 0;
    const opened = review([item(1, { stem: "改判前题干", current_intake_id: "intake-1" })]);
    const refreshed = review([item(1, { stem: "改判后题干", suggestion: null, decision: decision({ verdict: "partial" }) })]);
    const host = await renderGrade(async (url, options) => {
      if (options && options.method === "PUT") {
        const body = JSON.parse(options.body);
        expect(body.expected_decision_id).toBe("");
        expect(body.expected_intake_id).toBe("intake-1");
        expect(body.operation_key).toMatch(/^op-/);
        throw refused("evidence_changed", "原图已更换，请刷新后再复核");
      }
      if (String(url).endsWith("/review")) {
        reads += 1;
        return reads > 1 ? refreshed : opened;
      }
      return { papers: [], students: [], pages: [] };
    });
    await act(async () => {
      buttonNamed(host, "改判").click();
    });
    expect(host.querySelector('[aria-label="结论"]')).toBeTruthy();
    await act(async () => {
      const select = host.querySelector('[aria-label="结论"]');
      select.value = "incorrect";
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await act(async () => {
      buttonNamed(host, "保存改判").click();
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(host.querySelector('[aria-label="结论"]')).toBeNull();
    expect(host.textContent).toContain("原图已更换，请刷新后再复核");
    expect(host.textContent).toContain("改判后题干");
    expect(reads).toBeGreaterThanOrEqual(2);
  });

  it("shows a recheck warning, prefills the old verdict, and omits that item from retry", async () => {
    const recheck = item(2, {
      stem: "待复核题干",
      needs_recheck: true,
      decision: decision({ verdict: "incorrect", comment: "看错符号", corrected_transcription: "5" }),
      suggestion: suggestion({ verdict: "incorrect", confidence: 0.93 }),
    });
    const plain = item(3, {
      needs_recheck: true,
      suggestion: null,
      decision: decision({ verdict: "correct", comment: "维持", corrected_transcription: "2" }),
    });
    const settled = item(1, {
      decision: decision({ verdict: "incorrect", comment: "", corrected_transcription: "" }),
    });
    const host = await renderGrade(async () => review([settled, recheck, plain], { done: false, confirmed: 1, total: 3 }));
    const warned = host.querySelector("#grade-card-2");
    const manual = host.querySelector("#grade-card-3");
    expect(warned.textContent).toContain("依据已换 · 待复核（原判：错）");
    expect(warned.textContent).not.toContain("老师已确认");
    expect(host.textContent).not.toContain("已批完");
    expect(buttonNamed(warned, "重新采纳")).toBeTruthy();
    expect(buttonNamed(warned, "复核/改判")).toBeTruthy();
    expect(buttonNamed(manual, "复核确认/修改")).toBeTruthy();
    expect(host.querySelector('[aria-label="再练题 2"]')).toBeNull();
    expect(host.querySelector('[aria-label="再练题 3"]')).toBeNull();
    expect(host.querySelector('[aria-label="再练题 1"]')).toBeTruthy();
    expect(host.textContent).toContain("待复核题目暂不计入再练");
    await act(async () => {
      buttonNamed(warned, "复核/改判").click();
    });
    expect(host.querySelector('[aria-label="结论"]').value).toBe("incorrect");
    expect(host.querySelector('[aria-label="修正转写"]').value).toBe("5");
    expect(host.querySelector('[aria-label="评语"]').value).toBe("看错符号");
    await act(async () => {
      buttonNamed(host, "取消").click();
    });
    await act(async () => {
      buttonNamed(manual, "复核确认/修改").click();
    });
    expect(host.querySelector('[aria-label="结论"]').value).toBe("correct");
    expect(host.querySelector('[aria-label="修正转写"]').value).toBe("2");
    expect(host.querySelector('[aria-label="评语"]').value).toBe("维持");
  });
});
