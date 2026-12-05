/** Left column of the grading desk. A missing photo never blocks the teacher. */

import { useEffect, useState } from "react";
const pageTabOn = "h-10 min-h-10 px-gutter-sm inline-flex items-center justify-center rounded bg-light-surface-container-lowest text-light-primary font-label text-label-md";
const pageTabOff = "h-10 min-h-10 px-gutter-sm inline-flex items-center justify-center rounded text-light-on-surface-variant font-label text-label-md";

export function GradePhotos({ paperId, call, identity = "", papers = [], onSwitch }) {
  const [pages, setPages] = useState([]);
  const [current, setCurrent] = useState("");
  const [url, setUrl] = useState("");
  const [zoom, setZoom] = useState(false);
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

  const page = pages.find((row) => row.intake_id === current);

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
        <div className="flex items-center gap-gutter-sm">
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
                    setZoom(false);
                    setCurrent(row.intake_id);
                  }}
                >
                  第 {row.page_no} 页
                </button>
              ))}
            </div>
          ) : null}
          <button type="button" aria-label={zoom ? "还原原图" : "放大原图"} className="px-gutter-md h-10 min-h-10 inline-flex items-center justify-center gap-gutter-xs whitespace-nowrap rounded bg-light-surface-container-lowest border border-light-outline-variant text-light-on-surface" onClick={() => setZoom((value) => !value)}>
            {zoom ? "还原" : "放大"}
          </button>
        </div>
      </header>
      {url ? (
        <button
          type="button"
          className={zoom ? "w-full rounded-lg bg-light-surface-container-lowest border border-light-outline-variant p-gutter-md overflow-auto max-h-[80vh] flex items-start justify-start" : "w-full rounded-lg bg-light-surface-container-lowest border border-light-outline-variant p-gutter-md overflow-hidden flex items-center justify-center"}
          aria-pressed={zoom}
          onClick={() => setZoom((value) => !value)}
        >
          <img className={zoom ? "w-auto h-auto max-w-none block" : "max-w-full max-h-[75vh] w-auto h-auto object-contain block"} src={url} alt={page ? "收卷原图 第 " + page.page_no + " 页" : "收卷原图"} />
        </button>
      ) : (
        <p className="font-body text-body-md text-light-on-surface-variant">{note || "这张卷还没有收卷照片，可以先手评。"}</p>
      )}
    </section>
  );
}

function paperSwitchLabel(row) {
  const who = row.printed_external_id || row.student_id || "";
  const title = row.paper_title || "纸卷";
  const short = "#" + String(row.paper_id || "").slice(0, 8);
  return who + " · " + title + "（" + short + "）";
}
