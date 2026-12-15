import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { MasteryPanel } from "../src/mastery_panel.jsx";
import { ReportEditionsPanel } from "../src/report_editions_panel.jsx";

const point = {
  target_kind: "point",
  target_id: "kp-1",
  target_name: "有理数",
  suggested_level: "L2",
  confirmed_level: "",
  evidence_count: 1,
  verified_count: 0,
  evidence_changed: false,
  regression_flagged: false,
  teacher_note: "",
  confirmed_by: "",
  confirmed_at: null,
};

function masteryBody(confirmed) {
  const row = confirmed
    ? { ...point, confirmed_level: "L2", suggested_level: "L1", evidence_changed: true, regression_flagged: true, evidence_count: 3 }
    : point;
  return {
    subject_id: "math",
    points: [row],
    methods: [],
    conflicts_or_regressions: confirmed ? [row] : [],
  };
}

function edition(no, status, changed, advice) {
  return {
    publication_id: "rpub-" + no,
    edition_no: no,
    status,
    published_at: "2026-12-16T00:00:0" + no + "+00:00",
    evidence_changed: changed,
    has_pending_recheck: false,
    supersedes_publication_id: no === 2 ? "rpub-1" : "",
  };
}

function snapshot(no, advice) {
  return {
    edition_no: no,
    published_at: "2026-12-16T00:00:0" + no + "+00:00",
    metrics_version: "2026.12.13",
    family_advice: advice,
    next_plan: "next-" + no,
    ability_v2: [
      { key: "math_computation", label: "数学运算", score: null, evidence_count: 0, note: "" },
      { key: "conceptual_understanding", label: "概念理解", score: null, evidence_count: 0, note: "" },
    ],
  };
}

async function settle(ready) {
  for (let i = 0; i < 20; i += 1) {
    if (ready()) return;
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  throw new Error(document.body.textContent);
}

function clickText(text) {
  const node = [...document.querySelectorAll("button")].find((item) => item.textContent.trim() === text);
  if (!node) throw new Error("missing " + text);
  return node;
}

describe("m05c mastery and editions", () => {
  let cleanup = () => {};

  afterEach(() => {
    cleanup();
    cleanup = () => {};
    document.body.innerHTML = "";
  });

  it("confirms an L2 suggestion without filling it in advance", async () => {
    let confirmed = false;
    const calls = [];
    const call = async (path, options) => {
      calls.push({ path, options });
      if (String(path).includes("/mastery") && options && options.method === "PUT") {
        confirmed = true;
        return masteryBody(true);
      }
      return masteryBody(confirmed);
    };
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    cleanup = () => {
      act(() => root.unmount());
      host.remove();
    };
    await act(async () => {
      root.render(<MasteryPanel studentId="stu-1" subjectId="math" call={call} />);
    });
    await settle(() => host.textContent.includes("L2 初步理解"));
    expect(host.textContent).toContain("尚未确认");
    expect(host.textContent).not.toContain("已确认 L2");
    await act(async () => {
      clickText("确认掌握度").click();
    });
    await settle(() => host.textContent.includes("出现退步"));
    const sent = calls.find((item) => item.options && item.options.method === "PUT");
    const body = JSON.parse(sent.options.body);
    expect(body.items[0].confirmed_level).toBe("L2");
    expect(body.items[0].target_id).toBe("kp-1");
    expect(host.textContent).toContain("证据已变化，原确认仍保留");
    expect(host.textContent).toContain("出现退步");
    const box = host.querySelector('input[type="checkbox"]');
    await act(async () => {
      box.click();
    });
    expect(box.checked).toBe(true);
  });

  it("keeps a null new ability empty and walks v1 pause then v2", async () => {
    const state = { phase: "empty", publications: [] };
    const downloads = [];
    const call = async (path, options) => {
      const method = options && options.method ? options.method : "GET";
      if (String(path).includes("/report/publish") && method === "POST") {
        const body = JSON.parse(options.body);
        if (state.phase === "empty") {
          state.phase = "v1";
          state.publications = [edition(1, "published", false, body.family_advice)];
          return { publication_id: "rpub-1", edition_no: 1, status: "published" };
        }
        state.publications = [
          edition(2, "published", false, body.family_advice),
          { ...edition(1, "superseded", true, "family-note-1"), supersedes_publication_id: "" },
        ];
        state.phase = "v2";
        return { publication_id: "rpub-2", edition_no: 2, status: "published", supersedes_publication_id: "rpub-1" };
      }
      if (String(path).includes("/pause")) {
        state.publications = [edition(1, "paused", true, "family-note-1")];
        state.phase = "paused";
        return { publication_id: "rpub-1", status: "paused" };
      }
      if (String(path).includes("/report/publications")) {
        if (state.phase === "v1") state.publications = [edition(1, "published", true, "family-note-1")];
        return { publications: state.publications };
      }
      if (String(path).startsWith("/api/practice/report-publications/")) {
        const id = String(path).split("/").pop();
        const no = id === "rpub-2" ? 2 : 1;
        return { status: no === 2 ? "published" : state.phase, snapshot: snapshot(no, no === 2 ? "family-note-2" : "family-note-1"), edition_no: no };
      }
      return {};
    };
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    cleanup = () => {
      act(() => root.unmount());
      host.remove();
    };
    await act(async () => {
      root.render(
        <ReportEditionsPanel
          studentId="stu-1"
          subjectId="math"
          call={call}
          downloadPdf={async (id) => downloads.push(id)}
        />,
      );
    });
    await settle(() => host.textContent.includes("证据不足"));
    expect(host.textContent).toContain("数学运算");
    expect(host.textContent).toContain("证据不足");
    expect(host.querySelector("polygon")).toBeNull();
    const advice = host.querySelector('textarea[name="family-advice"]');
    const proto = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set;
    await act(async () => {
      proto.call(advice, "family-note-1");
      advice.dispatchEvent(new Event("input", { bubbles: true }));
      advice.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await act(async () => {
      clickText("确认并发布正式版").click();
    });
    await settle(() => host.textContent.includes("第 v1 版"));
    expect(host.textContent).toContain("已发布");
    await act(async () => {
      root.render(
        <ReportEditionsPanel
          studentId="stu-1"
          subjectId="math"
          call={call}
          downloadPdf={async (id) => downloads.push(id)}
        />,
      );
    });
    await settle(() => host.textContent.includes("证据已更新，请核对后发布更正版"));
    await act(async () => {
      clickText("暂停外发").click();
    });
    await settle(() => host.textContent.includes("已暂停"));
    const adviceAgain = host.querySelector('textarea[name="family-advice"]');
    await act(async () => {
      proto.call(adviceAgain, "family-note-2");
      adviceAgain.dispatchEvent(new Event("input", { bubbles: true }));
      adviceAgain.dispatchEvent(new Event("change", { bubbles: true }));
      clickText("确认并发布正式版").click();
    });
    await settle(() => host.textContent.includes("第 v2 版"));
    expect(host.textContent).toContain("已有更新更正版");
    await act(async () => {
      const buttons = [...host.querySelectorAll("button")].filter((item) => item.textContent.trim() === "查看此版本");
      buttons[0].click();
    });
    await settle(() => host.textContent.includes("指标版本 2026.12.13"));
    expect(host.textContent).toContain("family-note-2");
    expect(host.textContent).toContain("证据不足");
    await act(async () => {
      clickText("下载此版本 PDF").click();
    });
    expect(downloads[downloads.length - 1]).toBe("rpub-2");
  });
});
