/** Opens the newest collected paper. An empty desk points back to intake or compose. */

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { GradePage } from "./grade_page.jsx";
import { btnOutline, btnPrimary } from "./ui_tone.js";

const PAGE = 30;

export function GradingHub({ call }) {
  const [papers, setPapers] = useState(null);
  const [active, setActive] = useState("");
  const [note, setNote] = useState("");
  const [hasMore, setHasMore] = useState(false);
  const [offset, setOffset] = useState(0);

  useEffect(() => {
    let stop = false;
    call("/api/practice/papers?limit=" + PAGE + "&offset=0")
      .then((body) => {
        if (stop) return;
        const list = sortPapers(body && Array.isArray(body.papers) ? body.papers : []);
        setPapers(list);
        setActive(list[0] ? list[0].paper_id : "");
        setHasMore(Boolean(body && body.has_more));
        setOffset(list.length);
      })
      .catch((reason) => {
        if (!stop) setNote(reason && reason.message ? String(reason.message) : "纸卷列表没有载入");
      });
    return () => {
      stop = true;
    };
  }, [call]);

  function more() {
    call("/api/practice/papers?limit=" + PAGE + "&offset=" + offset)
      .then((body) => {
        const extra = body && Array.isArray(body.papers) ? body.papers : [];
        setPapers((prev) => sortPapers([...(prev || []), ...extra]));
        setHasMore(Boolean(body && body.has_more));
        setOffset((value) => value + extra.length);
      })
      .catch((reason) => {
        setNote(reason && reason.message ? String(reason.message) : "纸卷列表没有载入");
      });
  }

  if (note) return <p className="p-gutter-lg font-body text-body-md text-light-error">{note}</p>;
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
    <GradePage
      key={active}
      paperId={active}
      call={call}
      papers={papers}
      onSwitchPaper={setActive}
      onLoadMore={hasMore ? more : null}
    />
  );
}

function sortPapers(list) {
  const scored = list.map((paper) => ({
    paper,
    issued: Boolean(paper && paper.status === "已发放"),
    received: Boolean(paper && paper.has_received),
    recheck: Number(paper && paper.recheck_count) || 0,
  }));
  scored.sort((left, right) => {
    if (left.received !== right.received) return left.received ? -1 : 1;
    if ((left.recheck > 0) !== (right.recheck > 0)) return left.recheck > 0 ? -1 : 1;
    if (left.issued !== right.issued) return left.issued ? -1 : 1;
    return String(right.paper.issued_on || "").localeCompare(String(left.paper.issued_on || ""));
  });
  return scored.map((row) => row.paper);
}
