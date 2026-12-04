import { describe, expect, it } from "vitest";
import {
  LAYOUT_PRESETS,
  clampDragPatch,
  computePageGeometry,
  detectLayoutIssues,
  formatPtCm,
  pdfToScreenRect,
  ptToCm,
  roundLayoutNumber,
  screenDeltaToPdfDelta,
} from "../src/layout_canvas_math.js";

const standard = LAYOUT_PRESETS[0].params;

describe("layout canvas math", () => {
  it("converts points and screen rectangles", () => {
    expect(ptToCm(48)).toBe(1.7);
    expect(formatPtCm(48)).toBe("1.7 cm (48 pt)");
    expect(roundLayoutNumber(48.000000001)).toBe(48);
    expect(pdfToScreenRect({ x: 10, y: 20, w: 30, h: 40 }, 100, 2)).toEqual({ x: 20, y: 80, w: 60, h: 80 });
    expect(screenDeltaToPdfDelta(10, 4, 2)).toEqual({ dx: 5, dy: -2 });
  });

  it("places the default qr at the top right and a custom qr at its origin", () => {
    const geometry = computePageGeometry(standard);
    expect(geometry.qrAuto).toBe(true);
    expect(geometry.qrInner.x).toBeCloseTo(487.6, 1);
    expect(geometry.qrInner.y).toBeCloseTo(746.6, 1);
    expect(geometry.content.w).toBeCloseTo(499, 1);
    const custom = computePageGeometry({ ...standard, qr_x: 200, qr_y: 700 });
    expect(custom.qrAuto).toBe(false);
    expect(custom.qrInner).toMatchObject({ x: 200, y: 700 });
    expect(custom.content.h).toBeLessThan(geometry.content.h);
  });

  it("accepts the three presets and names each collision", () => {
    for (const preset of LAYOUT_PRESETS) {
      const found = detectLayoutIssues(preset.params);
      expect(found.valid, preset.id + " " + found.issues.join(" | ")).toBe(true);
    }
    expect(detectLayoutIssues({ ...standard, qr_x: 200, qr_y: 120 }).issues).toContain("二维码与正文区重叠");
    expect(detectLayoutIssues({ ...standard, header_x: 400 }).issues).toContain("页眉与二维码重叠");
    expect(detectLayoutIssues({ ...standard, qr_x: 0, qr_y: 400 }).issues).toContain("二维码超出页面安全区");
    expect(detectLayoutIssues({ ...standard, qr_module: 1.6 }).issues).toContain("qr_module 小于下限 1.7");
    expect(detectLayoutIssues({ ...standard, large_height: 700 }).issues).toContain("content_height 放不下一道大解答题");
    expect(clampDragPatch(standard, { margin_left: 10 }).margin_left).toBe(24);
    expect(clampDragPatch(standard, { qr_quiet_modules: 4.8 }).qr_quiet_modules).toBe(4);
  });
});
