/** One in-card close-up. The slice stays in the browser. */

import { useEffect, useState } from "react";
import { expandBox, unionBox } from "./grade_boxes.js";
import { cropJpeg } from "./item_crops.js";

export function HandwritingCrop({ src, boxes, pageNo, active }) {
  const [preview, setPreview] = useState("");
  const region = active ? unionBox(boxes, pageNo) : null;

  useEffect(() => {
    if (!src || !region) {
      setPreview("");
      return undefined;
    }
    let stop = false;
    const image = new Image();
    image.onload = () => {
      const encoded = cropJpeg(image, expandBox(region));
      if (!stop) setPreview(encoded ? "data:image/jpeg;base64," + encoded : "");
    };
    image.onerror = () => {
      if (!stop) setPreview("");
    };
    image.src = src;
    return () => {
      stop = true;
    };
  }, [src, region && region.x, region && region.y, region && region.w, region && region.h]);

  if (!preview) return null;
  return (
    <figure className="bg-light-surface-container-low rounded-md p-gutter-sm flex flex-col gap-gutter-xs">
      <figcaption className="font-label text-label-md text-light-on-surface-variant">作答区域特写</figcaption>
      <img className="max-w-full max-h-56 w-auto h-auto object-contain self-start rounded-md border border-light-outline-variant" src={preview} alt="作答区域特写" />
    </figure>
  );
}
