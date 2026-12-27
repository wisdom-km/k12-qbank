import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { ClassroomTool, TOOL_LABELS } from "../src/widgets/index.jsx";
import * as geometry from "../src/widgets/geometry.jsx";
import * as lines from "../src/widgets/lines.jsx";
import * as functions from "../src/widgets/functions.jsx";
import { cevian, circleAngles, curve, equals, lineQuadrants, parabola, polynomial, quadrantOf, ratios, signRule, snap, summary, triangle } from "../src/widgets/maths.js";

let root = null;

async function show(element) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  await act(async () => root.render(element));
  return host;
}

afterEach(async () => {
  if (root) await act(async () => root.unmount());
  root = null;
  document.body.innerHTML = "";
});

const handle = (host, name) => host.querySelector('[role="slider"][aria-label="' + name + '"]');
const button = (host, text) => Array.from(host.querySelectorAll("button")).find((item) => item.textContent === text);
const data = (host, key) => host.querySelector("[data-tool]").getAttribute("data-" + key);

async function drag(host, name, x, y) {
  const svg = host.querySelector("svg[viewBox]");
  const [, , width, height] = svg.getAttribute("viewBox").split(" ").map(Number);
  // Twice as wide as the drawing needs, so there is an empty margin on both sides.
  svg.getBoundingClientRect = () => ({ left: 100, top: 50, width: width * 4, height: height * 2 });
  const at = { bubbles: true, pointerId: 1, clientX: 100 + width + x * 2, clientY: 50 + y * 2 };
  await act(async () => {
    handle(host, name).dispatchEvent(new PointerEvent("pointerdown", at));
    handle(host, name).dispatchEvent(new PointerEvent("pointermove", at));
    handle(host, name).dispatchEvent(new PointerEvent("pointerup", at));
  });
}

async function key(host, name, code) {
  await act(async () => handle(host, name).dispatchEvent(new KeyboardEvent("keydown", { key: code, bubbles: true })));
}

describe("the mathematics behind the tools", () => {
  it("keeps numbers clean", () => {
    expect(snap(12, -10, 10)).toBe(10);
    expect(snap(0.3, -10, 10, 0.5)).toBe(0.5);
    expect(Object.is(snap(-0.1, -10, 10), 0)).toBe(true);
    expect(snap("abc", 1, 5)).toBe(1);
    expect([equals(0.5), equals(1 / 3)]).toEqual(["=0.5", "\\approx 0.33"]);
    expect(polynomial([[1, "x^2"], [-1, "x"], [0, ""]])).toBe("x^2-x");
    expect(polynomial([[-0.5, "x"], [2, ""]])).toBe("-0.5x+2");
    expect(polynomial([[0, "x"]])).toBe("0");
  });

  it("states the rules for signs, quadrants, and lines", () => {
    expect(signRule(-3, -5)).toContain("同号");
    expect(signRule(5, -8)).toContain("异号");
    expect(signRule(5, -5)).toContain("互为相反数");
    expect(signRule(0, -5)).toContain("同 0 相加");
    expect([quadrantOf(-1, 2), quadrantOf(-1, -2), quadrantOf(1, -2), quadrantOf(0, 3), quadrantOf(0, 0)]).toEqual(["第二象限", "第三象限", "第四象限", "y 轴上", "原点"]);
    expect([lineQuadrants(1, 2), lineQuadrants(1, -2), lineQuadrants(-1, 2), lineQuadrants(-1, -2), lineQuadrants(-1, 0)]).toEqual(["过第一、二、三象限", "过第一、三、四象限", "过第一、二、四象限", "过第二、三、四象限", "过第二、四象限"]);
  });

  it("works out a parabola", () => {
    expect(parabola(1, 1, -4)).toEqual({ a: 1, b: -2, c: -3, delta: 16, roots: [-1, 3] });
    expect(parabola(-2, 0, 0).roots).toEqual([0]);
    expect(parabola(1, 0, 1)).toMatchObject({ delta: -4, roots: [] });
  });

  it("never lets a triangle add up to anything but 180", () => {
    for (let x = 2; x <= 30; x += 1) {
      for (let y = 2; y <= 16; y += 1) {
        const { angles } = triangle({ x, y }, { x: 6, y: 18 }, { x: 25, y: 19 });
        expect(Math.round((angles[0] + angles[1] + angles[2]) * 10)).toBe(1800);
      }
    }
    const right = triangle({ x: 0, y: 0 }, { x: 3, y: 0 }, { x: 0, y: 4 });
    expect([right.angles[0], right.byAngle, right.lengths[0], right.isosceles]).toEqual([90, "直角三角形", 5, false]);
    expect(triangle({ x: 0, y: 0 }, { x: 5, y: 0 }, { x: 0, y: 5 }).isosceles).toBe(true);
    expect(triangle({ x: 0, y: 0 }, { x: 10, y: 1 }, { x: -10, y: 1 }).byAngle).toBe("钝角三角形");
  });

  it("finds the height, median, and bisector", () => {
    const [A, B, C] = [{ x: 0, y: 4 }, { x: -3, y: 0 }, { x: 6, y: 0 }];
    expect(cevian("height", A, B, C).x).toBeCloseTo(0);
    expect(cevian("median", A, B, C).x).toBe(1.5);
    expect(cevian("bisector", A, B, C).part).toBeCloseTo(5 / (5 + Math.hypot(6, 4)));
    expect(cevian("height", { x: 8, y: 4 }, B, C).part).toBeGreaterThan(1);
  });

  it("takes the arc that P is not on", () => {
    expect(circleAngles(210, 330, 80)).toMatchObject({ sweep: 120, inscribed: 60 });
    expect(circleAngles(210, 330, 270)).toMatchObject({ sweep: 240, inscribed: 120 });
    expect(circleAngles(180, 0, 80)).toMatchObject({ sweep: 180, inscribed: 90 });
  });

  it("summarises data and cuts a curve at its gap", () => {
    expect(summary([10, 4, 6, 9, 6])).toEqual({ sorted: [4, 6, 6, 9, 10], mean: 7, median: 6, modes: [6] });
    expect(summary([1, 2, 3, 4])).toMatchObject({ median: 2.5, modes: [] });
    expect(curve((x) => 6 / x, -10, 10, -7, 7).length).toBe(2);
    expect(ratios(30)[0]).toBe("=\\dfrac{1}{2}");
    expect(ratios(20)[0]).toBe("\\approx 0.342");
  });
});

describe("classroom tools", () => {
  it("opens every tool with a way back to the start", async () => {
    const all = [...Object.values(lines), ...Object.values(functions), ...Object.values(geometry)];
    expect(all.length).toBe(TOOL_LABELS.length);
    const names = [];
    for (const View of all) {
      const host = await show(<View />);
      names.push(host.querySelector("[data-tool]").getAttribute("data-tool"));
      expect(button(host, "复位")).toBeTruthy();
      expect(host.textContent).toContain("拖动");
      expect(host.querySelector(".katex-error")).toBeNull();
      const plain = () => host.innerHTML.replaceAll(/_r_\w+_|«\w+»|:r\w+:/g, "");
      const first = plain();
      for (const item of host.querySelectorAll('g[role="slider"]')) {
        const seen = [plain()];
        for (const code of ["ArrowUp", "ArrowRight"]) {
          await act(async () => item.dispatchEvent(new KeyboardEvent("keydown", { key: code, bubbles: true })));
          seen.push(plain());
        }
        expect(new Set(seen).size, item.getAttribute("aria-label")).toBeGreaterThan(1);
      }
      expect(host.innerHTML).not.toContain("NaN");
      await act(async () => button(host, "复位").click());
      expect(plain()).toBe(first);
      await act(async () => root.unmount());
      host.remove();
    }
    root = null;
    expect(names.sort()).toEqual(TOOL_LABELS.map((row) => row.label).sort());
  }, 20000);

  it("puts the point under the finger even when the drawing has empty margins", async () => {
    const host = await show(<functions.CoordinatePlane />);
    await drag(host, "点 P", 320 - 5 * 29, 210 + 2 * 29);
    expect(data(host, "point")).toBe("-5,-2");
    expect(host.textContent).toContain("第三象限");
    await drag(host, "点 P", 5000, 210);
    expect(data(host, "point")).toBe("10,0");
  });

  it("moves a point with the arrow keys without turning the slide", async () => {
    let turned = 0;
    const listen = () => { turned += 1; };
    window.addEventListener("keydown", listen);
    const host = await show(<lines.NumberLine />);
    await key(host, "点 a", "ArrowRight");
    window.removeEventListener("keydown", listen);
    expect([data(host, "a"), turned]).toEqual(["-2.5", 0]);
    await act(async () => button(host, "两点距离").click());
    expect(host.querySelector("ul").textContent).toContain("4.5");
  });

  it("never lets k or a become zero", async () => {
    const host = await show(<functions.InverseFunction />);
    const minus = host.querySelector('[aria-label="k 减 1"]');
    for (let turn = 0; turn < 6; turn += 1) await act(async () => minus.click());
    expect(data(host, "k")).toBe("-1");
    expect(host.textContent).toContain("第二、四象限");
  });

  it("shows subtraction as adding the opposite", async () => {
    const host = await show(<lines.NumberAdd />);
    expect(data(host, "total")).toBe("-3");
    await act(async () => button(host, "减法").click());
    expect(data(host, "total")).toBe("13");
    expect(host.textContent).toContain("加上它的相反数");
  });

  it("says so when a saved lesson names a tool this page does not have", async () => {
    const host = await show(<ClassroomTool name="unknown" />);
    expect(host.textContent).toContain("请刷新页面");
  });
});
