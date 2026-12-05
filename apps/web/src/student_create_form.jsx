import { useEffect, useState } from "react";
import { gradeChoices, isoToday, loadAcademic, loadEnabledSubjects, maxGradeOf } from "./academic_subjects.js";
import { btnPrimary, field } from "./ui_tone.js";

export function StudentCreateForm({ onCreate, submitLabel = "创建学生" }) {
  const [subjects, setSubjects] = useState([]);
  const [maxGrade, setMaxGrade] = useState(12);
  const [name, setName] = useState("");
  const [externalId, setExternalId] = useState("");
  const [className, setClassName] = useState("");
  const [picked, setPicked] = useState([]);
  const [gradeCode, setGradeCode] = useState(7);
  const [enrolledOn, setEnrolledOn] = useState(isoToday);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    loadAcademic()
      .then((body) => {
        if (!live) return;
        const cap = maxGradeOf(body);
        setMaxGrade(cap);
        setGradeCode((current) => (current > cap ? cap : current));
      })
      .catch(() => {
        if (live) setMaxGrade(12);
      });
    loadEnabledSubjects().then((rows) => {
      if (!live) return;
      setSubjects(rows);
      setPicked((current) => {
        const known = rows.map((row) => row.id);
        const kept = current.filter((id) => known.includes(id));
        if (kept.length) return kept;
        return rows.length === 1 ? [rows[0].id] : [];
      });
    });
    return () => {
      live = false;
    };
  }, []);

  async function submit() {
    if (busy) return;
    setError("");
    if (!picked.length) {
      setError("请选择学科");
      return;
    }
    const code = Number(gradeCode);
    if (!Number.isInteger(code) || code < 1 || code > 12) {
      setError("请选择年级");
      return;
    }
    setBusy(true);
    try {
      const ok = await onCreate({
        name: name.trim() ? name.trim() : null,
        external_id: externalId.trim(),
        class_name: className.trim(),
        subject_ids: picked.slice(),
        grade_code: code,
        enrolled_on: enrolledOn || isoToday(),
        auto_promote: true,
      });
      if (ok) {
        setName("");
        setExternalId("");
        setClassName("");
        setEnrolledOn(isoToday());
      }
    } finally {
      setBusy(false);
    }
  }

  const grades = gradeChoices(maxGrade);

  return (
    <div className="flex flex-col gap-gutter-sm">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-gutter-sm">
        <label className="font-label text-label-md text-light-on-surface">学号
          <input className={field} aria-label="学号" value={externalId} onChange={(event) => setExternalId(event.target.value)} />
          <span className="block font-label text-label-md text-light-on-surface-variant">留空则自动生成</span>
        </label>
        <label className="font-label text-label-md text-light-on-surface">姓名（可选）
          <input className={field} aria-label="学生姓名" value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <label className="font-label text-label-md text-light-on-surface">年级
          <select className={field} aria-label="入学年级" value={String(gradeCode)} onChange={(event) => setGradeCode(Number(event.target.value))}>
            {grades.map((row) => <option key={row.code} value={row.code}>{row.label}</option>)}
          </select>
        </label>
        <label className="font-label text-label-md text-light-on-surface">班级（可选）
          <input className={field} aria-label="班级" value={className} onChange={(event) => setClassName(event.target.value)} />
        </label>
        <fieldset className="flex flex-wrap gap-gutter-sm border-0 p-0 m-0">
          <legend className="font-label text-label-md text-light-on-surface">学科</legend>
          {subjects.map((row) => (
            <label key={row.id} className="inline-flex items-center gap-gutter-xs font-label text-label-md text-light-on-surface">
              <input
                type="checkbox"
                aria-label={"入学学科 " + row.label}
                checked={picked.includes(row.id)}
                onChange={() => setPicked((current) => (current.includes(row.id) ? current.filter((id) => id !== row.id) : current.concat(row.id)))}
              />
              {row.label}
            </label>
          ))}
        </fieldset>
        <label className="font-label text-label-md text-light-on-surface">入学日期
          <input type="date" className={field} aria-label="入学日期" value={enrolledOn} onChange={(event) => setEnrolledOn(event.target.value)} />
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-gutter-sm">
        <button type="button" className={btnPrimary} disabled={busy} onClick={submit}>{submitLabel}</button>
      </div>
      {error ? <p className="font-body text-body-md text-light-error" role="status">{error}</p> : null}
    </div>
  );
}
