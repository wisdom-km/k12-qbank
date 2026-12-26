import { useEffect, useState } from "react";
import { studentCall, subjectQuery } from "./student_portal_shared.js";
import { MASTERY_LEVELS } from "./mastery_levels.js";
import { card } from "./ui_tone.js";

/** The wording teachers see in the mastery panel, without the code. */
const LEVELS = Object.fromEntries(MASTERY_LEVELS.map(([code, label]) => [code, label.replace(code, "").trim()]));

const PERIODS = {
  weekly: "周",
  monthly: "月",
  term: "学期",
};

export function StudentGrowthTab({ subjectId }) {
  const [body, setBody] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    setBody(null);
    setError("");
    studentCall(subjectQuery(subjectId, "/api/student/reports"))
      .then((row) => {
        if (live && row && row.subject_id === subjectId) setBody(row);
      })
      .catch((reason) => {
        if (live) setError(reason.message || "成长报告暂时读不到");
      });
    return () => {
      live = false;
    };
  }, [subjectId]);

  const shown = body && body.subject_id === subjectId ? body : null;
  const rows = shown && Array.isArray(shown.reports) ? shown.reports.filter((row) => row && row.status === "published") : [];

  return (
    <section className="flex flex-col gap-gutter-md min-w-0" aria-label="我的成长">
      <h1 className="font-headline text-headline-lg">我的成长</h1>
      {error ? <p className="font-body text-body-md text-light-error">{error}</p> : null}
      {!shown ? <p className="note">正在读取成长报告</p> : null}
      {shown && shown.open === false ? <p className="font-body text-body-md">老师还没有开放这一科的报告</p> : null}
      {shown && shown.open !== false && rows.length === 0 ? <p className="font-body text-body-md">这一科还没有发布的报告</p> : null}
      {shown && shown.open !== false ? rows.map((row) => <ReportRow key={row.publication_id} row={row} />) : null}
    </section>
  );
}

function ReportRow({ row }) {
  const edition = "v" + String(row.edition_no);
  const period = (PERIODS[row.period_kind] || row.period_kind || "") + (row.period_key ? " " + row.period_key : "");
  const snapshot = row.snapshot && typeof row.snapshot === "object" ? row.snapshot : {};
  const summary = snapshot.summary && typeof snapshot.summary === "object" ? snapshot.summary : {};
  const mastered = Array.isArray(snapshot.confirmed_mastery) ? snapshot.confirmed_mastery : [];
  const abilities = Array.isArray(snapshot.ability_v2) ? snapshot.ability_v2 : [];
  const href = "/api/student/reports/" + encodeURIComponent(row.publication_id) + "/pdf";
  return (
    <article className={card}>
      <h2 className="font-title text-title-lg">{period || "学习"}报告</h2>
      <p className="font-body text-body-md text-light-on-surface-variant">第 {String(row.edition_no)} 版 · 老师确认掌握 {Number(summary.confirmed_items) || 0} 项</p>
      {mastered.length > 0 ? (
        <ul className="m-0 pl-5 list-disc">
          {mastered.map((item, index) => (
            <li key={index}>{String(item.target_name || "已确认条目")} · {LEVELS[item.confirmed_level] || String(item.confirmed_level || "")}</li>
          ))}
        </ul>
      ) : null}
      {abilities.length > 0 ? (
        <ul className="m-0 pl-5 list-disc">
          {abilities.map((item) => (
            <li key={item.key || item.label}>{String(item.label || item.key)}：{item.score === null || item.score === undefined ? "证据不足" : String(item.score)}</li>
          ))}
        </ul>
      ) : null}
      {typeof snapshot.strengths === "string" && snapshot.strengths.trim() ? <p className="font-body text-body-md">老师说：{snapshot.strengths}</p> : null}
      {typeof snapshot.family_advice === "string" && snapshot.family_advice.trim() ? <p className="font-body text-body-md">在家可以：{snapshot.family_advice}</p> : null}
      <a className="font-label text-label-lg text-light-primary underline" href={href}>打开 PDF（{edition}）</a>
    </article>
  );
}
