/** Plain calculations behind the classroom tools. No React, no DOM, so each rule can be tested alone. */

export function snap(value, min, max, step = 1) {
  const number = Number(value);
  if (!Number.isFinite(number)) return min;
  const near = Math.round(number / step) * step;
  return clean(Math.min(max, Math.max(min, near)));
}

/** Drops float dust such as 0.30000000000000004 and -0. */
export function clean(value, digits = 6) {
  const fixed = Number(Number(value).toFixed(digits));
  return fixed === 0 ? 0 : fixed;
}

export function num(value, digits = 2) {
  return String(clean(value, digits));
}

/** "=" when the shown digits are the whole value, "\approx" when they are rounded. */
export function equals(value, digits = 2) {
  const exact = Math.abs(clean(value, 9) - clean(value, digits)) < 1e-9;
  return (exact ? "=" : "\\approx ") + num(value, digits);
}

/** A negative number after an operator needs brackets. */
export function wrap(value) {
  return value < 0 ? "(" + num(value) + ")" : num(value);
}

/** Terms are [coefficient, letters]. Zero terms vanish and a coefficient of 1 is not written. */
export function polynomial(terms) {
  const shown = terms.filter(([factor]) => clean(factor) !== 0);
  if (!shown.length) return "0";
  return shown
    .map(([factor, letters], index) => {
      const size = Math.abs(clean(factor));
      const body = letters && size === 1 ? letters : num(size) + letters;
      if (index === 0) return (factor < 0 ? "-" : "") + body;
      return (factor < 0 ? "-" : "+") + body;
    })
    .join("");
}

export function quadrantOf(x, y) {
  if (x === 0 && y === 0) return "原点";
  if (y === 0) return "x 轴上";
  if (x === 0) return "y 轴上";
  if (y > 0) return x > 0 ? "第一象限" : "第二象限";
  return x < 0 ? "第三象限" : "第四象限";
}

export function signRule(a, b) {
  if (a === 0 || b === 0) return "一个数同 0 相加，仍得这个数";
  if (a > 0 === b > 0) return "同号：取相同的符号，绝对值相加";
  if (a + b === 0) return "互为相反数的两个数相加得 0";
  return "异号：取绝对值较大的数的符号，用较大的绝对值减去较小的";
}

export function lineQuadrants(k, b) {
  if (k === 0) return b === 0 ? "与 x 轴重合" : "平行于 x 轴";
  if (b === 0) return k > 0 ? "过第一、三象限" : "过第二、四象限";
  if (k > 0) return b > 0 ? "过第一、二、三象限" : "过第一、三、四象限";
  return b > 0 ? "过第一、二、四象限" : "过第二、三、四象限";
}

/** y = a(x-h)^2 + k */
export function parabola(a, h, k) {
  const b = clean(-2 * a * h);
  const c = clean(a * h * h + k);
  const gap = clean(-k / a);
  const roots = gap < 0 ? [] : gap === 0 ? [h] : [clean(h - Math.sqrt(gap), 9), clean(h + Math.sqrt(gap), 9)];
  return { a, b, c, delta: clean(b * b - 4 * a * c), roots };
}

/** Whole lattice coordinates in. Side squares stay whole, so "right" and "isosceles" are exact. */
export function triangle(A, B, C) {
  const square = (p, q) => (p.x - q.x) ** 2 + (p.y - q.y) ** 2;
  const sides = [square(B, C), square(C, A), square(A, B)];
  const area = Math.abs((B.x - A.x) * (C.y - A.y) - (C.x - A.x) * (B.y - A.y)) / 2;
  const angle = (own, one, two) => (Math.acos((one + two - own) / (2 * Math.sqrt(one * two))) * 180) / Math.PI;
  const raw = [
    angle(sides[0], sides[1], sides[2]),
    angle(sides[1], sides[2], sides[0]),
    angle(sides[2], sides[0], sides[1]),
  ];
  const angles = raw.map((value) => clean(value, 1));
  // Rounding may leave the sum at 179.9. The middle angle takes the difference, so a right angle stays 90.
  const middle = raw.map((value, index) => [value, index]).sort((one, two) => one[0] - two[0])[1][1];
  angles[middle] = clean(180 - angles.reduce((sum, value, index) => (index === middle ? sum : sum + value), 0), 1);
  const [small, mid, large] = [...sides].sort((one, two) => one - two);
  const byAngle = small + mid === large ? "直角三角形" : small + mid < large ? "钝角三角形" : "锐角三角形";
  return { area, angles, lengths: sides.map(Math.sqrt), byAngle, isosceles: small === mid || mid === large };
}

/** The point where the line drawn from A meets BC. */
export function cevian(kind, A, B, C) {
  const along = { x: C.x - B.x, y: C.y - B.y };
  let part = 0.5;
  if (kind === "height") part = ((A.x - B.x) * along.x + (A.y - B.y) * along.y) / (along.x ** 2 + along.y ** 2);
  if (kind === "bisector") {
    const toB = Math.hypot(A.x - B.x, A.y - B.y);
    const toC = Math.hypot(A.x - C.x, A.y - C.y);
    part = toB / (toB + toC);
  }
  return { x: B.x + part * along.x, y: B.y + part * along.y, part };
}

/** Degrees counter-clockwise. The arc is the one P is not on. */
export function circleAngles(a, b, p) {
  const turn = (value) => ((value % 360) + 360) % 360;
  const sweep = turn(b - a);
  const inside = turn(p - a) < sweep;
  return inside ? { from: b, sweep: 360 - sweep, inscribed: (360 - sweep) / 2 } : { from: a, sweep, inscribed: sweep / 2 };
}

export function apart(one, two) {
  const gap = Math.abs((((one - two) % 360) + 360) % 360);
  return Math.min(gap, 360 - gap);
}

export function summary(values) {
  const sorted = [...values].sort((one, two) => one - two);
  const half = Math.floor(sorted.length / 2);
  const median = sorted.length % 2 ? sorted[half] : (sorted[half - 1] + sorted[half]) / 2;
  const counts = new Map();
  sorted.forEach((value) => counts.set(value, (counts.get(value) || 0) + 1));
  const most = Math.max(...counts.values());
  const modes = most === 1 ? [] : [...counts].filter(([, count]) => count === most).map(([value]) => value);
  return { sorted, mean: sorted.reduce((sum, value) => sum + value, 0) / sorted.length, median, modes };
}

/** Splits a curve where it leaves the window, so a hyperbola is not joined across its gap. */
export function curve(fn, from, to, low, high, step = 0.05) {
  const runs = [];
  let run = [];
  const close = () => {
    if (run.length > 1) runs.push(run);
    run = [];
  };
  for (let index = 0; index <= Math.round((to - from) / step); index += 1) {
    const x = from + index * step;
    const y = fn(x);
    if (!Number.isFinite(y) || y < low || y > high) close();
    else run.push({ x, y });
  }
  close();
  return runs;
}

const EXACT = {
  30: ["\\dfrac{1}{2}", "\\dfrac{\\sqrt{3}}{2}", "\\dfrac{\\sqrt{3}}{3}"],
  45: ["\\dfrac{\\sqrt{2}}{2}", "\\dfrac{\\sqrt{2}}{2}", "1"],
  60: ["\\dfrac{\\sqrt{3}}{2}", "\\dfrac{1}{2}", "\\sqrt{3}"],
};

export function ratios(degrees) {
  const angle = (degrees * Math.PI) / 180;
  const special = EXACT[degrees];
  return [Math.sin(angle), Math.cos(angle), Math.tan(angle)].map((value, index) => (special ? "=" + special[index] : equals(value, 3)));
}
