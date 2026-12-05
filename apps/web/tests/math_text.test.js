import { describe, expect, it } from "vitest";
import { formatMathText, mathSnippet } from "../src/math_text.js";

describe("formatMathText", () => {
  it("keeps plain stems and answers", () => {
    expect(formatMathText("(-3)+5")).toBe("(-3)+5");
    expect(formatMathText("2")).toBe("2");
  });

  it("drops dollar fences and writes common fractions", () => {
    expect(formatMathText("$\\frac{1}{2}$")).toBe("1/2");
    expect(formatMathText("\\dfrac{a}{b}")).toBe("a/b");
    expect(formatMathText("\\frac{\\frac{1}{2}}{3}")).toBe("1/2/3");
  });

  it("turns circled indexes 1 through 20 into glyphs", () => {
    expect(formatMathText("\\textcircled{1}")).toBe("①");
    expect(formatMathText("\\textcircled{20}")).toBe("⑳");
    expect(formatMathText("\\textcircled{21}")).toBe("\\textcircled{21}");
  });

  it("unwraps text, mathrm, and operatorname", () => {
    expect(formatMathText("245 \\text{g}")).toBe("245 g");
    expect(formatMathText("\\mathrm{cm}")).toBe("cm");
    expect(formatMathText("\\operatorname{sin}")).toBe("sin");
    expect(formatMathText("\\text{\\mathrm{kg}}")).toBe("kg");
  });

  it("replaces relation and operator commands", () => {
    expect(formatMathText("\\pm \\times \\div \\le \\leq \\ge \\geq \\neq \\pi \\cdot \\approx")).toBe(
      "± × ÷ ≤ ≤ ≥ ≥ ≠ π · ≈",
    );
  });
});

describe("mathSnippet", () => {
  it("formats before it truncates", () => {
    expect(mathSnippet("$\\frac{1}{2}$ 后面还有字", 3)).toBe("1/2");
  });

  it("does not cut through a backslash command", () => {
    const cut = mathSnippet("\\textcircled{21} ready", 8);
    expect(cut.includes("\\")).toBe(false);
    expect(cut.endsWith("textcircl")).toBe(false);
    expect(mathSnippet("ab \\unknowncommand tail", 8)).toBe("ab ");
  });
});
