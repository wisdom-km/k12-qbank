/** Whole-page intake. The server checks the paper, the page, and the teacher again. */

import { useEffect, useRef, useState } from "react";
import { AiPanel } from "./ai_panel.jsx";
import { Icon } from "./icons.jsx";
import { preparePhoto, splitPayload } from "./intake_decode.js";
import { reasonText } from "./error_text.js";
import { requestBadgeRefresh, setIntakeBadge } from "./nav_state.js";
import { formatBeijingTime } from "./time_format.js";
import { btnDangerOutline, btnDangerSolid, btnOutline, btnPrimary, field, segOff, segOn } from "./ui_tone.js";

export function IntakePanel({ papers, call, initialShots, onPapersChanged, students, serverFilter = false, filter: filterProp = "missing", onFilter = null, hasMore = false, onMore = null, badgeCount = null, onOpen = null }) {
  const [shots, setShots] = useState(initialShots || []);
  const [progress, setProgress] = useState({});
  const [tick, setTick] = useState(0);
  const [localFilter, setLocalFilter] = useState("missing");
  const filter = onFilter ? filterProp : localFilter;
  const [selectedId, setSelectedId] = useState("");
  const [armedId, setArmedId] = useState("");
  const [deleteNote, setDeleteNote] = useState("");
  const busy = useRef(new Set());
  const listTimer = useRef(0);
  const papersChanged = useRef(onPapersChanged);
  papersChanged.current = onPapersChanged;
  const camera = useRef(null);
  const album = useRef(null);

  useEffect(() => {
    if (!selectedId) return undefined;
    let stop = false;
    call("/api/practice/papers/" + selectedId + "/intake")
      .then((body) => {
        if (!stop) setProgress((prev) => ({ ...prev, [selectedId]: body }));
      })
      .catch(() => {
        if (!stop) setProgress((prev) => ({ ...prev, [selectedId]: null }));
      });
    return () => {
      stop = true;
    };
  }, [selectedId, call, tick]);

  useEffect(() => {
    for (const shot of shots) {
      if (shot.phase !== "ready" || busy.current.has(shot.id)) continue;
      send(shot, shot.paperId, shot.pageNo, "qr", false);
    }
  }, [shots]);

  useEffect(() => () => window.clearTimeout(listTimer.current), []);

  /** One reload after a burst of photos, not one per photo. */
  function listLater() {
    requestBadgeRefresh();
    window.clearTimeout(listTimer.current);
    listTimer.current = window.setTimeout(() => {
      if (busy.current.size === 0 && papersChanged.current) papersChanged.current();
    }, 1500);
  }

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
      .then((body) => {
        busy.current.delete(shot.id);
        patch(setShots, shot.id, {
          phase: "done",
          note: body && body.duplicate ? "这张照片已收过，未重复入库" : "已收",
        });
        setTick((value) => value + 1);
        listLater();
      })
      .catch((reason) => {
        busy.current.delete(shot.id);
        if (locatedBy === "qr" && reason && (reason.status === 404 || reason.status === 403)) {
          patch(setShots, shot.id, { phase: "missing", note: "" });
          return;
        }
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
        if (reason && reason.code === "intake_ownership_conflict") {
          patch(setShots, shot.id, { phase: "failed", note: "这张照片已归属其他试卷或页面，请核对归属" });
          return;
        }
        patch(setShots, shot.id, { phase: "failed", note: reasonText(reason, "上传失败") });
      });
  }

  async function take(event) {
    const files = Array.from(event.target.files || []);
    event.target.value = "";
    for (const file of files) {
      let prepared;
      try {
        prepared = await preparePhoto(file);
      } catch {
        setShots((rows) => [...rows, { id: shotId(file), thumb: "", blob: null, payload: "", paperId: "", pageNo: 0, manualPaperId: "", phase: "broken", note: file.name + " 打不开，请换成 JPG 或 PNG，或重新拍一张" }]);
        continue;
      }
      const parsed = splitPayload(prepared.payload);
      const shot = {
        id: shotId(file),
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

  function chooseFilter(next) {
    if (onFilter) onFilter(next);
    else setLocalFilter(next);
  }

  const totals = intakeStats(papers, progress);
  const visible = serverFilter ? papers : papers.filter((paper) => matchesFilter(paper, progress[paper.paper_id], filter));
  useEffect(() => {
    if (!visible.length) return;
    if (!visible.some((paper) => paper.paper_id === selectedId)) setSelectedId(visible[0].paper_id);
  }, [papers, progress, filter, selectedId]);
  useEffect(() => {
    if (typeof badgeCount === "number") setIntakeBadge(badgeCount);
    else if (!serverFilter) setIntakeBadge(totals.missing);
  }, [badgeCount, serverFilter, totals.missing]);
  const selected = papers.find((paper) => paper.paper_id === selectedId) || null;
  const selectedPages = slotsOf(selected, selected ? progress[selected.paper_id] : null);
  const selectedReceived = receivedCards(selected ? [selected] : [], progress);
  return (
    <section className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_380px] min-h-screen">
      <div className="order-2 lg:order-1 min-w-0 p-gutter-lg flex flex-col gap-gutter-md">
      <header className="flex flex-col gap-gutter-sm lg:flex-row lg:items-end lg:justify-between">
        <div>
          <h1 className="font-headline text-headline-lg">收卷与缺页追踪</h1>
          <p className="font-body text-body-md text-light-on-surface-variant">点一张纸卷，在右侧补传缺页或查看识别建议。</p>
        </div>
        <div className="bg-light-surface-container p-gutter-xs rounded-md flex flex-wrap gap-gutter-xs" role="group" aria-label="收卷状态">
          <button type="button" className={filter === "all" ? segOn : segOff} aria-pressed={filter === "all"} onClick={() => chooseFilter("all")}>全部</button>
          <button type="button" className={filter === "missing" ? segOn : segOff} aria-pressed={filter === "missing"} onClick={() => chooseFilter("missing")}>缺页待补传</button>
          <button type="button" className={filter === "ready" ? segOn : segOff} aria-pressed={filter === "ready"} onClick={() => chooseFilter("ready")}>已收齐待批改</button>
        </div>
      </header>
      <ul className="grid grid-cols-2 md:grid-cols-4 gap-gutter-sm list-none p-0 m-0">
        <li className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-xs"><span className="font-label text-label-md text-light-on-surface-variant">已发放</span><strong className="font-headline text-headline-lg tabular-nums text-light-on-surface">{totals.issued}</strong></li>
        <li className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-xs"><span className="font-label text-label-md text-light-on-surface-variant">已收齐</span><strong className="font-headline text-headline-lg tabular-nums text-success">{totals.complete}</strong></li>
        <li className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-xs"><span className="font-label text-label-md text-light-on-surface-variant">缺页待补传</span><strong className="font-headline text-headline-lg tabular-nums text-light-error">{totals.missing}</strong></li>
        <li className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-xs"><span className="font-label text-label-md text-light-on-surface-variant">已收照片数</span><strong className="font-headline text-headline-lg tabular-nums text-light-primary">{totals.photos}</strong></li>
      </ul>
      {hasMore ? <p className="font-body text-body-sm text-light-on-surface-variant">以上按已载入的 {papers.length} 份统计，下面可以加载更多。</p> : null}
      {deleteNote ? <p className="text-light-error font-body text-body-md">{deleteNote}</p> : null}
      <ul className="flex flex-col gap-gutter-sm list-none p-0 m-0">
        {visible.map((paper) => {
          const body = progress[paper.paper_id];
          const counts = pageCounts(paper, body);
          const missing = missingNos(paper, body);
          const missingLabel = missing.length ? "缺第 " + missing.join("、") + " 页" : counts.total > counts.received ? "缺 " + (counts.total - counts.received) + " 页" : "";
          const uploaded = body && Array.isArray(body.pages) ? latestUploaded(body) : formatBeijingTime(paper.latest_uploaded_at);
          const canDelete = (body || paper.received_pages != null) && counts.received === 0;
          const active = paper.paper_id === selectedId;
          return (
            <li key={paper.paper_id}>
              <article className={active ? "bg-light-surface-container-lowest border-2 border-light-primary rounded-lg p-gutter-md flex flex-col lg:flex-row lg:items-center lg:justify-between gap-gutter-sm" : "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col lg:flex-row lg:items-center lg:justify-between gap-gutter-sm"} onClick={() => setSelectedId(paper.paper_id)}>
                <div className="min-w-0 flex flex-col gap-gutter-xs">
                  <p className="font-body text-body-md">{paper.paper_title || "纸卷"}</p>
                  <p className="flex flex-col items-start gap-gutter-xs lg:flex-row lg:flex-wrap lg:items-center lg:gap-gutter-sm">
                    <span className="font-title text-title-md">{numberOf(paper, students)}</span>
                    <span className="font-mono text-mono-sm text-light-on-surface-variant">{shortCode(paper)}</span>
                    <span className="inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-warning-container text-on-warning-container font-label text-label-sm">{counts.received} / {counts.total} 页</span>
                  </p>
                  <p className="flex flex-col items-start gap-gutter-xs lg:flex-row lg:flex-wrap lg:items-center lg:gap-gutter-sm font-body text-body-md text-light-on-surface-variant">
                    <span>{uploaded || formatBeijingTime(paper.issued_on) || "未记下日期"}</span>
                    <span>{paper.status || "未记下"}</span>
                    {missingLabel ? <span>{missingLabel}</span> : null}
                  </p>
                </div>
                <div className="flex flex-col lg:flex-row lg:items-center lg:justify-end gap-gutter-sm w-full lg:w-auto">
                  <a
                    className={(counts.received > 0 ? btnPrimary : btnOutline) + " max-lg:min-h-12 max-lg:w-full"}
                    href={"/papers/" + paper.paper_id + "/grade"}
                    onClick={(event) => {
                      event.stopPropagation();
                      if (!onOpen || event.ctrlKey || event.metaKey || event.shiftKey) return;
                      event.preventDefault();
                      onOpen("/papers/" + paper.paper_id + "/grade");
                    }}
                  >去批改</a>
                  {canDelete && (
                    <button type="button" className={(armedId === paper.paper_id ? btnDangerSolid : btnDangerOutline) + " max-lg:min-h-12 max-lg:w-full"} onClick={(event) => { event.stopPropagation(); removeEmpty(paper.paper_id); }}>
                      {armedId === paper.paper_id ? "再点一次确认删除" : "删除废卷"}
                    </button>
                  )}
                </div>
              </article>
            </li>
          );
        })}
      </ul>
      {hasMore && onMore ? (
        <button type="button" className={btnOutline} onClick={onMore}>加载更多</button>
      ) : null}
      </div>
      <aside className="order-1 lg:order-2 lg:sticky lg:top-0 lg:max-h-screen lg:overflow-y-auto bg-light-surface-container-low lg:border-l border-light-outline-variant p-gutter-lg flex flex-col gap-gutter-md">
        <p className="font-title text-title-md">拍照收卷</p>
        <p className="font-body text-body-md text-light-on-surface-variant"><Icon name="qr" />对准纸卷右上角二维码拍照。读不出二维码时，从自己出过的卷里选一页。</p>
        <div className="border-2 border-dashed border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-sm bg-light-surface-container-lowest">
          <label className="relative inline-flex flex-row items-center justify-center whitespace-nowrap cursor-pointer gap-gutter-xs min-h-14 w-full px-gutter-md rounded bg-light-primary text-light-on-primary font-label text-label-lg">
            <Icon name="camera" />拍照收卷
            <input ref={camera} className="sr-only" type="file" accept="image/*" capture="environment" onChange={take} />
          </label>
          <label className="relative inline-flex flex-row items-center justify-center whitespace-nowrap cursor-pointer gap-gutter-xs min-h-14 w-full px-gutter-md rounded border border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface font-label text-label-lg">
            <Icon name="image" />从相册选图
            <input ref={album} className="sr-only" type="file" accept="image/*" multiple onChange={take} />
          </label>
        </div>
        <ul className="flex flex-col gap-gutter-sm list-none p-0 m-0">
          {shots.map((shot) => (
            <li key={shot.id}>
              {shot.thumb ? <img src={shot.thumb} alt="" /> : null}
              <p>{caption(shot, papers, students)}</p>
              {["unread", "missing", "failed"].includes(shot.phase) && (
                <>
                  <label>
                    选择卷
                    <select className={field} aria-label="选择卷" value={shot.manualPaperId || ""} onChange={(event) => assignPaper(shot, event.target.value)}>
                      <option value="">选择卷</option>
                      {groups(papers).map(([day, rows]) => (
                        <optgroup key={day} label={formatBeijingTime(day) || day}>
                          {rows.map((paper) => (
                            <option key={paper.paper_id} value={paper.paper_id}>{numberOf(paper, students)} · {formatBeijingTime(day) || day}</option>
                          ))}
                        </optgroup>
                      ))}
                    </select>
                  </label>
                  <label>
                    选择页
                    <select className={field} aria-label="选择页" value="" onChange={(event) => assignPage(shot, event.target.value)}>
                      <option value="">选择页</option>
                      {pageOptions(papers, shot.manualPaperId).map((page) => (
                        <option key={page} value={page}>第 {page} 页</option>
                      ))}
                    </select>
                  </label>
                </>
              )}
              {shot.note ? <p className={shot.phase === "failed" || shot.phase === "broken" ? "text-light-error" : undefined}>{shot.note}</p> : null}
              {shot.phase === "failed" && shot.holdPaper ? (
                <button type="button" className={btnOutline} onClick={() => send(shot, shot.holdPaper, shot.holdPage, shot.holdBy, false)}>重试上传</button>
              ) : null}
              {shot.phase === "ask-replace" && (
                <button type="button" className={btnOutline} onClick={() => send(shot, shot.holdPaper, shot.holdPage, shot.holdBy, true)}>替换</button>
              )}
            </li>
          ))}
        </ul>
        {selected ? (
          <div className="flex flex-col gap-gutter-sm">
            <p className="font-label text-label-md text-light-on-surface-variant">页码接收状态</p>
            <ul className="flex flex-col gap-gutter-xs list-none p-0 m-0">
              {selectedPages.map((page) => (
                <li key={page.page_no} className="flex items-center justify-between gap-gutter-sm font-body text-body-md">
                  <span>第 {page.page_no} 页</span>
                  <span className={page.received ? "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-success-container text-on-success-container font-label text-label-sm" : "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-warning-container text-on-warning-container font-label text-label-sm"}>{page.received ? "已收" : "缺页"}</span>
                </li>
              ))}
            </ul>
            {selectedReceived.map(({ page }) => (
              <article key={page.intake_id} className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-sm">
                <p className="flex flex-wrap items-center gap-gutter-sm">
                  <span>第 {page.page_no} 页</span>
                  <span className="tabular-nums">{formatUploaded(page.uploaded_at)}</span>
                  <span className="inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-success-container text-on-success-container font-label text-label-sm">已收</span>
                </p>
                <div className="bg-light-surface-container-low rounded-md p-gutter-sm">
                  <AiPanel intakeId={page.intake_id} call={call} paperId={selected.paper_id} pageNo={page.page_no} />
                </div>
              </article>
            ))}
          </div>
        ) : (
          <p className="font-body text-body-md text-light-on-surface-variant">还没有选中的纸卷。</p>
        )}
      </aside>
    </section>
  );
}

let shotCount = 0;

function shotId(file) {
  shotCount += 1;
  return "shot-" + Date.now() + "-" + shotCount + "-" + file.name;
}

function caption(shot, papers, students) {
  if (!shot.payload) return "未识别";
  const paper = papers.find((row) => row.paper_id === shot.paperId);
  if (!paper && shot.phase === "missing") return "读到码，但不在你出过的卷里";
  if (!paper) return "#" + String(shot.paperId || "").slice(0, 8) + "，第 " + shot.pageNo + " 页";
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
    if (body && Array.isArray(body.pages)) photos += body.pages.filter((page) => page && page.received).length;
    else photos += counts.received;
  }
  return { issued, complete, missing, photos };
}

export function formatUploaded(iso) {
  const date = new Date(iso || "");
  if (Number.isNaN(date.getTime())) return "";
  const pad = (value) => String(value).padStart(2, "0");
  return date.getFullYear() + "-" + pad(date.getMonth() + 1) + "-" + pad(date.getDate()) + " " + pad(date.getHours()) + ":" + pad(date.getMinutes());
}

function latestUploaded(body) {
  const pages = body && Array.isArray(body.pages) ? body.pages : [];
  let latest = "";
  for (const page of pages) {
    const stamp = page && page.uploaded_at ? String(page.uploaded_at) : "";
    if (stamp > latest) latest = stamp;
  }
  return formatBeijingTime(latest);
}

function shortCode(paper) {
  return "#" + String(paper.paper_id || "").slice(0, 8);
}

function missingNos(paper, body) {
  if (body && Array.isArray(body.pages)) {
    return body.pages.filter((page) => page && !page.received).map((page) => page.page_no);
  }
  if (Array.isArray(paper && paper.missing_page_nos)) return paper.missing_page_nos;
  return [];
}

function pageCounts(paper, body) {
  if (body && Array.isArray(body.pages)) {
    const received = body.pages.filter((page) => page && page.received).length;
    const total = body.page_count != null ? Number(body.page_count) : Number(paper && paper.page_count) || 0;
    return { received, total };
  }
  return {
    received: Number(paper && paper.received_pages) || 0,
    total: Number(paper && paper.page_count) || 0,
  };
}

function listed(paper, body, showRest) {
  if (showRest) return true;
  const counts = pageCounts(paper, body);
  const partial = counts.total > 0 && counts.received > 0 && counts.received < counts.total;
  const issuedOpen = paper.status === "已发放" && counts.received < counts.total;
  return partial || issuedOpen;
}

function matchesFilter(paper, body, filter) {
  if (filter === "all") return true;
  if (filter === "ready") {
    const counts = pageCounts(paper, body);
    return paper.status === "已发放" && counts.total > 0 && counts.received >= counts.total;
  }
  return listed(paper, body, false);
}

function slotsOf(paper, body) {
  if (!paper) return [];
  if (body && Array.isArray(body.pages) && body.pages.length) return body.pages;
  const count = paper.page_count ? Number(paper.page_count) : 0;
  return Array.from({ length: count }, (_, index) => ({ page_no: index + 1, received: false }));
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
