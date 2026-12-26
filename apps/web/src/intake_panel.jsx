/** Whole-page intake. The server checks the paper, the page, and the teacher again. */

import { useEffect, useRef, useState } from "react";
import { AiPanel } from "./ai_panel.jsx";
import { Icon } from "./icons.jsx";
import { preparePhoto, splitPayload } from "./intake_decode.js";
import { reasonText } from "./error_text.js";
import { requestBadgeRefresh, setIntakeBadge } from "./nav_state.js";
import { formatBeijingTime } from "./time_format.js";
import { btnDangerSolid, btnOutline, btnText, btnTextDanger, field, segOff, segOn } from "./ui_tone.js";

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
          <h1 className="font-headline text-headline-lg">收卷</h1>
          <p className="font-body text-body-md text-light-on-surface-variant tabular-nums">
            还缺 {totals.missing} 份 · 收齐 {totals.complete} 份 · 共 {totals.photos} 张照片
          </p>
        </div>
        <div className="bg-light-surface-container-high p-gutter-xs rounded-md flex gap-gutter-xs self-start" role="group" aria-label="收卷状态">
          <button type="button" className={filter === "missing" ? segOn : segOff} aria-pressed={filter === "missing"} onClick={() => chooseFilter("missing")}>缺页</button>
          <button type="button" className={filter === "ready" ? segOn : segOff} aria-pressed={filter === "ready"} onClick={() => chooseFilter("ready")}>已收齐</button>
          <button type="button" className={filter === "all" ? segOn : segOff} aria-pressed={filter === "all"} onClick={() => chooseFilter("all")}>全部</button>
        </div>
      </header>
      {hasMore ? <p className="font-body text-body-sm text-light-on-surface-variant">以上按已载入的 {papers.length} 份统计，下面可以加载更多。</p> : null}
      {visible.length === 0 ? <EmptyList filter={filter} /> : null}
      <ul className={visible.length ? "list-none p-0 m-0 rounded-lg border border-light-outline-variant bg-light-surface-container-lowest divide-y divide-light-outline-variant overflow-hidden" : "hidden"}>
        {visible.map((paper) => {
          const body = progress[paper.paper_id];
          const counts = pageCounts(paper, body);
          const missing = missingNos(paper, body);
          const missingLabel = missing.length ? "缺第 " + missing.join("、") + " 页" : counts.total > counts.received ? "缺 " + (counts.total - counts.received) + " 页" : "";
          const uploaded = body && Array.isArray(body.pages) ? latestUploaded(body) : formatBeijingTime(paper.latest_uploaded_at);
          const active = paper.paper_id === selectedId;
          return (
            <li key={paper.paper_id}>
              <article className={(active ? "bg-light-primary/10" : "hover:bg-light-surface-container-low") + " flex flex-wrap items-center gap-x-gutter-md gap-y-gutter-xs px-gutter-md py-gutter-sm cursor-pointer lg:flex-row"} aria-current={active ? "true" : undefined} onClick={() => setSelectedId(paper.paper_id)}>
                <button type="button" className="min-w-0 flex-1 basis-48 min-h-11 text-left" onClick={() => setSelectedId(paper.paper_id)}>
                  <span className="block font-title text-title-sm">{numberOf(paper, students)}</span>
                  <span className="block truncate font-body text-body-sm text-light-on-surface-variant">
                    {paper.paper_title || "纸卷"} <span className="font-mono">{shortCode(paper)}</span> · {uploaded || formatBeijingTime(paper.issued_on) || "未记下日期"} · {paper.status || "未记下"}
                  </span>
                </button>
                <span className={missingLabel ? "font-label text-label-lg text-on-warning-container tabular-nums" : "font-label text-label-lg text-success tabular-nums"}>{missingLabel || "已收齐"}{counts.total > 1 ? "（" + counts.received + " / " + counts.total + "）" : ""}</span>
                {counts.received > 0 ? (
                  <a
                    className={btnText}
                    href={"/papers/" + paper.paper_id + "/grade"}
                    onClick={(event) => {
                      event.stopPropagation();
                      if (!onOpen || event.ctrlKey || event.metaKey || event.shiftKey) return;
                      event.preventDefault();
                      onOpen("/papers/" + paper.paper_id + "/grade");
                    }}
                  >去批改</a>
                ) : null}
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
        <div className="flex flex-col gap-gutter-sm">
          <label className="relative inline-flex flex-row items-center justify-center whitespace-nowrap cursor-pointer gap-gutter-xs min-h-14 w-full px-gutter-md rounded bg-light-primary text-light-on-primary font-label text-label-lg">
            <Icon name="camera" />拍照收卷
            <input ref={camera} className="sr-only" type="file" accept="image/*" capture="environment" onChange={take} />
          </label>
          <label className="relative inline-flex flex-row items-center justify-center whitespace-nowrap cursor-pointer gap-gutter-xs min-h-12 w-full px-gutter-md rounded border border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface font-label text-label-lg">
            <Icon name="image" />从相册选图
            <input ref={album} className="sr-only" type="file" accept="image/*" multiple onChange={take} />
          </label>
          <p className="font-body text-body-sm text-light-on-surface-variant">把整页和右上角的二维码都拍进去，系统会自动认出是谁的哪一页。认不出时再手动选。</p>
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
            <h2 className="font-title text-title-md">{numberOf(selected, students)}</h2>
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
            {pageCounts(selected, progress[selected.paper_id]).received === 0 && (progress[selected.paper_id] || selected.received_pages != null) ? (
              <button type="button" className={(armedId === selected.paper_id ? btnDangerSolid : btnTextDanger) + " self-start"} onClick={() => removeEmpty(selected.paper_id)}>
                {armedId === selected.paper_id ? "再点一次确认删除" : "删除这份空卷"}
              </button>
            ) : null}
            {deleteNote ? <p className="text-light-error font-body text-body-md">{deleteNote}</p> : null}
          </div>
        ) : null}
      </aside>
    </section>
  );
}

const EMPTY = {
  missing: "没有缺页的卷，都收齐了。",
  ready: "还没有收齐的卷。拍照后会出现在这里。",
  all: "还没有纸卷。先到「题库与组卷」出一份。",
};

function EmptyList({ filter }) {
  return <p className="rounded-lg border border-light-outline-variant bg-light-surface-container-lowest p-gutter-lg font-body text-body-md text-light-on-surface-variant">{EMPTY[filter] || EMPTY.all}</p>;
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
