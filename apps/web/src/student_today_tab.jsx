import { useEffect, useState } from "react";
import { MathRichText } from "./math_rich_text.jsx";
import { studentCall, subjectQuery } from "./student_portal_shared.js";
import { btnPrimary, btnText, btnWide, card, verdictOff } from "./ui_tone.js";

const RATINGS = [
  ["forgot", "忘了"],
  ["hard", "有点难"],
  ["remembered", "记得"],
  ["easy", "很熟"],
];

const SOURCES = {
  teacher_task: "老师布置",
  mistake: "来自错题",
  self_study: "自己加的",
};

/** One thing at a time: due cards first, then corrections, then paper practice. */
export function StudentTodayTab({ subjectId, name = "", onOpen = () => {} }) {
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
      setNotice("记下了");
      setReloadKey((value) => value + 1);
    } catch (reason) {
      if (reason && (reason.status === 409 || reason.code === "conflict")) {
        setNotice("这张卡片刚刚更新过，已经换成最新的");
        setReloadKey((value) => value + 1);
      } else {
        setError(reason.message || "没有记上，请再点一次");
      }
    } finally {
      setBusyId("");
    }
  }

  const shown = today && today.subject_id === subjectId ? today : null;
  const cards = shown && Array.isArray(shown.cards) ? shown.cards : [];

  const first = cards[0] || null;
  const due = shown ? Number(shown.due_total) || cards.length : 0;

  return (
    <section className="flex flex-col gap-gutter-lg min-w-0" aria-label="今天">
      <div>
        <h1 className="font-headline text-headline-lg">{name ? name + "，你好" : "今天"}</h1>
        {shown ? <p className="font-body text-body-lg text-light-on-surface-variant">{summaryOf(shown, due)}</p> : null}
      </div>
      {error ? <p role="alert" className="font-body text-body-md text-light-error">{error}</p> : null}
      {!shown && !error ? <p className="note">正在读取今天的内容</p> : null}
      <p role="status" className={notice ? "font-body text-body-md text-light-on-surface" : "sr-only"}>{notice}</p>
      {first ? (
        <RecallCard
          key={first.record_id}
          row={first}
          left={due}
          open={openId === first.record_id}
          busy={busyId === first.record_id}
          text={openId === first.record_id ? cardText(first, knowledge, subjectId) : ""}
          onReveal={() => reveal(first)}
          onRate={(rating) => rate(first, rating)}
        />
      ) : null}
      {shown ? <NextSteps row={shown} lead={!first} onOpen={onOpen} /> : null}
    </section>
  );
}

function summaryOf(row, due) {
  const minutes = Number(row.estimated_minutes) || 0;
  if (due > 0) return "先复习 " + due + " 张卡片" + (minutes ? "，今天大约 " + minutes + " 分钟" : "");
  if (Number(row.pending_correction_count) > 0) return "先把错题订正好";
  if (Number(row.assigned_task_count) > 0) return "今天做老师发的纸卷";
  return "今天的都做完了";
}

/** Only what is waiting. A zero is not shown. */
function NextSteps({ row, lead, onOpen }) {
  const correction = Number(row.pending_correction_count) || 0;
  const verification = Number(row.pending_verification_count) || 0;
  const assigned = Number(row.assigned_task_count) || 0;
  if (!correction && !verification && !assigned) return null;
  return (
    <ul className="list-none m-0 p-0 rounded-lg border border-light-outline-variant bg-light-surface-container-lowest divide-y divide-light-outline-variant">
      {correction ? (
        <li className="flex items-center justify-between gap-gutter-sm p-gutter-md">
          <span className="font-body text-body-lg">{correction} 道错题要订正</span>
          <button type="button" className={lead ? btnPrimary : btnText} onClick={() => onOpen("mistakes")}>去看错题</button>
        </li>
      ) : null}
      {assigned ? (
        <li className="p-gutter-md">
          <p className="font-body text-body-lg">老师发了 {assigned} 份纸卷</p>
          <p className="font-body text-body-sm text-light-on-surface-variant">在纸上写完，交给老师拍照。</p>
        </li>
      ) : null}
      {verification ? (
        <li className="p-gutter-md">
          <p className="font-body text-body-lg">{verification} 道错题等老师出新题</p>
          <p className="font-body text-body-sm text-light-on-surface-variant">你已经订正过了，再做对一道同类题就过关。</p>
        </li>
      ) : null}
    </ul>
  );
}

function RecallCard({ row, left, open, busy, text, onReveal, onRate }) {
  return (
    <article className={card + " arrive"}>
      <p className="flex items-center justify-between gap-gutter-sm font-label text-label-md text-light-on-surface-variant">
        <span>{SOURCES[row.source_kind] || "复习卡"}</span>
        <span className="tabular-nums">{left > 1 ? "还有 " + left + " 张" : "最后一张"}</span>
      </p>
      {open ? (
        <>
          {text ? <MathRichText text={text} /> : <p className="font-body text-body-md">这张卡片还没有可以看的内容，请告诉老师。</p>}
          <p className="font-title text-title-md">刚才想起来了吗？</p>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-gutter-sm">
            {RATINGS.map(([rating, label]) => (
              <button key={rating} type="button" className={verdictOff} disabled={busy} onClick={() => onRate(rating)}>{label}</button>
            ))}
          </div>
          <div className="flex items-center justify-between gap-gutter-sm">
            <p className="font-body text-body-sm text-light-on-surface-variant">只用来安排下次复习，不算成绩。</p>
            <button type="button" className={btnText + " shrink-0"} disabled={busy} onClick={() => onRate("skip")}>先跳过</button>
          </div>
        </>
      ) : (
        <>
          <p className="font-headline text-headline-sm">先在心里想一遍</p>
          <p className="font-body text-body-md text-light-on-surface-variant">说说这个知识点是什么、怎么用，想好了再看。</p>
          <button type="button" className={btnWide} onClick={onReveal}>想好了，看内容</button>
        </>
      )}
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
