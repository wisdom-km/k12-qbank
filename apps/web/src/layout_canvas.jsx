import { useEffect, useRef, useState } from "react";
import {
  QR_MODULES,
  clampDragPatch,
  formatPtCm,
  pdfToScreenRect,
  ptToCm,
  screenDeltaToPdfDelta,
} from "./layout_canvas_math.js";

const MODE_ON = "inline-flex items-center justify-center min-h-9 px-gutter-sm rounded bg-light-primary text-light-on-primary font-label text-label-md";
const MODE_OFF = "inline-flex items-center justify-center min-h-9 px-gutter-sm rounded border border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface font-label text-label-md";
const SAFE_FONT = 11;

function boxesOverlap(a, b, gap) {
  const pad = gap || 0;
  return a.x < b.x + b.w + pad && a.x + a.w + pad > b.x && a.y < b.y + b.h + pad && a.y + a.h + pad > b.y;
}

function safeLabelPoint(safe, header, content, marks) {
  const textW = SAFE_FONT * 3;
  let x = safe.x + 8;
  let y = safe.y + safe.h - 8;
  const labelBox = (px, py) => ({ x: px, y: py - SAFE_FONT, w: textW, h: SAFE_FONT });
  const list = Array.isArray(marks) ? marks : [];
  const bottomLeft = list
    .filter((mark) => mark.x <= safe.x + safe.w * 0.5 && mark.y + mark.h >= safe.y + safe.h * 0.5)
    .sort((left, right) => (right.y + right.h) - (left.y + left.h))[0];
  if (bottomLeft && boxesOverlap(labelBox(x, y), bottomLeft, 2)) {
    x = bottomLeft.x + bottomLeft.w + 8;
  }
  const obstacles = [];
  if (header && header.w > 0 && header.h > 0) obstacles.push(header);
  if (content && content.w > 0 && content.h > 0) {
    obstacles.push({ x: content.x, y: content.y, w: content.w, h: Math.min(18, content.h) });
  }
  for (const mark of list) obstacles.push(mark);
  for (let step = 0; step < 8; step += 1) {
    const hit = obstacles.find((item) => boxesOverlap(labelBox(x, y), item, 1));
    if (!hit) break;
    const nextX = hit.x + hit.w + 8;
    if (nextX + textW <= safe.x + safe.w - 4) x = nextX;
    else {
      x = safe.x + 8;
      y = hit.y - 8;
    }
  }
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
  const stageRef = useRef(null);
  const [hud, setHud] = useState("");
  const [mode, setMode] = useState("fit");
  const [availW, setAvailW] = useState(0);
  const [vh, setVh] = useState(() => (typeof window !== "undefined" && window.innerHeight) || 900);
  const [viewportW, setViewportW] = useState(() => (typeof window !== "undefined" && window.innerWidth) || 1024);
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

  useEffect(() => {
    function readViewport() {
      setVh(window.innerHeight || 900);
      setViewportW(window.innerWidth || 1024);
    }
    readViewport();
    window.addEventListener("resize", readViewport);
    return () => window.removeEventListener("resize", readViewport);
  }, []);

  useEffect(() => {
    const node = stageRef.current;
    if (!node || typeof ResizeObserver !== "function") return undefined;
    const observer = new ResizeObserver((entries) => {
      const entry = entries && entries[0];
      const width = entry && entry.contentRect ? entry.contentRect.width : 0;
      setAvailW(Number(width) || 0);
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  const idle = `纸张 ${ptToCm(pageWidth).toFixed(1)} × ${ptToCm(pageHeight).toFixed(1)} cm · 正文宽 ${ptToCm(geometry.content.w).toFixed(1)} cm`;
  const bad = badIds || new Set();
  const aspect = pageHeight > 0 ? pageWidth / pageHeight : 595 / 842;
  const frame = frameSize(mode, availW, aspect, vh, viewportW);
  const stageClass = mode === "fill"
    ? "flex-1 w-full min-w-0 max-h-[78vh] overflow-y-auto overflow-x-hidden flex items-start justify-center"
    : "flex-1 w-full min-w-0 overflow-hidden flex items-center justify-center";
  const marks = geometry.marks.map((mark) => toScreen(mark));
  const safeLabel = safeLabelPoint(safe, header, content, marks);

  return (
    <div className="layout-canvas-wrap bg-light-surface-container rounded-md p-gutter-sm overflow-hidden flex flex-col flex-1 min-h-0 min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-gutter-sm mb-gutter-sm">
        <p className="layout-hud m-0 text-light-primary font-body text-body-md">{hud || idle}</p>
        <div className="flex flex-wrap items-center gap-gutter-xs" role="group" aria-label="画布视图">
          <button type="button" className={mode === "fit" ? MODE_ON : MODE_OFF} aria-pressed={mode === "fit"} onClick={() => setMode("fit")}>整页适配</button>
          <button type="button" className={mode === "fill" ? MODE_ON : MODE_OFF} aria-pressed={mode === "fill"} onClick={() => setMode("fill")}>撑满列宽</button>
        </div>
      </div>
      <div ref={stageRef} data-canvas-stage className={stageClass}>
      <div className="layout-canvas-frame shrink-0" data-canvas-mode={mode} style={frame.style}>
      <svg
        className="layout-paper w-full h-full block"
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
        <text x={safeLabel.x} y={safeLabel.y} className="layout-safe-label" fill="#64748b" fontSize="11" fontWeight="500">
          安全区
        </text>
        {marks.map((screen, index) => (
          <rect key={index} x={screen.x} y={screen.y} width={screen.w} height={screen.h} className="layout-mark" />
        ))}
        <g clipPath="url(#layout-content-clip)">
          <rect x={content.x} y={content.y} width={content.w} height={content.h} className={bad.has("content") ? "layout-content bad" : "layout-content"} />
          <SampleText block={samples.choice} text="1. 选择题样例" size={Math.max(12, params.font_size)} />
          <rect x={samples.letter.x} y={samples.letter.y} width={samples.letter.w} height={samples.letter.h} className="layout-answer" />
          <Handle box={samples.letter} name="letter-resize" />
          <SampleText block={samples.fill} text="2. 填空题样例 ____" size={Math.max(12, params.font_size)} />
          {samples.blanks.map((box, index) => (
            <rect key={index} x={box.x} y={box.y} width={box.w} height={box.h} className="layout-answer" />
          ))}
          <Handle box={samples.blanks[1] || samples.blanks[0]} name="blank-resize" />
          <SampleText block={samples.solve} text="3. 解答题样例" size={Math.max(12, params.font_size)} />
          <rect x={samples.large.x} y={samples.large.y} width={samples.large.w} height={samples.large.h} className="layout-answer" />
          <rect x={samples.large.x} y={samples.large.y + samples.large.h - 8} width={samples.large.w} height={8} data-handle="large-resize" className="layout-edge" />
        </g>
        <clipPath id="layout-content-clip">
          <rect x={content.x} y={content.y} width={content.w} height={content.h} />
        </clipPath>
        <MarginLines pageWidth={pageWidth} pageHeight={pageHeight} params={params} bad={bad.has("margins")} />
        <g data-handle="header">
          <rect x={header.x} y={header.y} width={header.w} height={header.h} className={bad.has("header") ? "layout-header bad" : "layout-header"} />
          <text x={header.x + 4} y={header.y + header.h * 0.72} className="layout-header-text" fontSize={Math.max(11, params.header_font_size)}>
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
    </div>
  );
}

function frameSize(mode, availW, aspect, vh, viewportW) {
  if (!(availW > 8)) return { style: { width: "100%", aspectRatio: String(aspect) } };
  const width = mode === "fill" || viewportW < 1024
    ? Math.max(240, Math.floor(availW))
    : Math.max(240, Math.floor(Math.min(availW, Math.max(540, Math.min(960, Math.round((vh || 900) * 0.76))) * aspect)));
  return { style: { width: width + "px", height: Math.round(width / aspect) + "px" } };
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
      <circle cx={left} cy={pageHeight / 2} r="8" data-handle="margin-left" stroke="#ffffff" strokeWidth="2" />
      <circle cx={right} cy={pageHeight / 2} r="8" data-handle="margin-right" stroke="#ffffff" strokeWidth="2" />
      <circle cx={pageWidth / 2} cy={top} r="8" data-handle="margin-top" stroke="#ffffff" strokeWidth="2" />
      <circle cx={pageWidth / 2} cy={bottom} r="8" data-handle="margin-bottom" stroke="#ffffff" strokeWidth="2" />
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
  return <rect x={box.x + box.w - 12} y={box.y + box.h - 12} width="12" height="12" rx="2" data-handle={name} className="layout-handle" stroke="#ffffff" strokeWidth="1.5" />;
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
