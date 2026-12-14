/** Standalone intake desk. The teacher page no longer stacks this panel underneath compose. */

import { useEffect, useState } from "react";
import { call } from "./auth.js";
import { IntakePanel } from "./intake_panel.jsx";

const PAGE = 30;

export function IntakePage() {
  const [papers, setPapers] = useState([]);
  const [students, setStudents] = useState([]);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  const [filter, setFilter] = useState("missing");
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [badgeCount, setBadgeCount] = useState(null);

  useEffect(() => {
    let live = true;
    call("/api/students")
      .catch(() => ({ students: [] }))
      .then((body) => {
        if (!live) return;
        setStudents(body && Array.isArray(body.students) ? body.students : []);
      });
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    let live = true;
    const intake = filter === "ready" ? "received" : filter === "all" ? "all" : "missing";
    const status = filter === "ready" ? "&status=" + encodeURIComponent("已发放") : "";
    call("/api/practice/papers?limit=" + PAGE + "&offset=" + offset + "&intake_filter=" + intake + status)
      .then((body) => {
        if (!live) return;
        const rows = body && Array.isArray(body.papers) ? body.papers : [];
        setPapers((prev) => (offset === 0 ? rows : prev.concat(rows)));
        setHasMore(Boolean(body && body.has_more));
        const badges = body && body.nav_badges ? body.nav_badges : null;
        setBadgeCount(badges ? Number(badges.intake_missing_papers) || 0 : null);
        setError("");
      })
      .catch((reason) => {
        if (!live) return;
        setError(reason && reason.message ? String(reason.message) : "纸卷没有载入");
        if (offset === 0) setPapers([]);
      });
    return () => {
      live = false;
    };
  }, [tick, filter, offset]);

  function chooseFilter(next) {
    setOffset(0);
    setFilter(next);
  }

  return (
    <main className="w-full min-h-screen overflow-x-hidden bg-light-surface">
      {error ? <p className="p-gutter-lg font-body text-body-md text-light-error">{error}</p> : null}
      <IntakePanel
        papers={papers}
        students={students}
        call={call}
        serverFilter
        filter={filter}
        onFilter={chooseFilter}
        hasMore={hasMore}
        onMore={() => setOffset(papers.length)}
        badgeCount={badgeCount}
        onPapersChanged={() => {
          setOffset(0);
          setTick((value) => value + 1);
        }}
      />
    </main>
  );
}
