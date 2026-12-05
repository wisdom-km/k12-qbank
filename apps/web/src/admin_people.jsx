import { useState } from "react";
import { SUBJECTS } from "./admin_labels.js";
import { btnDangerOutline, btnOutline, btnPrimary, field } from "./ui_tone.js";

const pillOn = "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-success-container text-on-success-container font-label text-label-sm whitespace-nowrap";
const pillOff = "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-light-surface-container text-light-on-surface-variant font-label text-label-sm whitespace-nowrap";
const pillErr = "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-light-error-container text-light-error font-label text-label-sm whitespace-nowrap";

export function tone(text) {
  if (text === "active" || text === "ok" || text === "有效") return pillOn;
  if (text === "err" || text === "error") return pillErr;
  return pillOff;
}

export function TeacherList({ rows, onDisable, onEnable, onReset, onKick, onPermissions }) {
  return (
    <ul className="list-none p-0 m-0">
      {rows.map((row) => (
        <TeacherRow key={row.user_id} row={row} onDisable={onDisable} onEnable={onEnable} onReset={onReset} onKick={onKick} onPermissions={onPermissions} />
      ))}
    </ul>
  );
}

function TeacherRow({ row, onDisable, onEnable, onReset, onKick, onPermissions }) {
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
        <label className="font-label text-label-md text-light-on-surface">名册范围
          <select className={field} aria-label={"名册范围 " + row.username} value={row.student_roster_scope || "none"} onChange={(event) => onPermissions && onPermissions(id, event.target.value, Boolean(row.can_view_all_subjects))}>
            <option value="none">无</option>
            <option value="own">仅管自己名下</option>
            <option value="school">教务专员管全校</option>
          </select>
        </label>
        <label className="inline-flex items-center gap-gutter-xs font-label text-label-md text-light-on-surface">
          <input type="checkbox" aria-label={"跨科只读 " + row.username} checked={Boolean(row.can_view_all_subjects)} onChange={(event) => onPermissions && onPermissions(id, row.student_roster_scope || "none", event.target.checked)} />
          跨科只读
        </label>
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

export function StudentList({ rows, onArchive, onSave, onReactivate, onEvents, archived = false }) {
  return (
    <ul className="list-none p-0 m-0">
      {rows.map((row) => (
        <StudentRow key={row.student_id} row={row} archived={archived} onArchive={onArchive} onSave={onSave} onReactivate={onReactivate} onEvents={onEvents} />
      ))}
    </ul>
  );
}

function StudentRow({ row, archived, onArchive, onSave, onReactivate, onEvents }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(() => draftOf(row));
  const [eventsOpen, setEventsOpen] = useState(false);
  const [events, setEvents] = useState(null);
  const [eventFault, setEventFault] = useState("");
  const tags = subjectTags(row);
  const grade = row.grade_label || row.grade || "";

  function setField(key) {
    return (event) => setDraft((current) => ({ ...current, [key]: event.target.value }));
  }

  async function toggleEvents() {
    const next = !eventsOpen;
    setEventsOpen(next);
    setEventFault("");
    if (!next || events || !onEvents) return;
    try {
      const body = await onEvents(row.student_id);
      setEvents((body && body.events) || []);
    } catch (reason) {
      setEvents([]);
      setEventFault(reason && reason.message ? reason.message : "学籍流水没有载入");
    }
  }

  return (
    <li className="flex flex-col gap-gutter-sm py-gutter-sm border-b border-light-outline-variant">
      <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
        <span className="min-w-0 flex flex-wrap items-center gap-gutter-xs">
          <span>{studentBits(row, grade)}</span>
          {row.graduated ? <span className={tone("graduated")}>已毕业</span> : null}
          {tags.map((id) => <span key={id} className={tone(id)}>{subjectText(id)}</span>)}
          {row.status ? <span className={tone(row.status)}>{row.status}</span> : null}
          <span className="font-mono text-label-sm text-light-on-surface-variant">{row.student_id}</span>
        </span>
        <span className="ml-auto flex flex-wrap justify-end gap-gutter-sm">
          {archived ? null : <button type="button" className={btnOutline} onClick={() => { setDraft(draftOf(row)); setOpen((value) => !value); }}>编辑</button>}
          {archived ? <button type="button" className={btnPrimary} onClick={() => onReactivate && onReactivate(row.student_id)}>一键复学</button> : <button type="button" className={btnDangerOutline} onClick={() => onArchive(row.student_id)}>归档</button>}
          <button type="button" className={btnOutline} onClick={toggleEvents}>学籍流水</button>
        </span>
      </div>
      {eventsOpen ? <EventList events={events} fault={eventFault} /> : null}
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

function studentBits(row, grade) {
  return [row.external_id || "", row.name || "", grade || "", row.class_name || ""].filter((part) => String(part).trim()).join(" · ");
}

function subjectTags(row) {
  if (Array.isArray(row.subject_ids) && row.subject_ids.length) return row.subject_ids.map(String);
  if (row.subject_id) return [String(row.subject_id)];
  return [];
}

function subjectText(id) {
  const found = SUBJECTS.find(([code]) => code === id);
  return found ? found[1] : id;
}

function EventList({ events, fault }) {
  return (
    <div className="flex flex-col gap-gutter-xs">
      {fault ? <p className="font-body text-body-md text-light-error">{fault}</p> : null}
      <ul className="list-none p-0 m-0" aria-label="学籍流水">
        {(events || []).map((event) => (
          <li key={event.event_id || event.event_type + event.occurred_at} className="font-body text-body-md text-light-on-surface">
            {eventLine(event)}
          </li>
        ))}
        {events && events.length === 0 ? <li className="font-body text-body-md text-light-on-surface-variant">还没有学籍流水</li> : null}
      </ul>
    </div>
  );
}

function eventLine(event) {
  const label = EVENT_LABEL[event.event_type];
  const kind = label ? label + " " + event.event_type : event.event_type;
  return [kind, event.grade_label, event.class_name, event.occurred_at].filter((part) => String(part || "").trim()).join(" · ");
}

const EVENT_LABEL = {
  enrolled: "入学",
  class_changed: "换班",
  grade_adjusted: "调级",
  archived: "休学归档",
  reactivated: "复学",
};

function passwordOk(value) {
  return value.length >= 10 && /[A-Za-z]/.test(value) && /\d/.test(value);
}
