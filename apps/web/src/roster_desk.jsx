import { useEffect, useState, useSyncExternalStore } from "react";
import { gradeChoices, loadAcademic, loadEnabledSubjects, maxGradeOf, pairsFrom, subjectIdsOf, subjectLabel } from "./academic_subjects.js";
import { call, getSession, subscribe } from "./auth.js";
import { Icon } from "./icons.jsx";
import { RosterImportCard } from "./roster_import_card.jsx";
import { StudentCreateForm } from "./student_create_form.jsx";
import { formatBeijingTime } from "./time_format.js";
import { btnDangerOutline, btnOutline, btnPrimary, field } from "./ui_tone.js";

const section = "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-sm";
const tabOn = "min-h-11 px-gutter-md rounded-full bg-light-primary text-light-on-primary font-label text-label-md whitespace-nowrap";
const tabOff = "min-h-11 px-gutter-md rounded-full bg-light-surface-container text-light-on-surface font-label text-label-md whitespace-nowrap";
const chip = "inline-flex px-gutter-sm py-gutter-xs rounded-full bg-light-secondary-container text-light-on-secondary-container font-label text-label-sm";
const chipMuted = "inline-flex px-gutter-sm py-gutter-xs rounded-full bg-light-surface-container text-light-on-surface-variant font-label text-label-sm";

export function RosterDesk({ onChanged, view = "list", onChangeView }) {
  const session = useSyncExternalStore(subscribe, getSession, getSession);
  const [academic, setAcademic] = useState(null);
  const [subjects, setSubjects] = useState([]);
  const [active, setActive] = useState([]);
  const [archived, setArchived] = useState([]);
  const [tab, setTab] = useState("active");
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [refreshOnly, setRefreshOnly] = useState(false);

  const scope = (academic && academic.student_roster_scope) || (session && session.student_roster_scope) || "none";
  const role = (academic && academic.role) || (session && session.role) || "";
  const canWrite = role === "admin" || scope === "own" || scope === "school";
  const canImport = role === "admin" || scope === "school";
  const panel = view === "create" && canWrite ? "create" : view === "import" && canImport ? "import" : "list";
  const cap = academic ? maxGradeOf(academic) : 12;
  const shown = (tab === "archived" ? archived : active).filter((row) => matchesQuery(row, query));

  useEffect(() => {
    let live = true;
    loadAcademic()
      .then((body) => {
        if (!live) return;
        setAcademic(body || {});
        const rows = pairsFrom(body);
        if (rows.length) setSubjects(rows);
      })
      .catch(() => {
        if (live) setAcademic(null);
      });
    loadEnabledSubjects().then((rows) => {
      if (live && rows.length) setSubjects(rows);
    });
    call("/api/students?status=active")
      .then((body) => {
        if (live) setActive(Array.isArray(body.students) ? body.students : []);
      })
      .catch(() => {
        if (!live) return;
        setActive([]);
        setError("在读名册暂时读不到");
      });
    call("/api/students?status=archived")
      .then((body) => {
        if (live) setArchived(Array.isArray(body.students) ? body.students : []);
      })
      .catch(() => {
        if (live) setError("已休学名册暂时读不到");
      });
    return () => {
      live = false;
    };
  }, []);

  async function refresh() {
    const activeBody = await call("/api/students?status=active");
    setActive(Array.isArray(activeBody.students) ? activeBody.students : []);
    const archivedBody = await call("/api/students?status=archived");
    setArchived(Array.isArray(archivedBody.students) ? archivedBody.students : []);
    if (onChanged) onChanged();
  }

  async function createStudent(body) {
    setNotice("");
    setError("");
    setRefreshOnly(false);
    let created;
    try {
      created = await call("/api/students", { method: "POST", body: JSON.stringify(body) });
    } catch (reason) {
      if (!reason || !reason.status) {
        setNotice("提交结果未知，请先点击刷新名册核对，或点击安全重试（不会重复分配学号）");
        return false;
      }
      setError(reason.message ? reason.message : "新增失败");
      return false;
    }
    const external = created && created.external_id ? String(created.external_id) : "";
    const line = "学生已新增（学号：" + external + "）";
    if (created && created.student_id) {
      setActive((rows) => (rows.some((row) => row.student_id === created.student_id) ? rows : [created, ...rows]));
    }
    try {
      await refresh();
      setNotice(line);
      if (onChangeView) onChangeView("list");
      return true;
    } catch (reason) {
      setNotice(line + "，但名册列表暂时刷新失败");
      setRefreshOnly(true);
      return true;
    }
  }

  async function refreshList() {
    setError("");
    try {
      await refresh();
      setRefreshOnly(false);
      if (onChangeView) onChangeView("list");
    } catch (reason) {
      setRefreshOnly(true);
    }
  }

  if (panel === "create") {
    return (
      <section className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-lg flex flex-col gap-gutter-md" aria-label="新增学生">
        <h2 className="font-headline text-headline-md text-light-on-surface">新增学生</h2>
        <p className="font-body text-body-md text-light-on-surface-variant">填写基础学籍与入学学科，保存后可在名册列表查看与授权</p>
        {notice ? <p className="font-body text-body-md text-success" role="status">{notice}</p> : null}
        {error ? <p className="font-body text-body-md text-light-error" role="status">{error}</p> : null}
        {refreshOnly ? <button type="button" className={btnOutline} onClick={refreshList}>仅刷新列表</button> : null}
        <StudentCreateForm
          onCreate={createStudent}
          submitLabel="新增学生"
          onCancel={() => onChangeView && onChangeView("list")}
          unknown={notice.indexOf("提交结果未知") >= 0}
        />
      </section>
    );
  }

  if (panel === "import") {
    return <RosterImportCard onImported={() => refresh()} />;
  }

  return (
    <section className={section} aria-label="学生名册">
      {notice ? <p className="font-body text-body-md text-success" role="status">{notice}</p> : null}
      {error ? <p className="font-body text-body-md text-light-error" role="status">{error}</p> : null}
      <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
        <div role="tablist" aria-label="名册状态" className="inline-flex flex-wrap gap-gutter-xs">
          <button type="button" role="tab" aria-selected={tab === "active"} className={tab === "active" ? tabOn : tabOff} onClick={() => setTab("active")}>在读学生 ({active.length})</button>
          <button type="button" role="tab" aria-selected={tab === "archived"} className={tab === "archived" ? tabOn : tabOff} onClick={() => setTab("archived")}>已休学归档 ({archived.length})</button>
        </div>
        <label className="min-w-[12rem] flex-1 max-w-sm">
          <span className="sr-only">搜学号、姓名或班级</span>
          <input className={field} aria-label="搜学号、姓名或班级" placeholder="搜学号、姓名或班级" value={query} onChange={(event) => setQuery(event.target.value)} />
        </label>
      </div>
      <ul className="list-none p-0 m-0" aria-label={tab === "archived" ? "已休学学生" : "在读学生"}>
        {shown.map((row) => (
          <RosterRow key={row.student_id} row={row} subjects={subjects} maxGrade={cap} canWrite={canWrite} archived={tab === "archived"} onChanged={refresh} onNote={setNotice} onError={setError} />
        ))}
        {shown.length === 0 ? <li className="font-body text-body-md text-light-on-surface-variant py-gutter-sm">没有匹配的学生</li> : null}
      </ul>
    </section>
  );
}

function RosterRow({ row, subjects, maxGrade, canWrite, archived, onChanged, onNote, onError }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(() => draftOf(row));
  const [eventsOpen, setEventsOpen] = useState(false);
  const [events, setEvents] = useState(null);
  const [eventFault, setEventFault] = useState("");
  const ids = subjectIdsOf(row);
  const grade = row.grade_label || row.grade || "未填年级";

  async function save() {
    const body = changedBody(row, draft);
    if (!Object.keys(body).length) {
      onNote("没有需要保存的改动");
      return;
    }
    onError("");
    try {
      await call("/api/students/" + row.student_id, { method: "PUT", body: JSON.stringify(body) });
      onNote("学生已保存");
      setOpen(false);
      await onChanged();
    } catch (reason) {
      onError(reason && reason.message ? reason.message : "保存失败");
    }
  }

  async function archive() {
    if (!window.confirm("归档「" + [row.external_id, row.name].filter(Boolean).join(" · ") + "」？会撤销老师授权，并停用学生账号。")) return;
    onError("");
    try {
      await call("/api/students/" + row.student_id + "/archive", { method: "POST", body: "{}" });
      onNote("已休学归档");
      await onChanged();
    } catch (reason) {
      onError(reason && reason.message ? reason.message : "归档失败");
    }
  }

  async function reactivate() {
    onError("");
    try {
      await call("/api/students/" + row.student_id + "/reactivate", { method: "POST", body: "{}" });
      onNote("已复学");
      await onChanged();
    } catch (reason) {
      onError(reason && reason.message ? reason.message : "复学失败");
    }
  }

  async function toggleEvents() {
    const next = !eventsOpen;
    setEventsOpen(next);
    setEventFault("");
    if (!next || events) return;
    try {
      const body = await call("/api/students/" + row.student_id + "/enrollment-events");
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
          <span className="font-body text-body-md">{[row.external_id, row.name, grade, row.class_name].filter((part) => String(part || "").trim()).join(" · ")}</span>
          {row.graduated ? <span className={chipMuted}>已毕业</span> : null}
          {ids.map((id) => <span key={id} className={chip}>{subjectLabel(id, subjects)}</span>)}
          <span className={row.status === "active" ? chip : chipMuted}>{statusText(row.status)}</span>
        </span>
        <span className="ml-auto flex flex-wrap justify-end gap-gutter-sm">
          {canWrite && !archived ? <button type="button" className={btnOutline} onClick={() => { setDraft(draftOf(row)); setOpen((value) => !value); }}>编辑</button> : null}
          {canWrite && archived ? <button type="button" className={btnPrimary} onClick={reactivate}><Icon name="restore" />一键复学</button> : null}
          {canWrite && !archived ? <button type="button" className={btnDangerOutline} onClick={archive}><Icon name="archive" />休学归档</button> : null}
          <button type="button" className={btnOutline} onClick={toggleEvents}>学籍流水</button>
        </span>
      </div>
      {eventsOpen ? <EventList events={events} fault={eventFault} /> : null}
      {open && canWrite ? <EditForm row={row} draft={draft} setDraft={setDraft} subjects={subjects} maxGrade={maxGrade} onSave={save} /> : null}
    </li>
  );
}

function EventList({ events, fault }) {
  return (
    <div className="flex flex-col gap-gutter-xs">
      {fault ? <p className="font-body text-body-md text-light-error">{fault}</p> : null}
      <ul className="list-none p-0 m-0" aria-label="学籍流水">
        {(events || []).map((event) => (
          <li key={event.event_id || event.event_type + String(event.occurred_at || "")} className="font-body text-body-md text-light-on-surface">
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
  return [kind, event.grade_label, event.class_name, formatBeijingTime(event.occurred_at)].filter((part) => String(part || "").trim()).join(" · ");
}

const EVENT_LABEL = {
  enrolled: "入学",
  class_changed: "换班",
  grade_adjusted: "调级",
  archived: "休学归档",
  reactivated: "复学",
};

function EditForm({ row, draft, setDraft, subjects, maxGrade, onSave }) {
  const grades = gradeChoices(maxGrade);

  function toggleSubject(id) {
    setDraft((current) => {
      const has = current.subject_ids.includes(id);
      const next = has ? current.subject_ids.filter((item) => item !== id) : current.subject_ids.concat(id);
      if (!next.length) return current;
      return { ...current, subject_ids: next };
    });
  }

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm items-start">
      <label className="font-label text-label-md">姓名
        <input className={field} aria-label={"名册姓名 " + row.student_id} value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} />
      </label>
      <label className="font-label text-label-md">班级
        <input className={field} aria-label={"名册班级 " + row.student_id} value={draft.class_name} onChange={(event) => setDraft({ ...draft, class_name: event.target.value })} />
      </label>
      <label className="font-label text-label-md">入学日期
        <input type="date" className={field} aria-label={"名册入学日期 " + row.student_id} value={draft.enrolled_on} onChange={(event) => setDraft({ ...draft, enrolled_on: event.target.value })} />
      </label>
      <label className="font-label text-label-md">调级/蹲级
        <select className={field} aria-label={"调级蹲级 " + row.student_id} value={draft.target_grade_code} onChange={(event) => setDraft({ ...draft, target_grade_code: event.target.value })}>
          <option value="">不调整</option>
          {grades.map((item) => <option key={item.code} value={item.code}>{item.label}</option>)}
        </select>
      </label>
      <fieldset className="flex flex-wrap gap-gutter-sm border-0 p-0 m-0 sm:col-span-2">
        <legend className="font-label text-label-md">学科</legend>
        {subjects.map((item) => (
          <label key={item.id} className="inline-flex items-center gap-gutter-xs font-label text-label-md">
            <input type="checkbox" aria-label={"名册学科 " + item.label + " " + row.student_id} checked={draft.subject_ids.includes(item.id)} onChange={() => toggleSubject(item.id)} />
            {item.label}
          </label>
        ))}
      </fieldset>
      <div className="sm:col-span-2 flex flex-wrap items-center gap-gutter-sm">
        <label className="inline-flex items-center gap-gutter-xs font-label text-label-md">
          <input type="checkbox" aria-label={"自动升学 " + row.student_id} checked={draft.auto_promote} onChange={(event) => setDraft({ ...draft, auto_promote: event.target.checked })} />
          自动升学
        </label>
        <button type="button" className={btnPrimary} onClick={onSave}>保存修改</button>
      </div>
    </div>
  );
}

function draftOf(row) {
  return {
    name: row.name || "",
    class_name: row.class_name || "",
    subject_ids: subjectIdsOf(row),
    auto_promote: row.auto_promote !== false,
    target_grade_code: "",
    enrolled_on: row.enrolled_on || "",
  };
}

function changedBody(origin, draft) {
  const body = {};
  const name = draft.name.trim();
  if (name !== String(origin.name || "").trim()) body.name = name;
  const className = draft.class_name.trim();
  if (className !== String(origin.class_name || "").trim()) body.class_name = className;
  const originSubjects = subjectIdsOf(origin);
  if (!sameList(draft.subject_ids, originSubjects)) body.subject_ids = draft.subject_ids.slice();
  const originAuto = origin.auto_promote !== false;
  if (Boolean(draft.auto_promote) !== originAuto) body.auto_promote = Boolean(draft.auto_promote);
  if (draft.target_grade_code) body.target_grade_code = Number(draft.target_grade_code);
  if ((draft.enrolled_on || "") !== String(origin.enrolled_on || "")) body.enrolled_on = draft.enrolled_on;
  return body;
}

function sameList(left, right) {
  if (left.length !== right.length) return false;
  for (let index = 0; index < left.length; index += 1) {
    if (left[index] !== right[index]) return false;
  }
  return true;
}

function matchesQuery(row, query) {
  const needle = String(query || "").trim().toLowerCase();
  if (!needle) return true;
  const hay = [row.external_id, row.name, row.class_name].map((part) => String(part || "").toLowerCase()).join(" ");
  return hay.includes(needle);
}

function statusText(status) {
  if (status === "active") return "在读";
  if (status === "archived") return "已休学归档";
  return status || "";
}
