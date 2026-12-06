/** Standalone intake desk. The teacher page no longer stacks this panel underneath compose. */

import { useEffect, useState } from "react";
import { call } from "./auth.js";
import { IntakePanel } from "./intake_panel.jsx";

export function IntakePage() {
  const [papers, setPapers] = useState([]);
  const [students, setStudents] = useState([]);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let live = true;
    Promise.all([
      call("/api/practice/papers").catch((reason) => {
        if (live) setError(reason && reason.message ? String(reason.message) : "纸卷没有载入");
        return { papers: [] };
      }),
      call("/api/students").catch(() => ({ students: [] })),
    ]).then(([paperBody, studentBody]) => {
      if (!live) return;
      setPapers(paperBody && Array.isArray(paperBody.papers) ? paperBody.papers : []);
      setStudents(studentBody && Array.isArray(studentBody.students) ? studentBody.students : []);
    });
    return () => {
      live = false;
    };
  }, [tick]);

  return (
    <main className="w-full min-h-screen overflow-x-hidden bg-light-surface">
      {error ? <p className="p-gutter-lg font-body text-body-md text-light-error">{error}</p> : null}
      <IntakePanel papers={papers} students={students} call={call} onPapersChanged={() => setTick((value) => value + 1)} />
    </main>
  );
}
