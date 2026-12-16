import { useEffect, useState } from "react";
import { MathRichText } from "./math_rich_text.jsx";
import { studentCall, subjectQuery } from "./student_portal_shared.js";
import { card } from "./ui_tone.js";

const STATUS = {
  pending_correction: "待订正",
  pending_verification: "待验证",
};

export function StudentMistakesTab({ subjectId }) {
  const [body, setBody] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    setBody(null);
    setError("");
    studentCall(subjectQuery(subjectId, "/api/student/mistakes"))
      .then((row) => {
        if (live && row && row.subject_id === subjectId) setBody(row);
      })
      .catch((reason) => {
        if (live) setError(reason.message || "错题暂时读不到");
      });
    return () => {
      live = false;
    };
  }, [subjectId]);

  const shown = body && body.subject_id === subjectId ? body : null;
  const rows = shown && Array.isArray(shown.mistakes) ? shown.mistakes : [];

  return (
    <section className="flex flex-col gap-gutter-md min-w-0" aria-label="我的错题">
      {error ? <p className="font-body text-body-md text-light-error">{error}</p> : null}
      {!shown ? <p className="note">正在读取错题</p> : null}
      {shown && shown.open === false ? <p className="font-body text-body-md">教师暂未开放本学科错题查看</p> : null}
      {shown && shown.open !== false && rows.length === 0 ? <p className="font-body text-body-md">本学科没有待看的错题</p> : null}
      {shown && shown.open !== false ? rows.map((row) => <MistakeRow key={row.mistake_id} row={row} />) : null}
    </section>
  );
}

function MistakeRow({ row }) {
  const answer = String(row.answer_text || "").trim();
  const status = STATUS[row.lifecycle_status] || "处理中";
  return (
    <article className={card}>
      <p className="font-label text-label-md text-light-on-surface-variant">{status}</p>
      {row.stem ? <MathRichText text={String(row.stem)} /> : <p className="font-body text-body-md">这道题暂无题干</p>}
      {answer ? (
        <div className="min-w-0">
          <p className="font-label text-label-md text-light-on-surface-variant">参考答案</p>
          <MathRichText text={answer} />
        </div>
      ) : (
        <p className="font-body text-body-md">答案由教师按时机开放</p>
      )}
    </article>
  );
}
