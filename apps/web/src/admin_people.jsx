import { useState } from "react";
import { SUBJECTS } from "./admin_labels.js";
import { formatBeijingTime } from "./time_format.js";
import { btnDangerOutline, btnOutline, btnPrimary, field } from "./ui_tone.js";

const rowBtn = "h-10 min-h-10 px-gutter-sm inline-flex items-center justify-center whitespace-nowrap rounded border border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface font-label text-label-md";
const rowDanger = "h-10 min-h-10 px-gutter-sm inline-flex items-center justify-center whitespace-nowrap rounded border border-light-error bg-light-surface-container-lowest text-light-error font-label text-label-md";
const rowSelect = "h-10 w-auto min-w-[9rem] px-gutter-sm rounded bg-light-surface-container-low border border-light-outline-variant font-label text-label-md";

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
    const saved = await onReset(id, secret);
    if (saved === false) return;
    setSecret("");
    setOpen(false);
  }

  function kick() {
    if (window.confirm("确定强制下线这位老师？")) onKick(id);
  }

  return (
    <li className="flex flex-col gap-gutter-sm py-gutter-sm border-b border-light-outline-variant">
      <div className="flex flex-wrap items-center gap-gutter-sm">
        <span className="inline-flex items-center gap-2 min-w-0" title={id}>
          <span className="font-body text-body-md">{row.username}</span>
          <span className={tone(row.status)}>{row.status === "active" ? "在用" : "已停用"}</span>
        </span>
        <label className="inline-flex flex-row items-center gap-2 h-10 font-label text-label-md text-light-on-surface whitespace-nowrap">名册范围
          <select className={rowSelect} aria-label={"名册范围 " + row.username} value={row.student_roster_scope || "none"} onChange={(event) => onPermissions && onPermissions(id, event.target.value, Boolean(row.can_view_all_subjects))}>
            <option value="none">无</option>
            <option value="own">仅管自己名下</option>
            <option value="school">教务专员管全校</option>
          </select>
        </label>
        <label className="inline-flex flex-row items-center gap-2 h-10 font-label text-label-md text-light-on-surface whitespace-nowrap">
          <input type="checkbox" aria-label={"跨科只读 " + row.username} checked={Boolean(row.can_view_all_subjects)} onChange={(event) => onPermissions && onPermissions(id, row.student_roster_scope || "none", event.target.checked)} />
          跨科只读
        </label>
        <span className="ml-auto inline-flex items-center gap-gutter-sm h-10">
          {row.status === "disabled" ? (
            <button type="button" className={rowBtn} onClick={() => onEnable(id)}>启用</button>
          ) : (
            <button type="button" className={rowDanger} onClick={() => window.confirm("停用后，" + row.username + " 会立即下线并且不能登录。确定停用？") && onDisable(id)}>停用</button>
          )}
          <button type="button" className={rowBtn} onClick={() => setOpen((value) => !value)}>重置密码</button>
          <button type="button" className={rowDanger} onClick={kick}>强制下线</button>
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
        <span className="min-w-0 flex flex-wrap items-center gap-gutter-xs" title={row.student_id}>
          <span>{studentBits(row, grade)}</span>
          {row.graduated ? <span className={tone("graduated")}>已毕业</span> : null}
          {tags.map((id) => <span key={id} className={tone(id)}>{subjectText(id)}</span>)}
          {row.status ? <span className={tone(row.status)}>{STATUS_TEXT[row.status] || row.status}</span> : null}
        </span>
        <span className="ml-auto flex flex-wrap justify-end gap-gutter-sm">
          {archived ? null : <button type="button" className={btnOutline} onClick={() => { setDraft(draftOf(row)); setOpen((value) => !value); }}>编辑</button>}
          {archived ? <button type="button" className={btnPrimary} onClick={() => onReactivate && onReactivate(row.student_id)}>一键复学</button> : <button type="button" className={btnDangerOutline} onClick={() => window.confirm("归档「" + studentBits(row, grade) + "」？会撤销老师授权，并停用学生账号。") && onArchive(row.student_id)}>归档</button>}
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

export function subjectText(id) {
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
  const kind = label || event.event_type;
  return [kind, event.grade_label, event.class_name, formatBeijingTime(event.occurred_at)].filter((part) => String(part || "").trim()).join(" · ");
}

const STATUS_TEXT = { active: "在读", archived: "已休学归档", graduated: "已毕业" };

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
