import { useRef, useState } from "react";
import {
  QR_MODULES,
  clampDragPatch,
  formatPtCm,
  pdfToScreenRect,
  ptToCm,
  screenDeltaToPdfDelta,
} from "./layout_canvas_math.js";

function safeLabelPoint(safe, header) {
  const headerBottom = header.y + header.h;
  let y = headerBottom + 18;
  const limit = safe.y + Math.max(18, safe.h - 8);
  if (y > limit) y = Math.min(limit, safe.y + 14);
  let x = safe.x + 8;
  const overlaps = header.x < x + 72 && header.x + header.w > x && header.y < y + 8 && headerBottom > y - 14;
  if (overlaps) x = Math.min(safe.x + Math.max(8, safe.w - 56), header.x + header.w + 8);
  return { x, y };
}

const HANDLES = {
  header: "页眉",
  "margin-left": "左边距",
  "margin-right": "右边距",
  "margin-top": "上边距",
  "margin-bottom": "下边距",
  qr: "二维码",
  "qr-resize": "二维码模块",
  "letter-resize": "letter 框",
  "blank-resize": "blank 框",
  "large-resize": "large 框",
};

export function LayoutCanvas({ params, geometry, badIds, onChange, onCommit }) {
  const drag = useRef(null);
  const [hud, setHud] = useState("");
  const pageWidth = params.page_width;
  const pageHeight = params.page_height;
  const toScreen = (rect) => pdfToScreenRect(rect, pageHeight, 1);
  const safe = toScreen(geometry.safeZone);
  const content = toScreen(geometry.content);
  const header = toScreen(geometry.header);
  const qr = toScreen(geometry.qrBlock);
  const qrInner = toScreen(geometry.qrInner);
  const samples = sampleBlocks(params, geometry.content, pageHeight);

  function onPointerDown(event) {
    const node = event.target.closest ? event.target.closest("[data-handle]") : null;
    if (!node) return;
    const handle = node.getAttribute("data-handle");
    if (!HANDLES[handle]) return;
    if (typeof event.currentTarget.setPointerCapture === "function") {
      event.currentTarget.setPointerCapture(event.pointerId);
    }
    drag.current = {
      handle,
      x: event.clientX,
      y: event.clientY,
      params,
      originX: geometry.qrInner.x,
      originY: geometry.qrInner.y,
      latest: params,
    };
    setHud(readout(handle, params, geometry));
  }

  function onPointerMove(event) {
    const active = drag.current;
    if (!active) return;
    const scale = pointerScale(event.currentTarget, pageWidth);
    const delta = screenDeltaToPdfDelta(event.clientX - active.x, event.clientY - active.y, scale);
    const next = clampDragPatch(active.params, patchFor(active, delta));
    active.latest = next;
    setHud(readout(active.handle, next, geometry));
    onChange(next);
  }

  function finish(event) {
    const active = drag.current;
    if (!active) return;
    if (typeof event.currentTarget.releasePointerCapture === "function" && event.currentTarget.hasPointerCapture?.(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    drag.current = null;
    setHud("");
    onCommit(active.latest);
  }

  const idle = `纸张 ${ptToCm(pageWidth).toFixed(1)} × ${ptToCm(pageHeight).toFixed(1)} cm · 正文宽 ${ptToCm(geometry.content.w).toFixed(1)} cm`;
  const bad = badIds || new Set();

  return (
    <div className="layout-canvas-wrap bg-light-surface-container rounded-md p-gutter-sm overflow-hidden">
      <p className="layout-hud m-0 mb-gutter-sm text-light-primary font-body text-body-md">{hud || idle}</p>
      <div
        className="layout-canvas-frame mx-auto w-full max-w-[460px] xl:max-w-[500px]"
        style={{ "--page-aspect": pageHeight > 0 ? String(pageWidth / pageHeight) : "0.707" }}
      >
      <svg
        className="layout-paper max-h-[70vh] w-auto max-w-full h-auto"
        viewBox={`0 0 ${pageWidth} ${pageHeight}`}
        role="img"
        aria-label="卷面画布"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={finish}
        onPointerCancel={finish}
      >
        <rect x="0" y="0" width={pageWidth} height={pageHeight} className="layout-sheet" />
        <rect x={safe.x} y={safe.y} width={safe.w} height={safe.h} className="layout-safe" />
        <text x={safeLabelPoint(safe, header).x} y={safeLabelPoint(safe, header).y} className="layout-safe-label">
          安全区
        </text>
        {geometry.marks.map((mark, index) => {
          const screen = toScreen(mark);
          return <rect key={index} x={screen.x} y={screen.y} width={screen.w} height={screen.h} className="layout-mark" />;
        })}
        <g clipPath="url(#layout-content-clip)">
          <rect x={content.x} y={content.y} width={content.w} height={content.h} className={bad.has("content") ? "layout-content bad" : "layout-content"} />
          <SampleText block={samples.choice} text="1. 选择题样例" size={params.font_size} />
          <rect x={samples.letter.x} y={samples.letter.y} width={samples.letter.w} height={samples.letter.h} className="layout-answer" />
          <Handle box={samples.letter} name="letter-resize" />
          <SampleText block={samples.fill} text="2. 填空题样例 ____" size={params.font_size} />
          {samples.blanks.map((box, index) => (
            <rect key={index} x={box.x} y={box.y} width={box.w} height={box.h} className="layout-answer" />
          ))}
          <Handle box={samples.blanks[1] || samples.blanks[0]} name="blank-resize" />
          <SampleText block={samples.solve} text="3. 解答题样例" size={params.font_size} />
          <rect x={samples.large.x} y={samples.large.y} width={samples.large.w} height={samples.large.h} className="layout-answer" />
          <rect x={samples.large.x} y={samples.large.y + samples.large.h - 8} width={samples.large.w} height={8} data-handle="large-resize" className="layout-edge" />
        </g>
        <clipPath id="layout-content-clip">
          <rect x={content.x} y={content.y} width={content.w} height={content.h} />
        </clipPath>
        <MarginLines pageWidth={pageWidth} pageHeight={pageHeight} params={params} bad={bad.has("margins")} />
        <g data-handle="header">
          <rect x={header.x} y={header.y} width={header.w} height={header.h} className={bad.has("header") ? "layout-header bad" : "layout-header"} />
          <text x={header.x + 4} y={header.y + header.h * 0.72} className="layout-header-text" fontSize={params.header_font_size}>
            preview 第 1 页 / 共 1 页
          </text>
        </g>
        <g data-handle="qr">
          <rect x={qr.x} y={qr.y} width={qr.w} height={qr.h} className={bad.has("qr") ? "layout-quiet bad" : "layout-quiet"} />
          <QrGrid box={qrInner} />
          <Handle box={qr} name="qr-resize" />
        </g>
      </svg>
      </div>
    </div>
  );
}

function MarginLines({ pageWidth, pageHeight, params, bad }) {
  const left = params.margin_left;
  const right = pageWidth - params.margin_right;
  const top = params.margin_top;
  const bottom = pageHeight - params.margin_bottom;
  const stroke = bad ? "layout-margin bad" : "layout-margin";
  return (
    <g className={stroke}>
      <line x1={left} y1="0" x2={left} y2={pageHeight} data-handle="margin-left" />
      <line x1={right} y1="0" x2={right} y2={pageHeight} data-handle="margin-right" />
      <line x1="0" y1={top} x2={pageWidth} y2={top} data-handle="margin-top" />
      <line x1="0" y1={bottom} x2={pageWidth} y2={bottom} data-handle="margin-bottom" />
      <circle cx={left} cy={pageHeight / 2} r="7" data-handle="margin-left" />
      <circle cx={right} cy={pageHeight / 2} r="7" data-handle="margin-right" />
      <circle cx={pageWidth / 2} cy={top} r="7" data-handle="margin-top" />
      <circle cx={pageWidth / 2} cy={bottom} r="7" data-handle="margin-bottom" />
    </g>
  );
}

function SampleText({ block, text, size }) {
  return (
    <text x={block.x} y={block.y + size} fontSize={size} className="layout-sample">
      {text}
    </text>
  );
}

function Handle({ box, name }) {
  if (!box) return null;
  return <rect x={box.x + box.w - 10} y={box.y + box.h - 10} width="10" height="10" data-handle={name} className="layout-handle" />;
}

function QrGrid({ box }) {
  const cells = [0.15, 0.4, 0.62];
  return (
    <g>
      <rect x={box.x} y={box.y} width={box.w} height={box.h} className="layout-qr" />
      {cells.map((row) =>
        cells.map((column) => (
          <rect
            key={`${row}-${column}`}
            x={box.x + box.w * column}
            y={box.y + box.h * row}
            width={box.w * 0.16}
            height={box.h * 0.16}
            className="layout-qr-cell"
          />
        )),
      )}
    </g>
  );
}

function sampleBlocks(params, content, pageHeight) {
  const screen = pdfToScreenRect(content, pageHeight, 1);
  let y = screen.y + 8;
  const left = screen.x + 8;
  const width = Math.max(20, screen.w - 16);
  const choice = { x: left, y, w: width, h: params.line_height };
  const letter = {
    x: screen.x + screen.w - params.letter_width - 8,
    y,
    w: params.letter_width,
    h: params.letter_height,
  };
  y += Math.max(params.line_height, params.letter_height) + params.item_gap;
  const fill = { x: left, y, w: width, h: params.line_height };
  y += params.line_height + params.box_top_gap;
  const blankW = params.blank_width;
  const blanks = [0, 1].map((index) => ({
    x: left + index * (blankW + params.blank_gap),
    y,
    w: blankW,
    h: params.blank_height,
  }));
  y += params.blank_height + params.item_gap;
  const solve = { x: left, y, w: width, h: params.line_height };
  y += params.line_height + params.box_top_gap;
  const large = { x: left, y, w: Math.max(20, width - params.letter_width), h: params.large_height };
  return { choice, letter, fill, blanks, solve, large };
}

function patchFor(active, delta) {
  const { handle, params, originX, originY } = active;
  const { dx, dy } = delta;
  if (handle === "header") return { header_x: params.header_x + dx, header_y: params.header_y + dy };
  if (handle === "margin-left") return { margin_left: params.margin_left + dx };
  if (handle === "margin-right") return { margin_right: params.margin_right - dx };
  if (handle === "margin-top") return { margin_top: params.margin_top - dy };
  if (handle === "margin-bottom") return { margin_bottom: params.margin_bottom + dy };
  if (handle === "qr") {
    const baseX = params.qr_x == null ? originX : params.qr_x;
    const baseY = params.qr_y == null ? originY : params.qr_y;
    return { qr_x: baseX + dx, qr_y: baseY + dy };
  }
  if (handle === "qr-resize") return { qr_module: params.qr_module + dx / (QR_MODULES + 2 * params.qr_quiet_modules) };
  if (handle === "letter-resize") return { letter_width: params.letter_width + dx, letter_height: params.letter_height - dy };
  if (handle === "blank-resize") return { blank_width: params.blank_width + dx, blank_height: params.blank_height - dy };
  if (handle === "large-resize") return { large_height: params.large_height - dy };
  return {};
}

function readout(handle, params, geometry) {
  const name = HANDLES[handle] || "参数";
  if (handle === "qr-resize") return `正在调整：${name} ${formatPt(params.qr_module)} pt`;
  if (handle === "header") return `正在调整：${name} ${formatPtCm(params.header_x)}`;
  if (handle === "qr") return `正在调整：${name} ${formatPtCm(params.qr_x ?? geometry.qrInner.x)}`;
  const key = {
    "margin-left": "margin_left",
    "margin-right": "margin_right",
    "margin-top": "margin_top",
    "margin-bottom": "margin_bottom",
    "letter-resize": "letter_width",
    "blank-resize": "blank_width",
    "large-resize": "large_height",
  }[handle];
  return `正在调整：${name} ${formatPtCm(params[key])}`;
}

function formatPt(value) {
  const number = Number(value);
  return Number.isInteger(number) ? String(number) : number.toFixed(1);
}

function pointerScale(node, pageWidth) {
  const width = node.getBoundingClientRect ? node.getBoundingClientRect().width : 0;
  if (width > 8) return width / pageWidth;
  return 420 / pageWidth;
}
