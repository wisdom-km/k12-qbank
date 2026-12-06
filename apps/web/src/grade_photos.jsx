/** Left column of the grading desk. A missing photo never blocks the teacher. */

import { useEffect, useRef, useState } from "react";
import { Icon } from "./icons.jsx";

const STOPS = [50, 75, 100, 125, 150, 200, 250, 300];
const pageTabOn = "h-10 min-h-10 px-gutter-sm inline-flex items-center justify-center rounded bg-light-surface-container-lowest text-light-primary font-label text-label-md whitespace-nowrap";
const pageTabOff = "h-10 min-h-10 px-gutter-sm inline-flex items-center justify-center rounded text-light-on-surface-variant font-label text-label-md whitespace-nowrap";
const zoomBtn = "h-10 min-h-10 px-gutter-sm inline-flex items-center justify-center gap-gutter-xs whitespace-nowrap rounded bg-light-surface-container-lowest border border-light-outline-variant text-light-on-surface font-label text-label-md";

export function GradePhotos({ paperId, call, identity = "", papers = [], onSwitch }) {
  const [pages, setPages] = useState([]);
  const [current, setCurrent] = useState("");
  const [url, setUrl] = useState("");
  const [zoom, setZoom] = useState({ mode: "fit", percent: 150 });
  const frameRef = useRef(null);
  const [note, setNote] = useState("");

  useEffect(() => {
    let stop = false;
    call("/api/practice/papers/" + paperId + "/intake")
      .then((body) => {
        if (stop) return;
        const rows = body && Array.isArray(body.pages) ? body.pages.filter((page) => page && page.received && page.intake_id) : [];
        setPages(rows);
        setCurrent(rows[0] ? rows[0].intake_id : "");
        setNote(rows.length ? "" : "这张卷还没有收卷照片，可以先手评。");
      })
      .catch((reason) => {
        if (stop) return;
        setPages([]);
        setCurrent("");
        setNote(reason && reason.status === 410 ? "收卷原图已归档，仍可手评。" : "这张卷还没有收卷照片，可以先手评。");
      });
    return () => {
      stop = true;
    };
  }, [paperId, call]);

  useEffect(() => {
    let stop = false;
    let objectUrl = "";
    if (!current) {
      setUrl("");
      return undefined;
    }
    fetch("/api/practice/intake/" + current + "/image", { credentials: "same-origin" })
      .then(async (response) => {
        if (stop) return;
        if (response.status === 410) {
          setUrl("");
          setNote("收卷原图已归档，仍可手评。");
          return;
        }
        if (!response.ok) {
          setUrl("");
          setNote("原图暂时打不开，仍可手评。");
          return;
        }
        const blob = await response.blob();
        if (stop) return;
        if (typeof URL.createObjectURL !== "function") {
          setNote("原图已收到。当前环境不能预览，仍可手评。");
          return;
        }
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
        setNote("");
      })
      .catch(() => {
        if (!stop) setNote("原图暂时打不开，仍可手评。");
      });
    return () => {
      stop = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [current]);

  useEffect(() => {
    const node = frameRef.current;
    if (!node) return undefined;
    function onWheel(event) {
      if (!event.ctrlKey) return;
      event.preventDefault();
      setZoom((currentZoom) => moveZoom(currentZoom, event.deltaY < 0 ? 1 : -1));
    }
    node.addEventListener("wheel", onWheel, { passive: false });
    return () => node.removeEventListener("wheel", onWheel);
  }, [url, zoom.mode]);

  const page = pages.find((row) => row.intake_id === current);
  const zoomed = zoom.mode === "percent";

  const shortId = "#" + String(paperId || "").slice(0, 8);

  return (
    <section className="bg-light-surface-container p-gutter-lg lg:sticky lg:top-0 lg:h-screen lg:overflow-y-auto flex flex-col gap-gutter-md min-w-0" aria-label="收卷原图">
      <header className="flex flex-wrap items-center justify-between gap-gutter-sm">
        <div className="flex flex-wrap items-center gap-gutter-sm min-w-0">
          <h1 className="font-headline text-headline-md text-light-on-surface">{identity || "收卷原图"}</h1>
          <span className="font-mono text-mono-sm text-light-on-surface-variant">{shortId}</span>
          {papers.length > 1 ? (
            <label className="min-w-0">
              <span className="sr-only">切换纸卷</span>
              <select className="max-w-full min-w-0 px-gutter-sm py-gutter-xs rounded bg-light-surface-container-lowest border border-light-outline-variant font-label text-label-md" aria-label="切换纸卷" value={paperId} onChange={(event) => onSwitch && onSwitch(event.target.value)}>
                {papers.map((row) => (
                  <option key={row.paper_id} value={row.paper_id}>{paperSwitchLabel(row)}</option>
                ))}
              </select>
            </label>
          ) : null}
        </div>
        <div className="flex items-center gap-gutter-xs flex-nowrap h-10" aria-label="页码与缩放">
          {pages.length ? (
            <div role="tablist" aria-label="纸卷页码切换" className="inline-flex items-center h-10 min-h-10 rounded-md bg-light-surface-container-high">
              {pages.map((row) => (
                <button
                  key={row.intake_id}
                  type="button"
                  role="tab"
                  aria-selected={row.intake_id === current}
                  className={row.intake_id === current ? pageTabOn : pageTabOff}
                  onClick={() => {
                    setZoom({ mode: "fit", percent: 150 });
                    setCurrent(row.intake_id);
                  }}
                >
                  第 {row.page_no} 页
                </button>
              ))}
            </div>
          ) : null}
          <div className="inline-flex items-center h-10 flex-nowrap gap-gutter-xs" aria-label="缩放">
            <button type="button" className={zoomBtn} aria-pressed={!zoomed} onClick={() => setZoom({ mode: "fit", percent: 150 })}>适合页面</button>
            <button type="button" className={zoomBtn} aria-label="缩小" onClick={() => setZoom((currentZoom) => moveZoom(currentZoom, -1))}><Icon name="minus" />-</button>
            <span className="h-10 min-w-14 inline-flex items-center justify-center font-mono text-label-md tabular-nums whitespace-nowrap">{zoomed ? zoom.percent + "%" : "适合"}</span>
            <button type="button" className={zoomBtn} aria-label="放大" onClick={() => setZoom((currentZoom) => moveZoom(currentZoom, 1))}><Icon name="plus" />+</button>
            <button type="button" className={zoomBtn} onClick={() => setZoom({ mode: "fit", percent: 150 })}><Icon name="restore" />还原</button>
          </div>
        </div>
      </header>
      {url ? (
        <div
          ref={frameRef}
          data-photo-frame
          className={zoomed ? "photo-frame w-full h-[75vh] min-h-[16rem] rounded-lg bg-light-surface-container-lowest border border-light-outline-variant overflow-x-scroll overflow-y-scroll cursor-grab active:cursor-grabbing" : "w-full h-[75vh] min-h-[16rem] rounded-lg bg-light-surface-container-lowest border border-light-outline-variant overflow-hidden flex items-center justify-center"}
          onMouseDown={zoomed ? startPan : undefined}
        >
          {zoomed ? (
            <div style={{ width: zoom.percent + "%", minHeight: "calc(100% + 64px)" }}>
              <img className="block h-auto max-w-none" style={{ width: "100%" }} src={url} alt={page ? "收卷原图 第 " + page.page_no + " 页" : "收卷原图"} draggable="false" />
            </div>
          ) : (
            <img className="max-w-full max-h-[75vh] w-auto h-auto object-contain block" src={url} alt={page ? "收卷原图 第 " + page.page_no + " 页" : "收卷原图"} draggable="false" />
          )}
        </div>
      ) : (
        <p className="font-body text-body-md text-light-on-surface-variant">{note || "这张卷还没有收卷照片，可以先手评。"}</p>
      )}
    </section>
  );
}

function moveZoom(currentZoom, direction) {
  if (!currentZoom || currentZoom.mode !== "percent") {
    return { mode: "percent", percent: direction > 0 ? 150 : 100 };
  }
  const index = STOPS.indexOf(currentZoom.percent);
  const next = index < 0 ? 150 : STOPS[Math.min(STOPS.length - 1, Math.max(0, index + direction))];
  return { mode: "percent", percent: next };
}

function startPan(event) {
  if (event.button !== 0) return;
  const frame = event.currentTarget;
  const originX = event.clientX;
  const originY = event.clientY;
  const left = frame.scrollLeft;
  const top = frame.scrollTop;
  function move(ev) {
    frame.scrollLeft = left - (ev.clientX - originX);
    frame.scrollTop = top - (ev.clientY - originY);
  }
  function up() {
    window.removeEventListener("mousemove", move);
    window.removeEventListener("mouseup", up);
  }
  window.addEventListener("mousemove", move);
  window.addEventListener("mouseup", up);
}

function paperSwitchLabel(row) {
  const who = row.printed_external_id || row.student_id || "";
  const title = row.paper_title || "纸卷";
  const short = "#" + String(row.paper_id || "").slice(0, 8);
  return who + " · " + title + "（" + short + "）";
}
