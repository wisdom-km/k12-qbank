import { useEffect, useState } from "react";
import { studentCall, subjectQuery } from "./student_portal_shared.js";
import { card } from "./ui_tone.js";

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
      {error ? <p className="font-body text-body-md text-light-error">{error}</p> : null}
      {!shown ? <p className="note">正在读取成长报告</p> : null}
      {shown && shown.open === false ? <p className="font-body text-body-md">教师暂未开放本学科报告查看</p> : null}
      {shown && shown.open !== false && rows.length === 0 ? <p className="font-body text-body-md">本学科还没有已发布的正式报告</p> : null}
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
      <h2 className="font-title text-title-md">正式报告 {edition}</h2>
      <p className="font-body text-body-md">期间：{period || "未标明"}</p>
      <p className="font-body text-body-md">确认掌握条目：{Number(summary.confirmed_items) || 0}</p>
      {mastered.length > 0 ? (
        <ul className="m-0 pl-5 list-disc">
          {mastered.map((item, index) => (
            <li key={index}>{String(item.target_name || "已确认条目")} · {String(item.confirmed_level || "")}</li>
          ))}
        </ul>
      ) : null}
      {abilities.length > 0 ? (
        <ul className="m-0 pl-5 list-disc">
          {abilities.map((item) => (
            <li key={item.key || item.label}>{String(item.label || item.key)}：{item.score === null || item.score === undefined ? "证据不足" : String(item.score)}</li>
          ))}
        </ul>
      ) : (
        <p className="font-body text-body-md">这份报告没有另附能力分数</p>
      )}
      {typeof snapshot.strengths === "string" && snapshot.strengths.trim() ? <p className="font-body text-body-md">教师公开评语：{snapshot.strengths}</p> : null}
      {typeof snapshot.family_advice === "string" && snapshot.family_advice.trim() ? <p className="font-body text-body-md">家庭建议：{snapshot.family_advice}</p> : null}
      <a className="font-label text-label-lg text-light-primary underline" href={href}>查看或下载 {edition} PDF</a>
    </article>
  );
}
