/** Opens the newest collected paper. An empty desk points back to intake or compose. */

import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { GradePage } from "./grade_page.jsx";
import { btnOutline, btnPrimary } from "./ui_tone.js";

const PAGE = 30;

export function GradingHub({ call }) {
  const [papers, setPapers] = useState(null);
  const [params, setParams] = useSearchParams();
  const [first, setFirst] = useState("");
  const active = params.get("paper") || first;
  const [note, setNote] = useState("");
  const [hasMore, setHasMore] = useState(false);
  const [offset, setOffset] = useState(0);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let stop = false;
    call("/api/practice/papers?limit=" + PAGE + "&offset=0")
      .then((body) => {
        if (stop) return;
        const list = sortPapers(body && Array.isArray(body.papers) ? body.papers : []);
        setPapers(list);
        setFirst(list[0] ? list[0].paper_id : "");
        setHasMore(Boolean(body && body.has_more));
        setOffset(list.length);
        const waiting = body && body.nav_badges ? Number(body.nav_badges.grading_ready_papers) || 0 : 0;
        if (waiting > list.filter(unfinished).length) return pullWaiting(list);
        return undefined;
      })
      .catch((reason) => {
        if (!stop) setNote(reason && reason.message ? String(reason.message) : "纸卷列表没有载入");
      });
    /** An older sheet can still be waiting below the newest thirty. */
    function pullWaiting(list) {
      return call("/api/practice/papers?limit=" + PAGE + "&offset=0&intake_filter=to_grade").then((body) => {
        if (stop) return;
        const merged = mergePapers(list, body && Array.isArray(body.papers) ? body.papers : []);
        setPapers(merged);
        if (!list.some(unfinished) && merged[0]) setFirst(merged[0].paper_id);
      });
    }
    return () => {
      stop = true;
    };
  }, [call, tick]);

  function more() {
    call("/api/practice/papers?limit=" + PAGE + "&offset=" + offset)
      .then((body) => {
        const extra = body && Array.isArray(body.papers) ? body.papers : [];
        setNote("");
        setPapers((prev) => mergePapers(prev || [], extra));
        setHasMore(Boolean(body && body.has_more));
        setOffset((value) => value + extra.length);
      })
      .catch((reason) => {
        setNote(reason && reason.message ? String(reason.message) : "纸卷列表没有载入");
      });
  }

  if (note && !papers) {
    return (
      <main className="p-gutter-lg flex flex-col items-start gap-gutter-md">
        <p role="alert" className="font-body text-body-md text-light-error">{note}</p>
        <button type="button" className={btnOutline} onClick={() => { setNote(""); setTick((value) => value + 1); }}>重试</button>
      </main>
    );
  }
  if (!papers) return <p className="p-gutter-lg note">正在载入待批改纸卷</p>;
  if (!active) {
    return (
      <main className="p-gutter-lg flex flex-col gap-gutter-md bg-light-surface">
        <h1 className="font-headline text-headline-lg">AI 批改台</h1>
        <p className="font-body text-body-md text-light-on-surface-variant">还没有可批改的纸卷。可以先去收卷，或先到题库出一份卷。</p>
        <div className="flex flex-wrap items-center gap-gutter-sm">
          <Link to="/intake" className={btnPrimary}>去收卷与缺页</Link>
          <Link to="/" className={btnOutline}>去题库与组卷</Link>
        </div>
      </main>
    );
  }
  return (
    <>
      {note ? <p role="alert" className="px-gutter-lg pt-gutter-md font-body text-body-md text-light-error">{note}</p> : null}
      <GradePage
        key={active}
        paperId={active}
        call={call}
        papers={papers}
        onSwitchPaper={(next) => setParams({ paper: next })}
        onLoadMore={hasMore ? more : null}
      />
    </>
  );
}

function unfinished(paper) {
  const total = Number(paper && paper.total_items) || 0;
  return Boolean(paper && paper.has_received) && (total === 0 || (Number(paper.confirmed_items) || 0) < total);
}

function mergePapers(list, extra) {
  const known = new Set(list.map((row) => row.paper_id));
  return sortPapers([...list, ...extra.filter((row) => row && !known.has(row.paper_id))]);
}

function sortPapers(list) {
  const scored = list.map((paper) => ({
    paper,
    issued: Boolean(paper && paper.status === "已发放"),
    received: Boolean(paper && paper.has_received),
    open: unfinished(paper),
    recheck: Number(paper && paper.recheck_count) || 0,
  }));
  scored.sort((left, right) => {
    if (left.received !== right.received) return left.received ? -1 : 1;
    if ((left.recheck > 0) !== (right.recheck > 0)) return left.recheck > 0 ? -1 : 1;
    if (left.open !== right.open) return left.open ? -1 : 1;
    if (left.issued !== right.issued) return left.issued ? -1 : 1;
    return String(right.paper.issued_on || "").localeCompare(String(left.paper.issued_on || ""));
  });
  return scored.map((row) => row.paper);
}
