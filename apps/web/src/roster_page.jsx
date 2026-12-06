import { useEffect, useState, useSyncExternalStore } from "react";
import { loadAcademic } from "./academic_subjects.js";
import { getSession, subscribe } from "./auth.js";
import { RosterDesk } from "./roster_desk.jsx";
import { btnOutline, btnPrimary } from "./ui_tone.js";

export function RosterPage() {
  const session = useSyncExternalStore(subscribe, getSession, getSession);
  const [academic, setAcademic] = useState(null);
  const [creating, setCreating] = useState(false);
  const [importing, setImporting] = useState(false);

  useEffect(() => {
    let live = true;
    loadAcademic()
      .then((body) => {
        if (live) setAcademic(body || {});
      })
      .catch(() => {
        if (live) setAcademic(null);
      });
    return () => {
      live = false;
    };
  }, []);

  const scope = (academic && academic.student_roster_scope) || (session && session.student_roster_scope) || "none";
  const role = (academic && academic.role) || (session && session.role) || "";
  const canWrite = role === "admin" || scope === "own" || scope === "school";
  const canImport = role === "admin" || scope === "school";

  return (
    <main className="w-full min-h-screen p-gutter-lg flex flex-col gap-gutter-lg bg-light-surface">
      <header className="flex flex-wrap items-start justify-between gap-gutter-md">
        <div className="min-w-0 flex flex-col gap-gutter-xs">
          <h1 className="font-headline text-headline-lg text-light-on-surface">学生名册</h1>
          <p className="font-body text-body-md text-light-on-surface-variant">管理在读学生、学籍学科、批量导入名册与休学归档</p>
        </div>
        {canWrite ? (
          <div className="flex flex-wrap items-center justify-end gap-gutter-sm">
            {canImport ? (
              <button type="button" className={btnOutline} aria-pressed={importing} onClick={() => setImporting((value) => !value)}>批量导入 (Excel / CSV)</button>
            ) : null}
            <button type="button" className={btnPrimary} aria-pressed={creating} onClick={() => setCreating((value) => !value)}>+ 新增学生</button>
          </div>
        ) : null}
      </header>
      <RosterDesk
        creating={creating && canWrite}
        importing={importing && canImport}
        onCloseCreate={() => setCreating(false)}
      />
    </main>
  );
}
