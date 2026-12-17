import { useEffect, useState } from "react";
import { studentCall, subjectQuery } from "./student_portal_shared.js";
import { btnPrimary, card } from "./ui_tone.js";

export function StudentPracticeTab({ subjectId, onOpen }) {
  const [today, setToday] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    setToday(null);
    setError("");
    studentCall(subjectQuery(subjectId, "/api/student/today"))
      .then((row) => {
        if (live && row && row.subject_id === subjectId) setToday(row);
      })
      .catch((reason) => {
        if (live) setError(reason.message || "练习摘要暂时读不到");
      });
    return () => {
      live = false;
    };
  }, [subjectId]);

  const shown = today && today.subject_id === subjectId ? today : null;

  return (
    <section className="flex flex-col gap-gutter-md min-w-0" aria-label="我的练习">
      <p className="font-body text-body-md">纸卷重印仅记重印不重复计分；复杂解答以纸卷为主。</p>
      {error ? <p className="font-body text-body-md text-light-error">{error}</p> : null}
      {!shown ? <p className="note">正在读取练习摘要</p> : null}
      {shown ? (
        <dl className="grid grid-cols-2 gap-gutter-sm min-w-0">
          <Count label="教师指派任务" value={shown.assigned_task_count} />
          <Count label="待练复习卡" value={shown.due_total} />
          <Count label="待订正" value={shown.pending_correction_count} />
          <Count label="待验证" value={shown.pending_verification_count} />
        </dl>
      ) : null}
      <div className="flex flex-wrap gap-gutter-sm">
        <button type="button" className={btnPrimary} onClick={() => onOpen("today")}>去今日学习</button>
        <button type="button" className={btnPrimary} onClick={() => onOpen("mistakes")}>去我的错题</button>
      </div>
    </section>
  );
}

function Count({ label, value }) {
  return (
    <div className={card}>
      <dt className="font-label text-label-sm text-light-on-surface-variant">{label}</dt>
      <dd className="font-headline text-headline-md">{Number(value) || 0}</dd>
    </div>
  );
}
