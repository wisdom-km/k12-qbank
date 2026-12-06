/** Left column of the grading desk. A missing photo never blocks the teacher. */

import { useEffect, useRef, useState } from "react";
import { boxClass } from "./grade_boxes.js";
import { Icon } from "./icons.jsx";

const STOPS = [50, 75, 100, 125, 150, 200, 250, 300];
const pageTabOn = "h-10 min-h-10 px-gutter-sm inline-flex items-center justify-center rounded bg-light-surface-container-lowest text-light-primary font-label text-label-md whitespace-nowrap";
const pageTabOff = "h-10 min-h-10 px-gutter-sm inline-flex items-center justify-center rounded text-light-on-surface-variant font-label text-label-md whitespace-nowrap";
const zoomBtn = "h-10 min-h-10 px-gutter-sm inline-flex items-center justify-center gap-gutter-xs whitespace-nowrap rounded bg-light-surface-container-lowest border border-light-outline-variant text-light-on-surface font-label text-label-md";

export function GradePhotos({ paperId, call, identity = "", papers = [], onSwitch, confirmed = null, total = null, boxes = [], selectedOrder = 0, onSelectOrder, focusPage = 0, focusTick = 0, onPage }) {
  const [pages, setPages] = useState([]);
  const [current, setCurrent] = useState("");
  const [url, setUrl] = useState("");
  const [zoom, setZoom] = useState({ mode: "fit", percent: 150 });
  const [full, setFull] = useState(false);
  const [showBoxes, setShowBoxes] = useState(true);
  const frameRef = useRef(null);
  const liveUrl = useRef("");
  const zoomRef = useRef(zoom);
  zoomRef.current = zoom;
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
    return () => {
      if (liveUrl.current) URL.revokeObjectURL(liveUrl.current);
      liveUrl.current = "";
    };
  }, []);

  function showUrl(next) {
    const previous = liveUrl.current;
    liveUrl.current = next;
    setUrl(next);
    if (previous && previous !== next) {
      requestAnimationFrame(() => URL.revokeObjectURL(previous));
    }
  }

  useEffect(() => {
    let stop = false;
    if (!current) {
      showUrl("");
      return undefined;
    }
    fetch("/api/practice/intake/" + current + "/image", { credentials: "same-origin" })
      .then(async (response) => {
        if (stop) return;
        if (response.status === 410) {
          showUrl("");
          setNote("收卷原图已归档，仍可手评。");
          return;
        }
        if (!response.ok) {
          showUrl("");
          setNote("原图暂时打不开，仍可手评。");
          return;
        }
        const blob = await response.blob();
        if (stop) return;
        if (typeof URL.createObjectURL !== "function") {
          setNote("原图已收到。当前环境不能预览，仍可手评。");
          return;
        }
        showUrl(URL.createObjectURL(blob));
        setNote("");
      })
      .catch(() => {
        if (!stop) setNote("原图暂时打不开，仍可手评。");
      });
    return () => {
      stop = true;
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
    const pointers = new Map();
    function onTouchStart(event) {
      for (const touch of event.touches) pointers.set(touch.identifier, { x: touch.clientX, y: touch.clientY });
    }
    function onTouchMove(event) {
      if (event.touches.length === 2) {
        event.preventDefault();
        const [a, b] = [event.touches[0], event.touches[1]];
        const prevA = pointers.get(a.identifier);
        const prevB = pointers.get(b.identifier);
        const dist = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
        if (prevA && prevB) {
          const prev = Math.hypot(prevA.x - prevB.x, prevA.y - prevB.y);
          if (dist > prev * 1.08) setZoom((currentZoom) => moveZoom(currentZoom, 1));
          else if (dist < prev * 0.92) setZoom((currentZoom) => moveZoom(currentZoom, -1));
        }
      } else if (event.touches.length === 1 && zoomRef.current.mode === "percent") {
        const touch = event.touches[0];
        const prev = pointers.get(touch.identifier);
        if (prev) {
          event.preventDefault();
          node.scrollLeft -= touch.clientX - prev.x;
          node.scrollTop -= touch.clientY - prev.y;
        }
      }
      for (const touch of event.touches) pointers.set(touch.identifier, { x: touch.clientX, y: touch.clientY });
    }
    function onTouchEnd(event) {
      for (const touch of event.changedTouches) pointers.delete(touch.identifier);
    }
    node.addEventListener("wheel", onWheel, { passive: false });
    node.addEventListener("touchstart", onTouchStart, { passive: true });
    node.addEventListener("touchmove", onTouchMove, { passive: false });
    node.addEventListener("touchend", onTouchEnd);
    return () => {
      node.removeEventListener("wheel", onWheel);
      node.removeEventListener("touchstart", onTouchStart);
      node.removeEventListener("touchmove", onTouchMove);
      node.removeEventListener("touchend", onTouchEnd);
    };
  }, [url, zoom.mode, full]);

  useEffect(() => {
    if (!focusPage) return;
    const row = pages.find((item) => Number(item.page_no) === Number(focusPage));
    if (row && row.intake_id !== current) setCurrent(row.intake_id);
  }, [focusPage, focusTick, pages]);

  useEffect(() => {
    if (zoom.mode !== "percent") return undefined;
    const frame = frameRef.current;
    if (!frame) return undefined;
    const mark = frame.querySelector('[data-answer-box][data-selected="true"]');
    if (!mark) return undefined;
    const frameRect = frame.getBoundingClientRect();
    const markRect = mark.getBoundingClientRect();
    const left = frame.scrollLeft + (markRect.left - frameRect.left) - (frame.clientWidth - markRect.width) / 2;
    const top = frame.scrollTop + (markRect.top - frameRect.top) - (frame.clientHeight - markRect.height) / 2;
    frame.scrollTo({ left: Math.max(0, left), top: Math.max(0, top), behavior: "smooth" });
    return undefined;
  }, [focusTick, url, zoom.mode, selectedOrder, full]);

  const page = pages.find((row) => row.intake_id === current);
  useEffect(() => {
    if (!onPage) return;
    onPage({ pageNo: page ? page.page_no : 0, intakeId: current || "", url: url || "" });
  }, [onPage, page, current, url]);
  const zoomed = zoom.mode === "percent";
  const shortId = "#" + String(paperId || "").slice(0, 8);
  const fitClass = full
    ? "w-full h-[70vh] min-h-[16rem] rounded-lg bg-light-surface-container-lowest border border-light-outline-variant overflow-hidden flex items-center justify-center"
    : "w-full h-[38vh] max-h-[38vh] lg:h-[75vh] lg:max-h-none lg:min-h-[16rem] rounded-lg bg-light-surface-container-lowest border border-light-outline-variant overflow-hidden flex items-center justify-center";
  const photoAlt = page ? "收卷原图 第 " + page.page_no + " 页" : "收卷原图";
  const pageBoxes = showBoxes && page ? boxes.filter((box) => Number(box.page_no) === Number(page.page_no)) : [];
  const overlay = pageBoxes.length ? (
    <div className="absolute inset-0 pointer-events-none">
      {pageBoxes.map((box) => (
        <button
          key={box.order_no + "-" + box.box_no}
          type="button"
          data-answer-box
          data-order-no={box.order_no}
          data-selected={box.order_no === selectedOrder ? "true" : "false"}
          aria-label={"定位第 " + box.order_no + " 题"}
          className={boxClass(box.tone)}
          style={{ left: (box.x * 100) + "%", top: (box.y * 100) + "%", width: (box.w * 100) + "%", height: (box.h * 100) + "%" }}
          onClick={zoomed ? undefined : (event) => {
            event.stopPropagation();
            if (onSelectOrder) onSelectOrder(box.order_no);
          }}
        />
      ))}
    </div>
  ) : null;
  const photoFrame = url ? (
    <div
      ref={frameRef}
      data-photo-frame
      className={zoomed ? "photo-frame w-full h-[75vh] min-h-[16rem] rounded-lg bg-light-surface-container-lowest border border-light-outline-variant overflow-x-scroll overflow-y-scroll cursor-grab active:cursor-grabbing" : fitClass}
      onMouseDown={zoomed ? (event) => startPan(event, onSelectOrder) : undefined}
    >
      {zoomed ? (
        <div style={{ width: zoom.percent + "%", minHeight: "calc(100% + 64px)" }}>
          <div className="relative w-full">
            <img className="block h-auto max-w-none" style={{ width: "100%" }} src={url} alt={photoAlt} draggable="false" />
            {overlay}
          </div>
        </div>
      ) : (
        <div className="relative inline-flex items-center justify-center max-w-full max-h-full">
          <img className={full ? "max-w-full max-h-full w-auto h-auto object-contain block" : "max-w-full max-h-[38vh] lg:max-h-[75vh] w-auto h-auto object-contain block"} src={url} alt={photoAlt} draggable="false" />
          {overlay}
        </div>
      )}
    </div>
  ) : (
    <p className="font-body text-body-md text-light-on-surface-variant">{note || "这张卷还没有收卷照片，可以先手评。"}</p>
  );

  return (
    <section className="bg-light-surface-container p-gutter-md lg:p-gutter-lg lg:sticky lg:top-0 lg:h-screen lg:overflow-y-auto flex flex-col gap-gutter-md min-w-0 max-lg:overflow-x-hidden" aria-label="收卷原图">
      <header className="max-lg:sticky max-lg:top-14 max-lg:z-10 max-lg:bg-light-surface-container flex flex-wrap items-center justify-between gap-gutter-sm">
        <div className="flex flex-wrap items-center gap-gutter-sm min-w-0">
          <h1 className="font-headline text-headline-md text-light-on-surface">{identity || "收卷原图"}</h1>
          <span className="font-mono text-mono-sm text-light-on-surface-variant">{shortId}</span>
          {confirmed !== null && total !== null ? (
            <span className="inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-light-primary text-light-on-primary font-label text-label-sm tabular-nums whitespace-nowrap">已确认 {confirmed}/{total}</span>
          ) : null}
          {papers.length > 1 ? (
            <label className="min-w-0 max-w-full">
              <span className="sr-only">切换纸卷</span>
              <select className="max-w-full min-w-0 px-gutter-sm py-gutter-xs rounded bg-light-surface-container-lowest border border-light-outline-variant font-label text-label-md" aria-label="切换纸卷" value={paperId} onChange={(event) => onSwitch && onSwitch(event.target.value)}>
                {papers.map((row) => (
                  <option key={row.paper_id} value={row.paper_id}>{paperSwitchLabel(row)}</option>
                ))}
              </select>
            </label>
          ) : null}
        </div>
        <div className="flex items-center gap-gutter-xs flex-nowrap h-10 max-w-full max-lg:overflow-x-auto no-scrollbar" aria-label="页码与缩放">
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
          <button type="button" className={zoomBtn} aria-pressed={showBoxes} onClick={() => setShowBoxes((value) => !value)}>显示定位框</button>
          <div className="max-lg:hidden inline-flex items-center h-10 flex-nowrap gap-gutter-xs" aria-label="缩放">
            <button type="button" className={zoomBtn} aria-pressed={!zoomed} onClick={() => setZoom({ mode: "fit", percent: 150 })}>适合页面</button>
            <button type="button" className={zoomBtn} aria-label="缩小" onClick={() => setZoom((currentZoom) => moveZoom(currentZoom, -1))}><Icon name="minus" />-</button>
            <span className="h-10 min-w-14 inline-flex items-center justify-center font-mono text-label-md tabular-nums whitespace-nowrap">{zoomed ? zoom.percent + "%" : "适合"}</span>
            <button type="button" className={zoomBtn} aria-label="放大" onClick={() => setZoom((currentZoom) => moveZoom(currentZoom, 1))}><Icon name="plus" />+</button>
            <button type="button" className={zoomBtn} onClick={() => setZoom({ mode: "fit", percent: 150 })}><Icon name="restore" />还原</button>
          </div>
        </div>
      </header>
      {url && !full ? (
        <button type="button" className="lg:hidden inline-flex items-center justify-center gap-gutter-xs min-h-12 w-full px-gutter-md rounded border border-light-outline-variant bg-light-surface-container-lowest text-light-primary font-label text-label-lg" onClick={() => setFull(true)}>
          <Icon name="photo" />全屏看原图
        </button>
      ) : null}
      {url && full ? (
        <div role="dialog" aria-modal="true" aria-label="全屏看原图" className="lg:hidden fixed inset-0 z-50 flex flex-col gap-gutter-sm bg-light-surface p-gutter-md">
          <div className="flex flex-col gap-gutter-xs min-w-0">
            <div className="flex items-center justify-between gap-gutter-sm min-w-0">
            <button type="button" className="shrink-0 min-h-12 px-gutter-md rounded border border-light-outline-variant bg-light-surface-container-lowest font-label text-label-lg" onClick={() => { setFull(false); setZoom({ mode: "fit", percent: 150 }); }}>关闭</button>
            <div className="min-w-0 flex-1 inline-flex items-center h-10 flex-nowrap gap-gutter-xs overflow-x-auto" aria-label="全屏缩放">
              <button type="button" className={zoomBtn} aria-pressed={!zoomed} onClick={() => setZoom({ mode: "fit", percent: 150 })}>适合页面</button>
              <button type="button" className={zoomBtn} aria-label="缩小" onClick={() => setZoom((currentZoom) => moveZoom(currentZoom, -1))}><Icon name="minus" />-</button>
              <span className="h-10 min-w-14 inline-flex items-center justify-center font-mono text-label-md tabular-nums whitespace-nowrap">{zoomed ? zoom.percent + "%" : "适合"}</span>
              <button type="button" className={zoomBtn} aria-label="放大" onClick={() => setZoom((currentZoom) => moveZoom(currentZoom, 1))}><Icon name="plus" />+</button>
              <button type="button" className={zoomBtn} onClick={() => setZoom({ mode: "fit", percent: 150 })}><Icon name="restore" />还原</button>
            </div>
            </div>
            {pages.length ? (
              <div role="tablist" aria-label="全屏页码" className="inline-flex items-center h-10 min-h-10 max-w-full overflow-x-auto rounded-md bg-light-surface-container-high">
                {pages.map((row) => (
                  <button
                    key={"full-" + row.intake_id}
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
          </div>
          {photoFrame}
        </div>
      ) : photoFrame}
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

function startPan(event, onSelectOrder) {
  if (event.button !== 0) return;
  const frame = event.currentTarget;
  const box = event.target.closest ? event.target.closest("[data-answer-box]") : null;
  const originX = event.clientX;
  const originY = event.clientY;
  const left = frame.scrollLeft;
  const top = frame.scrollTop;
  let moved = false;
  function move(ev) {
    if (Math.hypot(ev.clientX - originX, ev.clientY - originY) > 4) moved = true;
    if (!moved) return;
    frame.scrollLeft = left - (ev.clientX - originX);
    frame.scrollTop = top - (ev.clientY - originY);
  }
  function up() {
    window.removeEventListener("mousemove", move);
    window.removeEventListener("mouseup", up);
    if (!moved && box && onSelectOrder) onSelectOrder(Number(box.getAttribute("data-order-no")));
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
