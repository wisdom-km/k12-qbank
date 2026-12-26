import { useEffect, useState } from "react";
import { MathRichText } from "./math_rich_text.jsx";
import { studentCall, subjectQuery } from "./student_portal_shared.js";
import { btnText, card } from "./ui_tone.js";

const STATUS = {
  pending_correction: "要订正",
  pending_verification: "等验证",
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
      <h1 className="font-headline text-headline-lg">我的错题</h1>
      {error ? <p className="font-body text-body-md text-light-error">{error}</p> : null}
      {!shown ? <p className="note">正在读取错题</p> : null}
      {shown && shown.open === false ? <p className="font-body text-body-md">老师还没有开放这一科的错题</p> : null}
      {shown && shown.open !== false && rows.length === 0 ? <p className="font-body text-body-md">这一科没有要看的错题</p> : null}
      {shown && shown.open !== false ? rows.map((row) => <MistakeRow key={row.mistake_id} row={row} />) : null}
    </section>
  );
}

function MistakeRow({ row }) {
  const [photo, setPhoto] = useState("closed");
  const answer = String(row.answer_text || "").trim();
  const options = Array.isArray(row.options) ? row.options.filter((line) => String(line || "").trim()) : [];
  const status = STATUS[row.lifecycle_status] || "处理中";
  return (
    <article className={card}>
      <p className="self-start px-gutter-sm py-0.5 rounded-full bg-warning-container text-on-warning-container font-label text-label-md">{status}</p>
      {row.stem ? <MathRichText text={String(row.stem)} /> : <p className="font-body text-body-md">这道题暂无题干</p>}
      {options.length ? (
        <ul aria-label="选项" className="list-none m-0 p-0 grid grid-cols-1 sm:grid-cols-2 gap-gutter-xs">
          {options.map((line, index) => (
            <li key={index} className="min-w-0"><MathRichText text={String(line)} /></li>
          ))}
        </ul>
      ) : null}
      {row.image_file_id ? (
        <div className="min-w-0 flex flex-col gap-gutter-xs">
          <button type="button" className={btnText + " self-start"} aria-expanded={photo !== "closed"} onClick={() => setPhoto(photo === "closed" ? "open" : "closed")}>
            {photo === "closed" ? "看我当时写的" : "收起照片"}
          </button>
          {photo === "open" ? <img className="w-full max-h-[70vh] object-contain rounded-lg border border-light-outline-variant" src={"/api/student/mistakes/" + encodeURIComponent(row.mistake_id) + "/image"} alt="我当时的作答照片" onError={() => setPhoto("failed")} /> : null}
          {photo === "failed" ? <p className="font-body text-body-sm text-light-on-surface-variant">照片暂时打不开，稍后再试</p> : null}
        </div>
      ) : null}
      {answer ? (
        <div className="min-w-0">
          <p className="font-label text-label-md text-light-on-surface-variant">参考答案</p>
          <MathRichText text={answer} />
        </div>
      ) : (
        <p className="font-body text-body-sm text-light-on-surface-variant">先自己订正，答案由老师开放</p>
      )}
    </article>
  );
}
