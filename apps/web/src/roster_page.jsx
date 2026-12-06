import { useEffect, useState, useSyncExternalStore } from "react";
import { loadAcademic } from "./academic_subjects.js";
import { getSession, subscribe } from "./auth.js";
import { RosterDesk } from "./roster_desk.jsx";
import { btnOutline, btnPrimary } from "./ui_tone.js";

const subOn = "max-w-full min-w-0 whitespace-normal text-left min-h-11 px-gutter-md py-2 rounded bg-light-primary text-light-on-primary font-label text-label-md";
const subOff = "max-w-full min-w-0 whitespace-normal text-left min-h-11 px-gutter-md py-2 rounded text-light-on-surface-variant font-label text-label-md hover:bg-light-surface-container-lowest";

function visibleView(view, canWrite, canImport) {
  if (view === "create" && canWrite) return "create";
  if (view === "import" && canImport) return "import";
  return "list";
}

export function RosterPage() {
  const session = useSyncExternalStore(subscribe, getSession, getSession);
  const [academic, setAcademic] = useState(null);
  const [view, setView] = useState("list");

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
  const shown = visibleView(view, canWrite, canImport);

  return (
    <main className="w-full min-h-screen p-gutter-lg flex flex-col gap-gutter-lg bg-light-surface">
      <header className="flex flex-wrap items-start justify-between gap-gutter-md">
        <div className="min-w-0 flex flex-col gap-gutter-xs">
          <h1 className="font-headline text-headline-lg text-light-on-surface">学生名册</h1>
          <p className="font-body text-body-md text-light-on-surface-variant">管理在读学生、学籍学科、批量导入名册与休学归档</p>
        </div>
        {canWrite && shown === "list" ? (
          <button type="button" className={btnPrimary} onClick={() => setView("create")}>+ 新增学生</button>
        ) : null}
        {shown === "create" || shown === "import" ? (
          <button type="button" className={btnOutline} onClick={() => setView("list")}>返回名册列表</button>
        ) : null}
      </header>
      <div role="tablist" aria-label="学生名册视图" className="flex flex-wrap items-center gap-gutter-xs p-1 rounded-lg bg-light-surface-container border border-light-outline-variant/60 w-fit max-w-full">
        <button type="button" role="tab" aria-selected={shown === "list"} className={shown === "list" ? subOn : subOff} onClick={() => setView("list")}>名册列表</button>
        {canWrite ? (
          <button type="button" role="tab" aria-selected={shown === "create"} className={shown === "create" ? subOn : subOff} onClick={() => setView("create")}>新增学生</button>
        ) : null}
        {canImport ? (
          <button type="button" role="tab" aria-selected={shown === "import"} className={shown === "import" ? subOn : subOff} onClick={() => setView("import")}>批量导入 (Excel / CSV)</button>
        ) : null}
      </div>
      <RosterDesk view={shown} onChangeView={setView} />
    </main>
  );
}
