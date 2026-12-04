/** Whole-page intake. The server checks the paper, the page, and the teacher again. */

import { useEffect, useRef, useState } from "react";
import { AiPanel } from "./ai_panel.jsx";
import { Icon } from "./icons.jsx";
import { preparePhoto, splitPayload } from "./intake_decode.js";

export function IntakePanel({ papers, call, initialShots, onPapersChanged, students }) {
  const [shots, setShots] = useState(initialShots || []);
  const [progress, setProgress] = useState({});
  const [tick, setTick] = useState(0);
  const [showRest, setShowRest] = useState(false);
  const [armedId, setArmedId] = useState("");
  const [deleteNote, setDeleteNote] = useState("");
  const busy = useRef(new Set());
  const camera = useRef(null);
  const album = useRef(null);

  useEffect(() => {
    let stop = false;
    if (!papers.length) {
      setProgress({});
      return undefined;
    }
    Promise.all(
      papers.map((paper) =>
        call("/api/practice/papers/" + paper.paper_id + "/intake")
          .then((body) => [paper.paper_id, body])
          .catch(() => [paper.paper_id, null]),
      ),
    ).then((rows) => {
      if (!stop) setProgress(Object.fromEntries(rows));
    });
    return () => {
      stop = true;
    };
  }, [papers, call, tick]);

  useEffect(() => {
    for (const shot of shots) {
      if (shot.phase !== "ready" || busy.current.has(shot.id)) continue;
      const paper = papers.find((row) => row.paper_id === shot.paperId);
      if (!paper) {
        patch(setShots, shot.id, { phase: "missing" });
        continue;
      }
      send(shot, paper.paper_id, shot.pageNo, "qr", false);
    }
  }, [shots, papers]);

  function send(shot, paperId, pageNo, locatedBy, replace) {
    if (!shot.blob) return;
    busy.current.add(shot.id);
    patch(setShots, shot.id, { phase: "sending", holdPaper: paperId, holdPage: pageNo, holdBy: locatedBy });
    const query = "?located_by=" + locatedBy + (replace ? "&replace=true" : "");
    const headers = { "Content-Type": "image/jpeg", Accept: "application/json" };
    if (locatedBy === "qr" && shot.payload) headers["X-K12-Qr"] = shot.payload;
    call("/api/practice/papers/" + paperId + "/pages/" + pageNo + "/intake" + query, {
      method: "PUT",
      body: shot.blob,
      headers,
    })
      .then(() => {
        busy.current.delete(shot.id);
        patch(setShots, shot.id, { phase: "done", note: "已收" });
        setTick((value) => value + 1);
      })
      .catch((reason) => {
        busy.current.delete(shot.id);
        if (reason && reason.code === "page_already_received") {
          patch(setShots, shot.id, {
            phase: "ask-replace",
            note: "替换吗",
            holdPaper: paperId,
            holdPage: pageNo,
            holdBy: locatedBy,
          });
          return;
        }
        patch(setShots, shot.id, { phase: "failed", note: (reason && reason.code) || "上传失败" });
      });
  }

  async function take(event) {
    const files = Array.from(event.target.files || []);
    event.target.value = "";
    for (const file of files) {
      const prepared = await preparePhoto(file);
      const parsed = splitPayload(prepared.payload);
      const shot = {
        id: "shot-" + Date.now() + "-" + file.name,
        thumb: prepared.thumb,
        blob: prepared.blob,
        payload: prepared.payload,
        paperId: parsed ? parsed.paperId : "",
        pageNo: parsed ? parsed.page : 0,
        manualPaperId: "",
        phase: parsed ? "ready" : "unread",
        note: "",
      };
      setShots((rows) => [...rows, shot]);
    }
  }

  function assignPaper(shot, paperId) {
    patch(setShots, shot.id, { manualPaperId: paperId });
  }

  function removeEmpty(paperId) {
    if (armedId !== paperId) {
      setArmedId(paperId);
      setDeleteNote("");
      return;
    }
    call("/api/practice/papers/" + paperId, { method: "DELETE" })
      .then(() => {
        setArmedId("");
        setDeleteNote("");
        if (onPapersChanged) onPapersChanged();
      })
      .catch((reason) => {
        setArmedId("");
        setDeleteNote(reason && reason.code === "paper_in_use" ? "已收卷或已有批改记录的卷不能删除" : "删除失败");
      });
  }

  function assignPage(shot, pageNo) {
    const page = Number(pageNo);
    if (!shot.manualPaperId || !page) return;
    patch(setShots, shot.id, { pageNo: page, phase: "picked" });
    send({ ...shot, blob: shot.blob, payload: "" }, shot.manualPaperId, page, "manual", false);
  }

  const totals = intakeStats(papers, progress);
  return (
    <section className="intake">
      <h2>收卷</h2>
      <ul className="stat-grid">
        <li><span>已发放</span><strong className="nums">{totals.issued}</strong></li>
        <li><span>已收齐</span><strong className="nums">{totals.complete}</strong></li>
        <li><span>缺页待补传</span><strong className="nums">{totals.missing}</strong></li>
        <li><span>已收照片数</span><strong className="nums">{totals.photos}</strong></li>
      </ul>
      <p className="note">拍照或从相册选。读不出二维码时，从自己出过的卷里选一页。</p>
      <div className="intake-capture">
        <label className="intake-file">
          <Icon name="camera" />
          拍照
          <input ref={camera} type="file" accept="image/*" capture="environment" onChange={take} />
        </label>
        <label className="intake-file secondary">
          <Icon name="image" />
          从相册选
          <input ref={album} type="file" accept="image/*" multiple onChange={take} />
        </label>
      </div>
      <ul>
        {shots.map((shot) => (
          <li key={shot.id}>
            {shot.thumb ? <img src={shot.thumb} alt="" /> : null}
            <p>{caption(shot, papers, students)}</p>
            {shot.phase === "unread" && (
              <>
                <label>
                  选择卷
                  <select
                    aria-label="选择卷"
                    value={shot.manualPaperId || ""}
                    onChange={(event) => assignPaper(shot, event.target.value)}
                  >
                    <option value="">选择卷</option>
                    {groups(papers).map(([day, rows]) => (
                      <optgroup key={day} label={day}>
                        {rows.map((paper) => (
                          <option key={paper.paper_id} value={paper.paper_id}>
                            {numberOf(paper, students)} · {day}
                          </option>
                        ))}
                      </optgroup>
                    ))}
                  </select>
                </label>
                <label>
                  选择页
                  <select
                    aria-label="选择页"
                    value=""
                    onChange={(event) => assignPage(shot, event.target.value)}
                  >
                    <option value="">选择页</option>
                    {pageOptions(papers, shot.manualPaperId).map((page) => (
                      <option key={page} value={page}>
                        第 {page} 页
                      </option>
                    ))}
                  </select>
                </label>
              </>
            )}
            {shot.note ? <p>{shot.note}</p> : null}
            {shot.phase === "ask-replace" && (
              <button
                type="button"
                onClick={() => send(shot, shot.holdPaper, shot.holdPage, shot.holdBy, true)}
              >
                替换
              </button>
            )}
          </li>
        ))}
      </ul>
      {papers.length > 0 && (
        <>
          <h3>缺页</h3>
          <label className="intake-filter">
            <input type="checkbox" checked={showRest} onChange={(event) => setShowRest(event.target.checked)} />
            显示未发放/已收齐的卷
          </label>
          {deleteNote ? <p className="error">{deleteNote}</p> : null}
          <ul>
            {papers.filter((paper) => listed(paper, progress[paper.paper_id], showRest)).map((paper) => {
              const body = progress[paper.paper_id];
              const counts = pageCounts(paper, body);
              const missing = body ? body.pages.filter((page) => !page.received).map((page) => page.page_no) : [];
              return (
                <li key={paper.paper_id} className="intake-card">
                  <div className="intake-copy">
                    <p className="intake-line">
                      <span>{numberOf(paper, students)}</span>
                      <span className="code">{shortCode(paper)}</span>
                      <span className="pill warn">{paper.status || "未记下"}</span>
                    </p>
                    <p className="intake-line note">
                      <span>{paper.issued_on || "未记下日期"}</span>
                      <span className="nums">已收 {counts.received} / {counts.total} 页</span>
                      {missing.length ? <span className="hint">缺第 {missing.join("、")} 页</span> : null}
                    </p>
                  </div>
                  <div className="card-actions">
                    <a className="btn-secondary" href={"/papers/" + paper.paper_id + "/grade"}>批改</a>
                    {body && counts.received === 0 && (
                      <button type="button" className={armedId === paper.paper_id ? "intake-delete armed" : "intake-delete"} onClick={() => removeEmpty(paper.paper_id)}>
                        {armedId === paper.paper_id ? "再点一次确认删除" : "删除废卷"}
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
          <h3>已收</h3>
          <ul>
            {receivedCards(papers, progress).map(({ paper, page }) => (
              <li key={page.intake_id} className="intake-card intake-card-received">
                <div className="intake-top">
                  <p className="intake-line">
                    <span>{numberOf(paper, students)}</span>
                    <span className="code">{shortCode(paper)}</span>
                    <span>第 {page.page_no} 页</span>
                    <span className="nums">{formatUploaded(page.uploaded_at)}</span>
                    <span className="pill ok">已收</span>
                  </p>
                  <a className="intake-grade" href={"/papers/" + paper.paper_id + "/grade"}>
                    去批改与确认
                  </a>
                </div>
                <AiPanel intakeId={page.intake_id} call={call} />
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function caption(shot, papers, students) {
  if (!shot.payload) return "未识别";
  const paper = papers.find((row) => row.paper_id === shot.paperId);
  if (!paper) return "读到码，但不在你出过的卷里";
  return numberOf(paper, students) + "，第 " + shot.pageNo + " / " + paper.page_count + " 页";
}

function numberOf(paper, students) {
  const base = paper.printed_external_id ? "学号 " + paper.printed_external_id : "学号未记下";
  const row = (students || []).find((item) => item && item.student_id === paper.student_id);
  const name = String((row && row.name) || "").trim();
  if (!name) return base;
  return base + " · " + name;
}

function intakeStats(papers, progress) {
  let issued = 0;
  let complete = 0;
  let missing = 0;
  let photos = 0;
  for (const paper of papers) {
    if (paper.status === "已发放") issued += 1;
    const body = progress[paper.paper_id];
    const counts = pageCounts(paper, body);
    if (counts.total > 0 && counts.received >= counts.total) complete += 1;
    const open = counts.total > 0 && counts.received < counts.total && (paper.status === "已发放" || counts.received > 0);
    if (open) missing += 1;
    if (body && Array.isArray(body.pages)) photos += body.pages.filter((page) => page.received).length;
  }
  return { issued, complete, missing, photos };
}

export function formatUploaded(iso) {
  const date = new Date(iso || "");
  if (Number.isNaN(date.getTime())) return "";
  const pad = (value) => String(value).padStart(2, "0");
  return date.getFullYear() + "-" + pad(date.getMonth() + 1) + "-" + pad(date.getDate()) + " " + pad(date.getHours()) + ":" + pad(date.getMinutes());
}

function shortCode(paper) {
  return "#" + String(paper.paper_id || "").slice(0, 8);
}

function pageCounts(paper, body) {
  const received = body ? body.pages.filter((page) => page.received).length : 0;
  const total = body ? body.page_count : paper.page_count;
  return { received, total };
}

function listed(paper, body, showRest) {
  if (showRest) return true;
  const counts = pageCounts(paper, body);
  const partial = counts.total > 0 && counts.received > 0 && counts.received < counts.total;
  const issuedOpen = paper.status === "已发放" && counts.received < counts.total;
  return partial || issuedOpen;
}

function receivedCards(papers, progress) {
  const cards = [];
  for (const paper of papers) {
    const body = progress[paper.paper_id];
    if (!body) continue;
    for (const page of body.pages) {
      if (page.received && page.intake_id) cards.push({ paper, page });
    }
  }
  cards.sort((left, right) => String(right.page.uploaded_at || "").localeCompare(String(left.page.uploaded_at || "")));
  return cards;
}

function groups(papers) {
  const map = new Map();
  for (const paper of papers) {
    const day = paper.issued_on || "未记下日期";
    const rows = map.get(day) || [];
    rows.push(paper);
    map.set(day, rows);
  }
  return Array.from(map.entries());
}

function pageOptions(papers, paperId) {
  const paper = papers.find((row) => row.paper_id === paperId);
  const count = paper && paper.page_count ? paper.page_count : 0;
  return Array.from({ length: count }, (_, index) => index + 1);
}

function patch(setShots, id, fields) {
  setShots((rows) => rows.map((row) => (row.id === id ? { ...row, ...fields } : row)));
}
