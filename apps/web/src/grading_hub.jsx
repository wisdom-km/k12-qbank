/** Opens the newest collected paper. An empty desk points back to intake or compose. */

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { GradePage } from "./grade_page.jsx";
import { btnOutline, btnPrimary } from "./ui_tone.js";

export function GradingHub({ call }) {
  const [papers, setPapers] = useState(null);
  const [active, setActive] = useState("");
  const [note, setNote] = useState("");

  useEffect(() => {
    let stop = false;
    call("/api/practice/papers")
      .then(async (body) => {
        const list = body && Array.isArray(body.papers) ? body.papers : [];
        const scored = await Promise.all(list.map((paper) => scorePaper(call, paper)));
        if (stop) return;
        scored.sort((left, right) => {
          if (left.received !== right.received) return left.received ? -1 : 1;
          if (left.issued !== right.issued) return left.issued ? -1 : 1;
          return String(right.paper.issued_on || "").localeCompare(String(left.paper.issued_on || ""));
        });
        const next = scored.map((row) => row.paper);
        setPapers(next);
        setActive(next[0] ? next[0].paper_id : "");
      })
      .catch((reason) => {
        if (!stop) setNote(reason && reason.message ? String(reason.message) : "纸卷列表没有载入");
      });
    return () => {
      stop = true;
    };
  }, [call]);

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
  return <GradePage key={active} paperId={active} call={call} papers={papers} onSwitchPaper={setActive} />;
}

async function scorePaper(call, paper) {
  const issued = Boolean(paper && paper.status === "已发放");
  try {
    const intake = await call("/api/practice/papers/" + paper.paper_id + "/intake");
    const pages = intake && Array.isArray(intake.pages) ? intake.pages : [];
    return { paper, issued, received: pages.some((page) => page && page.received) };
  } catch {
    return { paper, issued, received: false };
  }
}
