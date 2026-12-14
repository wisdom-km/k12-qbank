import { useEffect, useState } from "react";
import { gradeChoices, isoToday, loadAcademic, loadEnabledSubjects, maxGradeOf } from "./academic_subjects.js";
import { SubjectPicker } from "./subject_picker.jsx";
import { btnOutline, btnPrimary } from "./ui_tone.js";

const createField = "w-full h-11 px-gutter-sm rounded bg-light-surface-container-low border border-light-outline-variant font-body text-body-md text-light-on-surface";

function freshKey() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  return "op-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
}

export function StudentCreateForm({ onCreate, submitLabel = "创建学生", onCancel, unknown = false }) {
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
  const [operationKey, setOperationKey] = useState(freshKey);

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
        operation_key: operationKey,
      });
      if (ok) {
        setName("");
        setExternalId("");
        setClassName("");
        setEnrolledOn(isoToday());
        setOperationKey(freshKey());
      }
    } finally {
      setBusy(false);
    }
  }

  const grades = gradeChoices(maxGrade);

  return (
    <div className="flex flex-col gap-gutter-md">
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-md items-start">
        <label className="w-full font-label text-label-md text-light-on-surface">
          <span className="w-full flex items-center justify-between gap-2">
            <span>学号</span>
            <span className="font-label text-label-sm text-light-on-surface-variant">留空则自动生成</span>
          </span>
          <input className={createField} aria-label="学号" placeholder="留空则自动生成" value={externalId} onChange={(event) => setExternalId(event.target.value)} />
        </label>
        <label className="w-full font-label text-label-md text-light-on-surface">
          <span className="w-full flex items-center justify-between gap-2"><span>姓名（可选）</span></span>
          <input className={createField} aria-label="学生姓名" placeholder="请输入学生姓名" value={name} onChange={(event) => setName(event.target.value)} />
        </label>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-gutter-md items-start">
        <label className="w-full font-label text-label-md text-light-on-surface">年级
          <select className={createField} aria-label="入学年级" value={String(gradeCode)} onChange={(event) => setGradeCode(Number(event.target.value))}>
            {grades.map((row) => <option key={row.code} value={row.code}>{row.label}</option>)}
          </select>
        </label>
        <label className="w-full font-label text-label-md text-light-on-surface">班级（可选）
          <input className={createField} aria-label="班级" placeholder="如：1班" value={className} onChange={(event) => setClassName(event.target.value)} />
        </label>
        <label className="w-full font-label text-label-md text-light-on-surface">入学日期
          <input type="date" className={createField} aria-label="入学日期" value={enrolledOn} onChange={(event) => setEnrolledOn(event.target.value)} />
        </label>
      </div>
      <div className="w-full">
        <SubjectPicker subjects={subjects} value={picked} onChange={setPicked} label="入学学科" />
      </div>
      <div className="pt-gutter-sm border-t border-light-outline-variant/60 flex flex-wrap items-center gap-gutter-sm">
        <button type="button" className={btnPrimary} disabled={busy} onClick={submit}>{submitLabel}</button>
        {unknown ? <button type="button" className={btnOutline} disabled={busy} onClick={submit}>安全重试</button> : null}
        {onCancel ? <button type="button" className={btnOutline} onClick={onCancel}>返回名册列表</button> : null}
      </div>
      {error ? <p className="font-body text-body-md text-light-error" role="status">{error}</p> : null}
    </div>
  );
}
