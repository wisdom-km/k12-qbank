import { useEffect, useState } from "react";
import { MathRichText } from "./math_rich_text.jsx";
import { studentCall, subjectQuery } from "./student_portal_shared.js";
import { btnOutline, btnPrimary, card } from "./ui_tone.js";

const RATINGS = [
  ["forgot", "忘记"],
  ["hard", "困难"],
  ["remembered", "记住"],
  ["easy", "连续熟悉"],
  ["skip", "跳过"],
];

const SOURCES = {
  teacher_task: "教师任务",
  mistake: "错题卡",
  self_study: "自主学习",
};

export function StudentTodayTab({ subjectId }) {
  const [today, setToday] = useState(null);
  const [knowledge, setKnowledge] = useState(null);
  const [openId, setOpenId] = useState("");
  const [busyId, setBusyId] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let live = true;
    setToday(null);
    setKnowledge(null);
    setOpenId("");
    setError("");
    studentCall(subjectQuery(subjectId, "/api/student/today"))
      .then((row) => {
        if (live && row && row.subject_id === subjectId) setToday(row);
      })
      .catch((reason) => {
        if (live) setError(reason.message || "今日学习暂时读不到");
      });
    return () => {
      live = false;
    };
  }, [subjectId, reloadKey]);

  async function reveal(cardRow) {
    setOpenId(cardRow.record_id);
    setNotice("");
    if (knowledge && knowledge.subject_id === subjectId) return;
    try {
      const row = await studentCall(subjectQuery(subjectId, "/api/student/knowledge"));
      if (row && row.subject_id === subjectId) setKnowledge(row);
    } catch (reason) {
      setError(reason.message || "卡片内容暂时读不到");
    }
  }

  async function rate(cardRow, rating) {
    if (busyId) return;
    setBusyId(cardRow.record_id);
    setNotice("");
    setError("");
    const operationKey = "recall-" + cardRow.record_id + "-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10);
    try {
      await studentCall("/api/student/review-cards/" + encodeURIComponent(cardRow.record_id) + "/feedback", {
        method: "POST",
        body: JSON.stringify({
          rating,
          operation_key: operationKey,
          expected_revision: Number(cardRow.revision),
        }),
      });
      setNotice("已记下这次回忆");
      setReloadKey((value) => value + 1);
    } catch (reason) {
      if (reason && (reason.status === 409 || reason.code === "conflict")) {
        setNotice("这张卡片刚刚更新了，已重新拉取今日队列");
        setReloadKey((value) => value + 1);
      } else {
        setError(reason.message || "这次自评没有送出");
      }
    } finally {
      setBusyId("");
    }
  }

  const shown = today && today.subject_id === subjectId ? today : null;
  const cards = shown && Array.isArray(shown.cards) ? shown.cards : [];

  return (
    <section className="flex flex-col gap-gutter-md min-w-0" aria-label="今日学习">
      <p className="font-body text-body-md text-light-on-surface">回忆自评仅调整复习计划，不直接升级正式掌握。</p>
      {error ? <p className="font-body text-body-md text-light-error">{error}</p> : null}
      {notice ? <p className="font-body text-body-md text-light-on-surface" role="status">{notice}</p> : null}
      {shown ? <TodayCounts row={shown} /> : <p className="note">正在读取今日学习</p>}
      {shown && cards.length === 0 ? <p className="font-body text-body-md">今天没有到期的复习卡</p> : null}
      <div className="flex flex-col gap-gutter-md min-w-0">
        {cards.map((row) => (
          <RecallCard
            key={row.record_id}
            row={row}
            open={openId === row.record_id}
            busy={busyId === row.record_id}
            text={openId === row.record_id ? cardText(row, knowledge, subjectId) : ""}
            onReveal={() => reveal(row)}
            onRate={(rating) => rate(row, rating)}
          />
        ))}
      </div>
    </section>
  );
}

function TodayCounts({ row }) {
  const items = [
    ["教师指派任务", row.assigned_task_count],
    ["待订正", row.pending_correction_count],
    ["待验证", row.pending_verification_count],
    ["预计学习时间（分钟）", row.estimated_minutes],
    ["今日剩余量", row.remaining_count],
    ["每日卡片上限", row.daily_card_limit],
  ];
  return (
    <dl className="grid grid-cols-2 md:grid-cols-3 gap-gutter-sm min-w-0">
      {items.map(([label, value]) => (
        <div key={label} className={card}>
          <dt className="font-label text-label-sm text-light-on-surface-variant">{label}</dt>
          <dd className="font-headline text-headline-md">{Number(value) || 0}</dd>
        </div>
      ))}
    </dl>
  );
}

function RecallCard({ row, open, busy, text, onReveal, onRate }) {
  return (
    <article className={card}>
      <p className="font-label text-label-md text-light-on-surface-variant">{SOURCES[row.source_kind] || "复习卡"}</p>
      <p className="font-body text-body-md">先回忆这张卡，再看内容。</p>
      {open ? (
        text ? <MathRichText text={text} /> : <p className="font-body text-body-md">这张卡暂无已核准的公开要点。</p>
      ) : (
        <button type="button" className={btnOutline} onClick={onReveal}>显示卡片内容</button>
      )}
      {open ? (
        <div className="flex flex-wrap gap-gutter-sm">
          {RATINGS.map(([rating, label]) => (
            <button key={rating} type="button" className={btnPrimary} disabled={busy} onClick={() => onRate(rating)}>{label}</button>
          ))}
        </div>
      ) : null}
    </article>
  );
}

function cardText(row, knowledge, subjectId) {
  if (!knowledge || knowledge.subject_id !== subjectId || !Array.isArray(knowledge.cards)) return "";
  const found = knowledge.cards.find((item) => item && item.card_id === row.card_id);
  if (!found) return "";
  const parts = [];
  if (found.title) parts.push(String(found.title));
  const sections = Array.isArray(found.sections) ? found.sections : [];
  for (const section of sections) {
    if (!section) continue;
    if (section.heading) parts.push(String(section.heading));
    if (section.body) parts.push(String(section.body));
  }
  return parts.join("\n\n");
}
