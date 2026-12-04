/** Left column of the grading desk. A missing photo never blocks the teacher. */

import { useEffect, useState } from "react";

export function GradePhotos({ paperId, call }) {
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

  return (
    <aside className="grade-photos" aria-label="收卷原图">
      <h2>收卷原图</h2>
      {pages.length > 1 ? (
        <div className="page-switch">
          {pages.map((row) => (
            <button
              key={row.intake_id}
              type="button"
              aria-pressed={row.intake_id === current}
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
      {url ? (
        <button
          type="button"
          className={zoom ? "photo-frame zoom" : "photo-frame"}
          aria-pressed={zoom}
          aria-label={zoom ? "还原原图" : "放大原图"}
          onClick={() => setZoom((value) => !value)}
        >
          <img src={url} alt={page ? "收卷原图 第 " + page.page_no + " 页" : "收卷原图"} />
        </button>
      ) : (
        <p className="note">{note || "这张卷还没有收卷照片，可以先手评。"}</p>
      )}
    </aside>
  );
}
