/** Pure paper geometry. PDF origin is the bottom-left. No DOM. */

export const PT_PER_CM = 72 / 2.54;
export const QR_MODULES = 29;
export const SAFE_INSET = 16;

const PARSE_FLOOR = {
  qr_module: 1.7,
  qr_quiet_modules: 4,
  mark_size: 12,
  header_font_size: 9,
  letter_width: 28,
  letter_height: 20,
};

const TEMPLATE_FLOOR = {
  blank_width: 36,
  blank_height: 20,
  mark_inset: 16,
  margin_left: 24,
  margin_right: 24,
  margin_top: 24,
  margin_bottom: 24,
};

const REQUIRED = [
  "page_width",
  "page_height",
  "margin_left",
  "margin_right",
  "margin_top",
  "margin_bottom",
  "font_size",
  "line_height",
  "header_x",
  "header_y",
  "header_font_size",
  "qr_module",
  "qr_quiet_modules",
  "mark_size",
  "mark_inset",
  "letter_width",
  "letter_height",
  "blank_width",
  "blank_height",
  "blank_gap",
  "small_height",
  "medium_height",
  "large_height",
  "item_gap",
  "box_top_gap",
];

const STANDARD = {
  page_width: 595,
  page_height: 842,
  margin_left: 48,
  margin_right: 48,
  margin_top: 36,
  margin_bottom: 42,
  font_size: 11,
  line_height: 16,
  header_x: 48,
  header_y: 812,
  header_font_size: 10,
  qr_module: 1.8,
  qr_quiet_modules: 4,
  mark_size: 14,
  mark_inset: 16,
  letter_width: 36,
  letter_height: 24,
  blank_width: 156,
  blank_height: 24,
  blank_gap: 10,
  small_height: 80,
  medium_height: 160,
  large_height: 240,
  item_gap: 12,
  box_top_gap: 6,
  qr_x: null,
  qr_y: null,
};

export const LAYOUT_PRESETS = [
  { id: "a4-standard", title: "A4 标准", params: { ...STANDARD } },
  {
    id: "a4-large-print",
    title: "A4 大字护眼",
    params: {
      ...STANDARD,
      font_size: 13,
      line_height: 20,
      item_gap: 14,
      box_top_gap: 8,
      blank_width: 170,
      blank_height: 28,
      small_height: 90,
      medium_height: 170,
      large_height: 240,
    },
  },
  {
    id: "b5-compact",
    title: "B5 紧凑",
    params: {
      ...STANDARD,
      page_width: 499,
      page_height: 709,
      margin_left: 36,
      margin_right: 36,
      margin_top: 32,
      margin_bottom: 36,
      header_x: 36,
      header_y: 681,
      header_font_size: 9.5,
      font_size: 10.5,
      line_height: 15,
      item_gap: 10,
      box_top_gap: 6,
      qr_module: 1.7,
      qr_quiet_modules: 4,
      mark_size: 12,
      mark_inset: 16,
      letter_width: 32,
      letter_height: 22,
      blank_width: 136,
      blank_height: 22,
      blank_gap: 8,
      small_height: 70,
      medium_height: 135,
      large_height: 195,
    },
  },
];

export function ptToCm(pt, digits = 1) {
  const cm = Number(pt) / PT_PER_CM;
  const factor = 10 ** digits;
  return Math.round(cm * factor) / factor;
}

export function formatPt(pt) {
  const rounded = roundLayoutNumber(pt, 1);
  return Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1);
}

export function formatPtCm(pt) {
  return `${ptToCm(pt, 1).toFixed(1)} cm (${formatPt(pt)} pt)`;
}

export function pdfToScreenRect(rect, pageHeight, scale) {
  return {
    x: rect.x * scale,
    y: (pageHeight - (rect.y + rect.h)) * scale,
    w: rect.w * scale,
    h: rect.h * scale,
  };
}

export function screenDeltaToPdfDelta(dxPx, dyPx, scale) {
  return { dx: dxPx / scale, dy: -dyPx / scale };
}

export function roundLayoutNumber(value, decimals = 1) {
  const number = Number(value);
  if (!Number.isFinite(number)) return 0;
  const factor = 10 ** decimals;
  const rounded = Math.round(number * factor) / factor;
  return Object.is(rounded, -0) ? 0 : rounded;
}

export function computePageGeometry(params) {
  const pageWidth = numberOf(params.page_width);
  const pageHeight = numberOf(params.page_height);
  const module = numberOf(params.qr_module);
  const quietModules = numberOf(params.qr_quiet_modules);
  const code = QR_MODULES * module;
  const quiet = quietModules * module;
  const side = (QR_MODULES + 2 * quietModules) * module;
  const qrAuto = params.qr_x == null || params.qr_y == null;
  const originX = qrAuto ? pageWidth - numberOf(params.margin_right) - quiet - code : numberOf(params.qr_x);
  const originY = qrAuto ? pageHeight - numberOf(params.margin_top) - quiet - code : numberOf(params.qr_y);
  const font = numberOf(params.header_font_size);
  const headerClear = numberOf(params.header_y) - font - 6;
  let top = headerClear;
  if (qrAuto) {
    top = Math.min(pageHeight - numberOf(params.margin_top) - quiet - code - 8, headerClear);
  } else {
    const blockBottom = numberOf(params.qr_y) - quiet;
    const blockTop = numberOf(params.qr_y) + code + quiet;
    if (blockTop > pageHeight / 2) top = Math.min(headerClear, blockBottom - 8);
  }
  const inset = numberOf(params.mark_inset);
  const mark = numberOf(params.mark_size);
  return {
    safeZone: { x: SAFE_INSET, y: SAFE_INSET, w: pageWidth - SAFE_INSET * 2, h: pageHeight - SAFE_INSET * 2 },
    marks: [
      { x: inset, y: inset, w: mark, h: mark },
      { x: pageWidth - inset - mark, y: inset, w: mark, h: mark },
      { x: inset, y: pageHeight - inset - mark, w: mark, h: mark },
      { x: pageWidth - inset - mark, y: pageHeight - inset - mark, w: mark, h: mark },
    ],
    qrInner: { x: originX, y: originY, w: code, h: code },
    qrBlock: { x: originX - quiet, y: originY - quiet, w: side, h: side },
    qrAuto,
    header: { x: numberOf(params.header_x), y: numberOf(params.header_y) - font, w: 16 * font, h: 2 * font },
    content: {
      x: numberOf(params.margin_left),
      y: numberOf(params.margin_bottom),
      w: pageWidth - numberOf(params.margin_right) - numberOf(params.margin_left),
      h: top - numberOf(params.margin_bottom),
    },
  };
}

export function detectLayoutIssues(params) {
  const issues = [];
  const badIds = new Set();
  if (!params || typeof params !== "object") {
    return { valid: false, issues: ["params 必须是对象"], badIds };
  }
  for (const key of REQUIRED) {
    const value = params[key];
    if (typeof value === "boolean" || !Number.isFinite(Number(value))) {
      issues.push(`${key} 不是数字`);
      tagFloor(badIds, key);
      continue;
    }
    if (key === "qr_quiet_modules" && !Number.isInteger(Number(value))) {
      issues.push(`${key} 不是整数`);
      continue;
    }
    const floor = PARSE_FLOOR[key] ?? TEMPLATE_FLOOR[key] ?? 0;
    if (Number(value) < floor) {
      issues.push(`${key} 小于下限 ${floorText(floor)}`);
      tagFloor(badIds, key);
    }
  }
  if (Number.isFinite(Number(params.line_height)) && Number.isFinite(Number(params.font_size)) && Number(params.line_height) < Number(params.font_size)) {
    issues.push(`line_height 小于下限 ${floorText(Number(params.font_size))}`);
  }
  const qrState = pairState(params);
  if (qrState === "half") {
    issues.push("qr_x 与 qr_y 必须同时给出");
    badIds.add("qr");
  } else if (qrState === "bad") {
    badIds.add("qr");
    for (const key of ["qr_x", "qr_y"]) {
      if (params[key] == null) continue;
      if (typeof params[key] === "boolean" || !Number.isFinite(Number(params[key]))) issues.push(`${key} 不是数字`);
      else if (Number(params[key]) < 0) issues.push(`${key} 小于下限 0`);
    }
  }
  if (issues.length) return { valid: false, issues, badIds };
  const geometry = computePageGeometry(params);
  const needed = Number(params.large_height) + Number(params.line_height) + Number(params.box_top_gap) + Number(params.item_gap);
  if (geometry.content.w < 200) {
    issues.push("content_width 小于下限 200");
    badIds.add("content");
  }
  if (geometry.content.h <= needed) {
    issues.push("content_height 放不下一道大解答题");
    badIds.add("content");
  }
  pushCollision(issues, badIds, geometry, Number(params.page_width), Number(params.page_height));
  return { valid: issues.length === 0, issues, badIds };
}

export function clampDragPatch(params, patch) {
  const next = { ...params };
  for (const [key, raw] of Object.entries(patch)) {
    if (raw === null || raw === undefined || raw === "") {
      next[key] = null;
      continue;
    }
    const rounded = key === "qr_quiet_modules" ? Math.trunc(Number(raw)) : roundLayoutNumber(raw, 1);
    next[key] = clampKey(key, rounded, next);
  }
  return next;
}

function clampKey(key, value, params) {
  const pageW = numberOf(params.page_width);
  const pageH = numberOf(params.page_height);
  if (key === "margin_left" || key === "margin_right") {
    const other = key === "margin_left" ? numberOf(params.margin_right) : numberOf(params.margin_left);
    return Math.min(Math.max(value, 24), Math.max(24, pageW - other - 24));
  }
  if (key === "margin_top" || key === "margin_bottom") {
    const other = key === "margin_top" ? numberOf(params.margin_bottom) : numberOf(params.margin_top);
    return Math.min(Math.max(value, 24), Math.max(24, pageH - other - 24));
  }
  if (key === "header_x") {
    const width = 16 * numberOf(params.header_font_size);
    return Math.min(Math.max(value, 0), Math.max(0, pageW - width));
  }
  if (key === "header_y") {
    const font = numberOf(params.header_font_size);
    return Math.min(Math.max(value, font), Math.max(font, pageH - font));
  }
  if (key === "qr_x" || key === "qr_y") {
    const module = numberOf(params.qr_module);
    const quiet = numberOf(params.qr_quiet_modules) * module;
    const code = QR_MODULES * module;
    const limit = key === "qr_x" ? pageW : pageH;
    return Math.min(Math.max(value, quiet), Math.max(quiet, limit - quiet - code));
  }
  if (key === "qr_module") {
    const quietModules = numberOf(params.qr_quiet_modules);
    const maxModule = Math.min(pageW, pageH) / (QR_MODULES + 2 * quietModules);
    return Math.min(Math.max(value, 1.7), Math.max(1.7, roundLayoutNumber(maxModule, 1)));
  }
  if (key === "font_size") return Math.min(Math.max(value, 1), Math.max(1, numberOf(params.line_height)));
  if (key === "line_height") return Math.max(value, numberOf(params.font_size));
  if (key === "header_font_size") return Math.max(value, 9);
  if (key === "letter_width") return Math.max(value, 28);
  if (key === "letter_height") return Math.max(value, 20);
  if (key === "blank_width") return Math.max(value, 36);
  if (key === "blank_height") return Math.max(value, 20);
  if (key === "large_height") return Math.min(Math.max(value, 36), pageH);
  if (value < 0) return 0;
  return value;
}

function pushCollision(issues, badIds, geometry, pageWidth, pageHeight) {
  const { qrBlock, header, content, marks } = geometry;
  if (!insidePage(qrBlock, pageWidth, pageHeight)) {
    issues.push("二维码超出页面安全区");
    badIds.add("qr");
  }
  if (!insidePage(header, pageWidth, pageHeight)) {
    issues.push("页眉超出页面安全区");
    badIds.add("header");
  }
  if (marks.some((mark) => hits(qrBlock, mark))) {
    issues.push("二维码与定位块重叠");
    badIds.add("qr");
  }
  if (marks.some((mark) => hits(header, mark))) {
    issues.push("页眉与定位块重叠");
    badIds.add("header");
  }
  if (hits(header, qrBlock)) {
    issues.push("页眉与二维码重叠");
    badIds.add("header");
    badIds.add("qr");
  }
  if (hits(qrBlock, content)) {
    issues.push("二维码与正文区重叠");
    badIds.add("qr");
    badIds.add("content");
  }
  if (hits(header, content)) {
    issues.push("页眉与正文区重叠");
    badIds.add("header");
    badIds.add("content");
  }
}

function insidePage(rect, pageWidth, pageHeight) {
  return rect.x >= SAFE_INSET && rect.y >= SAFE_INSET && rect.x + rect.w <= pageWidth - SAFE_INSET && rect.y + rect.h <= pageHeight - SAFE_INSET;
}

function hits(left, right) {
  return left.x < right.x + right.w && right.x < left.x + left.w && left.y < right.y + right.h && right.y < left.y + left.h;
}

function pairState(params) {
  const keys = ["qr_x", "qr_y"];
  const present = keys.map((key) => params[key] != null);
  if (present[0] !== present[1]) return "half";
  if (!present[0]) return "empty";
  for (const key of keys) {
    const value = params[key];
    if (typeof value === "boolean" || !Number.isFinite(Number(value))) {
      return "bad";
    }
    if (Number(value) < 0) return "bad";
  }
  return "set";
}

function tagFloor(badIds, key) {
  if (key.startsWith("margin_")) badIds.add("margins");
  if (key === "qr_module" || key === "qr_quiet_modules" || key.startsWith("qr_")) badIds.add("qr");
  if (key.startsWith("header_")) badIds.add("header");
  if (key === "large_height" || key === "line_height" || key === "font_size") badIds.add("content");
}

function floorText(value) {
  return Number.isInteger(value) ? String(value) : String(value);
}

function numberOf(value) {
  const number = Number(value);
  return Number.isFinite(number) ? number : 0;
}
