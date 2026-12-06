/** Normalized answer boxes. Fractions are top-left, already clamped by the caller when cropped. */

const PAD_X = 0.03;
const PAD_Y = 0.02;

function round6(value) {
  return Math.round(value * 1e6) / 1e6;
}

export function expandBox(box, padX = PAD_X, padY = PAD_Y) {
  const x0 = clamp(Number(box.x) - padX);
  const y0 = clamp(Number(box.y) - padY);
  const x1 = clamp(Number(box.x) + Number(box.w) + padX);
  const y1 = clamp(Number(box.y) + Number(box.h) + padY);
  return {
    x: round6(x0),
    y: round6(y0),
    w: round6(Math.max(0, x1 - x0)),
    h: round6(Math.max(0, y1 - y0)),
  };
}

export function unionBox(boxes, pageNo) {
  const rows = (boxes || []).filter((box) => !pageNo || Number(box.page_no) === Number(pageNo));
  if (!rows.length) return null;
  const left = Math.min(...rows.map((box) => Number(box.x)));
  const top = Math.min(...rows.map((box) => Number(box.y)));
  const right = Math.max(...rows.map((box) => Number(box.x) + Number(box.w)));
  const bottom = Math.max(...rows.map((box) => Number(box.y) + Number(box.h)));
  return { x: left, y: top, w: Math.max(0, right - left), h: Math.max(0, bottom - top) };
}

export function pageOfItem(item) {
  const boxes = item && item.boxes;
  if (boxes && boxes.length) return Number(boxes[0].page_no) || 1;
  return Number(item && item.page_no) || 1;
}

export function boxTone(item, selectedOrder) {
  if (item && item.order_no === selectedOrder) return "selected";
  if (item && item.decision) return "confirmed";
  const suggestion = item && item.suggestion;
  if (suggestion && (suggestion.needs_review || suggestion.verdict === "unsure" || suggestion.verdict === "incorrect")) return "review";
  return "open";
}

export function overlayBoxes(items, selectedOrder) {
  const rows = [];
  for (const item of items || []) {
    const tone = boxTone(item, selectedOrder);
    for (const box of item.boxes || []) {
      rows.push({
        page_no: Number(box.page_no),
        box_no: Number(box.box_no),
        x: Number(box.x),
        y: Number(box.y),
        w: Number(box.w),
        h: Number(box.h),
        kind: box.kind || "",
        order_no: item.order_no,
        tone,
      });
    }
  }
  return rows;
}

export function wantsCloseup(item, editing) {
  const boxes = item && item.boxes;
  if (!boxes || !boxes.length) return false;
  if (editing) return true;
  if (!item.decision) return true;
  const suggestion = item.suggestion;
  if (!suggestion) return false;
  return Boolean(suggestion.needs_review || suggestion.verdict === "unsure" || suggestion.verdict === "incorrect");
}

export function boxClass(tone) {
  if (tone === "selected") return "pointer-events-auto absolute rounded-md border-2 border-light-primary bg-light-primary/25";
  if (tone === "confirmed") return "pointer-events-auto absolute rounded-md border-2 border-success bg-success/15";
  if (tone === "review") return "pointer-events-auto absolute rounded-md border-2 border-warning bg-warning/25";
  return "pointer-events-auto absolute rounded-md border border-light-outline bg-light-primary/10";
}

function clamp(value) {
  if (!Number.isFinite(value) || value < 0) return 0;
  if (value > 1) return 1;
  return value;
}
