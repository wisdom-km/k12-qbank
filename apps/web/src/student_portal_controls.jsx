import { useEffect, useState } from "react";
import { call } from "./auth.js";
import { STUDENT_SUBJECTS } from "./student_portal_shared.js";
import { btnOutline, btnPrimary, card, field } from "./ui_tone.js";

const SWITCHES = [
  ["allow_mistakes", "错题", "portal-allow-mistakes"],
  ["allow_mistake_answers", "错题的答案", "portal-allow-mistake-answers"],
  ["allow_mistake_images", "错题的原图", "portal-allow-mistake-images"],
  ["allow_reports", "正式报告", "portal-allow-reports"],
  ["allow_boards", "课堂板书", "portal-allow-boards"],
];

export function StudentPortalControls({ studentId, initialSubjectId }) {
  const [subjectId, setSubjectId] = useState(knownSubject(initialSubjectId));
  const [grant, setGrant] = useState(null);
  const [cards, setCards] = useState([]);
  const [cardId, setCardId] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setSubjectId(knownSubject(initialSubjectId));
  }, [studentId, initialSubjectId]);

  useEffect(() => {
    if (!studentId) return undefined;
    let live = true;
    setGrant(null);
    setError("");
    setNotice("");
    call("/api/practice/students/" + encodeURIComponent(studentId) + "/portal-grants?subject_id=" + encodeURIComponent(subjectId))
      .then((body) => {
        if (live) setGrant(grantOf(body));
      })
      .catch((reason) => {
        if (live) setError(reason && reason.message ? reason.message : "门户设置暂时读不到");
      });
    return () => {
      live = false;
    };
  }, [studentId, subjectId]);

  useEffect(() => {
    if (!studentId) return undefined;
    let live = true;
    setCards([]);
    setCardId("");
    const query = new URLSearchParams({ subject_id: subjectId, status: "approved", scope: "org_standard" });
    call("/api/knowledge/cards?" + query.toString())
      .then((body) => {
        if (!live) return;
        const rows = Array.isArray(body.cards) ? body.cards : [];
        const standard = rows.filter((row) => row && row.status === "approved" && row.scope === "org_standard" && row.subject_id === subjectId);
        setCards(standard);
      })
      .catch(() => {
        if (live) setCards([]);
      });
    return () => {
      live = false;
    };
  }, [studentId, subjectId]);

  function setSwitch(key, checked) {
    setGrant((current) => (current ? { ...current, [key]: checked } : current));
  }

  async function save() {
    if (!studentId || !grant || busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const body = await call("/api/practice/students/" + encodeURIComponent(studentId) + "/portal-grants", {
        method: "PUT",
        body: JSON.stringify({
          subject_id: subjectId,
          allow_mistakes: grant.allow_mistakes,
          allow_mistake_answers: grant.allow_mistake_answers,
          allow_mistake_images: grant.allow_mistake_images,
          allow_reports: grant.allow_reports,
          allow_boards: grant.allow_boards,
          daily_card_limit: Number(grant.daily_card_limit),
          daily_minutes_target: Number(grant.daily_minutes_target),
        }),
      });
      setGrant(grantOf(body));
      setNotice("已保存学生端设置");
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "门户设置没有保存");
    } finally {
      setBusy(false);
    }
  }

  async function activate() {
    if (!studentId || !cardId || busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await call("/api/practice/students/" + encodeURIComponent(studentId) + "/review-cards", {
        method: "POST",
        body: JSON.stringify({ subject_id: subjectId, card_id: cardId, source_kind: "teacher_task" }),
      });
      setNotice("已加到学生今天的任务");
    } catch (reason) {
      if (reason && reason.code === "validation_failed") setNotice("这张卡已经加过了");
      else setError(reason && reason.message ? reason.message : "没有激活");
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className={card.replace("flex flex-col gap-gutter-md", "")} aria-label="学生端设置">
      <summary className="cursor-pointer font-title text-title-lg">学生端设置：这名学生能看到什么</summary>
      <div className="flex flex-col gap-gutter-md pt-gutter-md">
      <label className="font-label text-label-md" htmlFor="portal-subject">
        学科
        <select id="portal-subject" className={field + " mt-2"} value={subjectId} onChange={(event) => setSubjectId(event.target.value)}>
          {STUDENT_SUBJECTS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
      </label>
      {error ? <p className="font-body text-body-md text-light-error" role="alert">{error}</p> : null}
      {notice ? <p className="font-body text-body-md" role="status">{notice}</p> : null}
      {!grant && !error ? <p className="note">正在读取学生端设置</p> : null}
      {grant ? (
        <div className="flex flex-col gap-gutter-sm">
          {SWITCHES.map(([key, label, id]) => (
            <label key={key} className="inline-flex items-center gap-gutter-sm font-body text-body-md" htmlFor={id}>
              <input id={id} type="checkbox" className="w-4 h-4" checked={Boolean(grant[key])} onChange={(event) => setSwitch(key, event.target.checked)} />
              {label}
            </label>
          ))}
          <label className="font-label text-label-md" htmlFor="portal-daily-card-limit">
            每日复习卡上限
            <input id="portal-daily-card-limit" className={field + " mt-2"} type="number" min="1" max="100" value={grant.daily_card_limit} onChange={(event) => setGrant({ ...grant, daily_card_limit: event.target.value })} />
          </label>
          <label className="font-label text-label-md" htmlFor="portal-daily-minutes">
            每日预计分钟数
            <input id="portal-daily-minutes" className={field + " mt-2"} type="number" min="5" max="180" value={grant.daily_minutes_target} onChange={(event) => setGrant({ ...grant, daily_minutes_target: event.target.value })} />
          </label>
          <button id="portal-save" type="button" className={btnPrimary} disabled={busy} onClick={save}>保存学生端设置</button>
        </div>
      ) : null}
      <div className="flex flex-col gap-gutter-sm">
        <h3 className="font-title text-title-md">给学生加一张复习卡</h3>
        <label className="font-label text-label-md" htmlFor="portal-card">
          机构标准卡
          <select id="portal-card" className={field + " mt-2"} value={cardId} onChange={(event) => setCardId(event.target.value)}>
            <option value="">{cards.length ? "选择已核准标准卡" : "当前学科没有已核准的机构标准卡"}</option>
            {cards.map((row) => <option key={row.card_id} value={row.card_id}>{row.title || row.card_id}</option>)}
          </select>
        </label>
        <button id="portal-activate" type="button" className={btnOutline} disabled={busy || !cardId} onClick={activate}>加到学生今天的任务</button>
      </div>
      </div>
    </details>
  );
}

function knownSubject(value) {
  return STUDENT_SUBJECTS.some(([id]) => id === value) ? value : "math";
}

function grantOf(body) {
  const row = body || {};
  return {
    allow_mistakes: row.allow_mistakes !== false,
    allow_mistake_answers: Boolean(row.allow_mistake_answers),
    allow_mistake_images: Boolean(row.allow_mistake_images),
    allow_reports: row.allow_reports !== false,
    allow_boards: Boolean(row.allow_boards),
    daily_card_limit: Number(row.daily_card_limit) || 10,
    daily_minutes_target: Number(row.daily_minutes_target) || 20,
  };
}
