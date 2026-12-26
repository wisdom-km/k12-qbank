import { useEffect, useState } from "react";
import { call } from "./auth.js";
import { Icon } from "./icons.jsx";
import { SUBJECTS, studentOption } from "./admin_labels.js";
import { btnOutline, btnPrimary, field } from "./ui_tone.js";

export function HandoverPanel({ teachers, students, grants, subjects, onDone }) {
  const [fromId, setFromId] = useState("");
  const [toId, setToId] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const [checked, setChecked] = useState([]);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const choices = subjectChoices(subjects, subjectId);
  const matched = matchedIds(grants, fromId, subjectId);

  useEffect(() => {
    setChecked(matchedIds(grants, fromId, subjectId));
  }, [fromId, subjectId, grants]);

  function toggle(id) {
    setChecked((current) => (current.includes(id) ? current.filter((item) => item !== id) : current.concat(id)));
  }

  async function handover() {
    if (busy) return;
    setNote("");
    setError("");
    if (!fromId || !toId || !subjectId || fromId === toId) {
      setError("请选择不同的源老师和目标老师，以及学科");
      return;
    }
    if (!checked.length) {
      setError("请先勾选学生");
      return;
    }
    setBusy(true);
    try {
      const body = await call("/api/admin/grants/handover", {
        method: "POST",
        body: JSON.stringify({
          from_teacher_id: fromId,
          to_teacher_id: toId,
          subject_id: subjectId,
          student_ids: checked,
        }),
      });
      setNote("已移交 " + Number(body && body.count ? body.count : 0) + " 名学生");
      if (onDone) await onDone();
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "移交失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="border border-light-outline-variant rounded-lg p-gutter-md">
      <summary className="font-title text-title-md text-light-on-surface cursor-pointer inline-flex items-center gap-2"><Icon name="handover" />批量移交学生</summary>
      <p className="font-body text-body-sm text-light-on-surface-variant mt-gutter-sm mb-0">移交后，源老师立即不能再打开这些学生的卷和照片，目标老师也看不到源老师发过的卷。请先批完手上的卷；没批完的由管理员批。</p>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-gutter-sm mt-gutter-sm">
        <label className="font-label text-label-md">源老师
          <select className={field} aria-label="源老师" value={fromId} onChange={(event) => setFromId(event.target.value)}>
            <option value="">选择源老师</option>
            {teachers.map((row) => <option key={row.user_id} value={row.user_id}>{row.username}</option>)}
          </select>
        </label>
        <label className="font-label text-label-md">学科
          <select className={field} aria-label="移交学科" value={subjectId} onChange={(event) => setSubjectId(event.target.value)}>
            <option value="">选择学科</option>
            {choices.map((row) => <option key={row.id} value={row.id}>{row.label}</option>)}
          </select>
        </label>
        <label className="font-label text-label-md">目标老师
          <select className={field} aria-label="目标老师" value={toId} onChange={(event) => setToId(event.target.value)}>
            <option value="">选择目标老师</option>
            {teachers.filter((row) => row.user_id !== fromId).map((row) => <option key={row.user_id} value={row.user_id}>{row.username}</option>)}
          </select>
        </label>
      </div>
      <ul className="list-none p-0 m-0 mt-gutter-sm flex flex-col gap-gutter-xs">
        {matched.map((id) => (
          <li key={id}>
            <label className="inline-flex items-center gap-gutter-xs font-body text-body-md">
              <input type="checkbox" aria-label={"移交学生 " + id} checked={checked.includes(id)} onChange={() => toggle(id)} />
              {labelFor(id, students)}
            </label>
          </li>
        ))}
      </ul>
      <div className="mt-gutter-sm flex flex-wrap gap-gutter-sm">
        <button type="button" className={btnOutline} onClick={() => setChecked(matched.slice())}>全选</button>
        <button type="button" className={btnPrimary} disabled={busy} onClick={handover}><Icon name="handover" />一键移交</button>
      </div>
      {note ? <p className="font-body text-body-md text-success" role="status">{note}</p> : null}
      {error ? <p className="font-body text-body-md text-light-error" role="status">{error}</p> : null}
    </details>
  );
}

function subjectChoices(subjects, current) {
  const rows = Array.isArray(subjects) && subjects.length
    ? subjects.map((row) => ({ id: row.id || row[0], label: row.label || row[1] }))
    : SUBJECTS.map(([id, label]) => ({ id, label }));
  if (current && !rows.some((row) => row.id === current)) rows.push({ id: current, label: current });
  return rows;
}

function matchedIds(grants, teacherId, subjectId) {
  if (!teacherId || !subjectId) return [];
  const ids = [];
  (grants || []).forEach((row) => {
    if (!row || row.revoked) return;
    if (row.teacher_id !== teacherId || row.subject_id !== subjectId) return;
    if (row.student_id && !ids.includes(row.student_id)) ids.push(row.student_id);
  });
  return ids;
}

function labelFor(id, students) {
  const row = (students || []).find((item) => item.student_id === id);
  if (!row) return id;
  const text = studentOption(row);
  return text || id;
}
