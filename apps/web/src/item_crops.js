/** Browser-only JPEG crops. Nothing here is written to disk or to a log. */

import { expandBox, unionBox } from "./grade_boxes.js";

const MAX_EDGE = 480;
const QUALITY = 0.62;
const PER_CHARS = 160000;
const TOTAL_CHARS = 520000;
const CROP_TYPES = new Set(["fill_blank", "solution", "composite"]);

export async function collectItemCrops({ call, paperId, pageNo, intakeId }) {
  if (!paperId || !pageNo || !intakeId) return {};
  const review = await call("/api/practice/papers/" + paperId + "/review");
  const wanted = ((review && review.items) || []).filter((item) => {
    if (!CROP_TYPES.has(item.question_type)) return false;
    return (item.boxes || []).some((box) => Number(box.page_no) === Number(pageNo));
  });
  if (!wanted.length) return {};
  const response = await fetch("/api/practice/intake/" + intakeId + "/image", { credentials: "same-origin" });
  if (!response.ok) return {};
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  try {
    const image = await loadImage(url);
    const crops = {};
    let total = 0;
    for (const item of wanted) {
      const region = unionBox(item.boxes, pageNo);
      if (!region) continue;
      const encoded = cropJpeg(image, expandBox(region));
      if (!encoded || encoded.length > PER_CHARS) continue;
      if (total + encoded.length > TOTAL_CHARS) break;
      crops[String(item.order_no)] = encoded;
      total += encoded.length;
    }
    return crops;
  } finally {
    URL.revokeObjectURL(url);
  }
}

export function cropJpeg(image, region) {
  try {
    const width = image.naturalWidth || image.width;
    const height = image.naturalHeight || image.height;
    if (!width || !height) return "";
    const sw = Math.max(1, Math.round(region.w * width));
    const sh = Math.max(1, Math.round(region.h * height));
    const scale = Math.min(1, MAX_EDGE / Math.max(sw, sh));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(sw * scale));
    canvas.height = Math.max(1, Math.round(sh * scale));
    const context = canvas.getContext("2d");
    if (!context) return "";
    context.drawImage(
      image,
      region.x * width,
      region.y * height,
      sw,
      sh,
      0,
      0,
      canvas.width,
      canvas.height,
    );
    const url = canvas.toDataURL("image/jpeg", QUALITY);
    const mark = "base64,";
    const at = url.indexOf(mark);
    return at < 0 ? "" : url.slice(at + mark.length);
  } catch {
    return "";
  }
}

function loadImage(url) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("image"));
    image.src = url;
  });
}
