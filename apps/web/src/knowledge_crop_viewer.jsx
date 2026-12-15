/** Original crop beside a knowledge draft. Fit reuses the grading desk. */

import { useEffect, useRef, useState } from "react";
import { fitPhotoBox } from "./grade_photos.jsx";
import { btnOutline, btnSoft } from "./ui_tone.js";

const STOPS = [50, 75, 100, 150, 200, 300];
const EMPTY = "该草稿未附带原图切片，可对照书目页码直接核验";

export function CropViewer({ cardId, versionNo, hasCrop }) {
  const frameRef = useRef(null);
  const fullRef = useRef(null);
  const [url, setUrl] = useState("");
  const [note, setNote] = useState("");
  const [natural, setNatural] = useState({ width: 0, height: 0 });
  const [frame, setFrame] = useState({ width: 0, height: 0 });
  const [fullFrame, setFullFrame] = useState({ width: 0, height: 0 });
  const [zoom, setZoom] = useState({ mode: "fit", percent: 100 });
  const [full, setFull] = useState(false);

  useEffect(() => {
    setZoom({ mode: "fit", percent: 100 });
    setNatural({ width: 0, height: 0 });
    setFull(false);
  }, [cardId, versionNo, hasCrop]);

  useEffect(() => {
    if (!hasCrop || !cardId || !versionNo) {
      setUrl("");
      setNote("");
      return undefined;
    }
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    let stop = false;
    let current = "";
    fetch("/api/knowledge/cards/" + encodeURIComponent(cardId) + "/versions/" + versionNo + "/crop-image", {
      credentials: "same-origin",
      signal: controller ? controller.signal : undefined,
    })
      .then(async (response) => {
        if (stop) return;
        if (!response.ok) {
          setNote("原图切片暂时打不开，仍可对照书目页码核验。");
          setUrl("");
          return;
        }
        const blob = await response.blob();
        if (stop) return;
        if (typeof URL.createObjectURL !== "function") {
          setNote("原图切片已收到。当前环境不能预览，仍可核验正文。");
          return;
        }
        current = URL.createObjectURL(blob);
        setUrl(current);
        setNote("");
      })
      .catch((reason) => {
        if (stop || (reason && reason.name === "AbortError")) return;
        setNote("原图切片暂时打不开，仍可对照书目页码核验。");
      });
    return () => {
      stop = true;
      if (controller) controller.abort();
      if (current) URL.revokeObjectURL(current);
    };
  }, [cardId, versionNo, hasCrop]);

  useEffect(() => {
    const node = frameRef.current;
    if (!node) return undefined;
    const read = () => setFrame({ width: node.clientWidth, height: node.clientHeight });
    read();
    if (typeof ResizeObserver !== "function") return undefined;
    const observer = new ResizeObserver(read);
    observer.observe(node);
    return () => observer.disconnect();
  }, [hasCrop, url]);

  useEffect(() => {
    if (!full) return undefined;
    function onKey(event) {
      if (event.key === "Escape") setFull(false);
    }
    window.addEventListener("keydown", onKey);
    const node = fullRef.current;
    const read = () => {
      if (node) setFullFrame({ width: node.clientWidth, height: node.clientHeight });
    };
    read();
    let observer = null;
    if (node && typeof ResizeObserver === "function") {
      observer = new ResizeObserver(read);
      observer.observe(node);
    }
    return () => {
      window.removeEventListener("keydown", onKey);
      if (observer) observer.disconnect();
    };
  }, [full]);

  if (!hasCrop) {
    return (
      <section className="min-w-0 rounded-lg border border-light-outline-variant bg-light-surface-container-low p-gutter-md" data-crop-empty="1">
        <p className="font-body text-body-md text-light-on-surface m-0">{EMPTY}</p>
      </section>
    );
  }

  const fitted = placed(frame, natural, zoom);
  return (
    <section className="min-w-0 flex flex-col gap-gutter-sm" data-crop-stage="1">
      <div className="flex flex-wrap gap-gutter-xs">
        {STOPS.map((percent) => (
          <button key={percent} type="button" className={zoom.mode === "zoom" && zoom.percent === percent ? btnSoft : btnOutline} onClick={() => setZoom({ mode: "zoom", percent })}>
            {percent}%
          </button>
        ))}
        <button type="button" className={btnOutline} onClick={() => setZoom({ mode: "fit", percent: 100 })}>重置适配</button>
        <button type="button" className={btnOutline} onClick={() => setFull(true)} disabled={!url}>全屏放大</button>
      </div>
      <div ref={frameRef} className="min-w-0 min-h-64 max-h-[70vh] overflow-auto rounded-lg border border-light-outline-variant bg-light-surface-container-low" data-crop-fit={zoom.mode === "fit" ? "1" : "0"}>
        {url ? (
          <img
            src={url}
            alt="原图切片"
            data-crop-image="1"
            width={fitted ? fitted.width : undefined}
            height={fitted ? fitted.height : undefined}
            className="block max-w-none"
            onLoad={(event) => setNatural({ width: event.currentTarget.naturalWidth, height: event.currentTarget.naturalHeight })}
          />
        ) : (
          <p className="font-body text-body-md text-light-on-surface-variant m-0 p-gutter-md">{note || "正在打开原图切片"}</p>
        )}
      </div>
      {note && url ? <p className="font-body text-body-md text-light-on-surface-variant m-0">{note}</p> : null}
      {full ? (
        <div className="fixed inset-0 z-50 bg-light-surface flex flex-col gap-gutter-sm p-gutter-md" data-crop-fullscreen="1" role="dialog" aria-label="原图切片全屏">
          <div className="flex justify-end">
            <button type="button" className={btnOutline} onClick={() => setFull(false)}>关闭</button>
          </div>
          <div ref={fullRef} className="min-w-0 min-h-0 flex-1 overflow-auto">
            <img src={url} alt="原图切片全屏" data-crop-image="full" className="block max-w-none" width={placed(fullFrame, natural, { mode: "fit", percent: 100 })?.width} height={placed(fullFrame, natural, { mode: "fit", percent: 100 })?.height} />
          </div>
        </div>
      ) : null}
    </section>
  );
}

function placed(frame, natural, zoom) {
  const availW = frame.width > 0 ? frame.width : 0;
  const availH = frame.height > 0 ? frame.height : 0;
  const fitted = fitPhotoBox(availW, availH, natural.width, natural.height);
  if (!fitted || zoom.mode === "fit") return fitted;
  const scale = zoom.percent / 100;
  return { width: Math.max(1, Math.round(fitted.width * scale)), height: Math.max(1, Math.round(fitted.height * scale)) };
}
