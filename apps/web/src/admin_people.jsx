import { useState } from "react";
import { btnDangerOutline, btnOutline, btnPrimary, field } from "./ui_tone.js";

const pillOn = "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-success-container text-on-success-container font-label text-label-sm whitespace-nowrap";
const pillOff = "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-light-surface-container text-light-on-surface-variant font-label text-label-sm whitespace-nowrap";
const pillErr = "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-light-error-container text-light-error font-label text-label-sm whitespace-nowrap";

export function tone(text) {
  if (text === "active" || text === "ok" || text === "有效") return pillOn;
  if (text === "err" || text === "error") return pillErr;
  return pillOff;
}

export function TeacherList({ rows, onDisable, onEnable, onReset, onKick }) {
  return (
    <ul className="list-none p-0 m-0">
      {rows.map((row) => (
        <TeacherRow key={row.user_id} row={row} onDisable={onDisable} onEnable={onEnable} onReset={onReset} onKick={onKick} />
      ))}
    </ul>
  );
}

function TeacherRow({ row, onDisable, onEnable, onReset, onKick }) {
  const [open, setOpen] = useState(false);
  const [secret, setSecret] = useState("");
  const [fault, setFault] = useState("");
  const id = row.user_id;

  async function save() {
    setFault("");
    if (!passwordOk(secret)) {
      setFault("密码至少 10 位，并同时包含字母和数字");
      return;
    }
    await onReset(id, secret);
    setSecret("");
    setOpen(false);
  }

  function kick() {
    if (window.confirm("确定强制下线这位老师？")) onKick(id);
  }

  return (
    <li className="flex flex-col gap-gutter-sm py-gutter-sm border-b border-light-outline-variant">
      <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
        <span>{row.username + " · " + row.user_id + " · " + row.status}</span>
        <span className="ml-auto flex flex-wrap justify-end gap-gutter-sm">
          <button type="button" className={btnDangerOutline} onClick={() => onDisable(id)}>停用</button>
          <button type="button" className={btnOutline} onClick={() => onEnable(id)}>启用</button>
          <button type="button" className={btnOutline} onClick={() => setOpen((value) => !value)}>重置密码</button>
          <button type="button" className={btnDangerOutline} onClick={kick}>强制下线</button>
        </span>
      </div>
      {open ? (
        <div className="flex flex-wrap items-end gap-gutter-sm">
          <label>新密码
            <input className={field} type="password" aria-label={"重置密码 " + row.username} value={secret} onChange={(event) => setSecret(event.target.value)} />
          </label>
          <button type="button" className={btnPrimary} onClick={save}>确认保存</button>
        </div>
      ) : null}
      {fault ? <p className="font-body text-body-md text-light-error">{fault}</p> : null}
    </li>
  );
}

export function StudentList({ rows, onArchive, onSave }) {
  return (
    <ul className="list-none p-0 m-0">
      {rows.map((row) => (
        <StudentRow key={row.student_id} row={row} onArchive={onArchive} onSave={onSave} />
      ))}
    </ul>
  );
}

function StudentRow({ row, onArchive, onSave }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(() => draftOf(row));

  function setField(key) {
    return (event) => setDraft((current) => ({ ...current, [key]: event.target.value }));
  }

  return (
    <li className="flex flex-col gap-gutter-sm py-gutter-sm border-b border-light-outline-variant">
      <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
        <span className="min-w-0 flex flex-wrap items-center gap-gutter-xs">
          <span>{studentBits(row)}</span>
          {row.status ? <span className={tone(row.status)}>{row.status}</span> : null}
          <span className="font-mono text-label-sm text-light-on-surface-variant">{row.student_id}</span>
        </span>
        <span className="ml-auto flex flex-wrap justify-end gap-gutter-sm">
          <button type="button" className={btnOutline} onClick={() => { setDraft(draftOf(row)); setOpen((value) => !value); }}>编辑</button>
          <button type="button" className={btnDangerOutline} onClick={() => onArchive(row.student_id)}>归档</button>
        </span>
      </div>
      {open ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-gutter-sm">
          <label>学号<input className={field} aria-label={"编辑学号 " + row.student_id} value={draft.external_id} onChange={setField("external_id")} /></label>
          <label>姓名<input className={field} aria-label={"编辑姓名 " + row.student_id} value={draft.name} onChange={setField("name")} /></label>
          <label>年级<input className={field} aria-label={"编辑年级 " + row.student_id} value={draft.grade} onChange={setField("grade")} /></label>
          <label>班级<input className={field} aria-label={"编辑班级 " + row.student_id} value={draft.class_name} onChange={setField("class_name")} /></label>
          <label>学科<input className={field} aria-label={"编辑学科 " + row.student_id} value={draft.subject_id} onChange={setField("subject_id")} /></label>
          <button type="button" className={btnPrimary} onClick={() => onSave(row.student_id, draft)}>保存学生</button>
        </div>
      ) : null}
    </li>
  );
}

function draftOf(row) {
  return {
    external_id: row.external_id || "",
    name: row.name || "",
    grade: row.grade || "",
    class_name: row.class_name || "",
    subject_id: row.subject_id || "",
  };
}

function studentBits(row) {
  return [row.external_id || "", row.name || "", row.grade || "", row.class_name || "", row.subject_id || ""].filter((part) => String(part).trim()).join(" · ");
}

function passwordOk(value) {
  return value.length >= 10 && /[A-Za-z]/.test(value) && /\d/.test(value);
}
