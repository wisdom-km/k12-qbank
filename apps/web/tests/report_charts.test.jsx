import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { AbilityRadar, ScoreTrend } from "../src/report_charts.jsx";

const dimensions = ["概念基础", "运算准确", "逻辑思维", "解答规范", "读题审题", "综合应用"].map((label, index) => ({
  key: "dim-" + index,
  label,
  score: index === 2 ? 40 : 80,
}));

describe("report chart labels", () => {
  let host;
  let root;

  afterEach(async () => {
    if (root) {
      await act(async () => {
        root.unmount();
      });
    }
    if (host) host.remove();
    root = undefined;
    host = undefined;
  });

  it("draws empty and filled labels at 12px or larger", async () => {
    host = document.createElement("div");
    document.body.appendChild(host);
    root = createRoot(host);
    await act(async () => {
      root.render(
        <>
          <AbilityRadar dimensions={[]} />
          <AbilityRadar dimensions={dimensions} />
          <ScoreTrend points={[{ title: "期中", pct_score: 80, source: "paper" }]} />
        </>,
      );
    });
    const texts = [...host.querySelectorAll("text")];
    expect(texts.map((node) => node.textContent).join(" ")).toContain("暂无完整能力分");
    expect(texts.map((node) => node.textContent).join(" ")).toContain("逻辑思维 40");
    expect(texts.length).toBeGreaterThan(1);
    for (const node of texts) {
      expect(Number(node.getAttribute("font-size"))).toBeGreaterThanOrEqual(12);
    }
  });
});
