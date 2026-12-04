import { useEffect, useState, useSyncExternalStore } from "react";
import { call, callWithId } from "./auth.js";
import { AiAccuracyPanel } from "./ai_accuracy_panel.jsx";
import { BookImportPanel } from "./book_import_panel.jsx";
import { LayoutOverridePanel } from "./layout_override_panel.jsx";
import { LayoutTemplatePanel } from "./layout_template_panel.jsx";
import { focusAdminView, getAdminView, subscribeAdminView } from "./nav_state.js";
import { ShellNav } from "./shell_nav.jsx";
import { btnDangerOutline, btnOutline, btnPrimary, card, field, navOff, navOn } from "./ui_tone.js";

const MODULES = [
  ["all", "全部模块"],
  ["import", "整书导入"],
  ["template", "卷面模板画布"],
  ["override", "逐题排版复核"],
  ["accuracy", "AI 识别率对账"],
  ["people", "教师与学生授权"],
  ["audit", "会话与审计"],
];

const EMPTY = { username: "", secret: "", externalId: "", name: "", grade: "", subjectId: "", teacherId: "", studentId: "" };

export function AdminPage() {
  const [teachers, setTeachers] = useState([]);
  const [students, setStudents] = useState([]);
  const [grants, setGrants] = useState([]);
  const [audit, setAudit] = useState([]);
  const [errors, setErrors] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [userId, setUserId] = useState("");
  const [form, setForm] = useState(EMPTY);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState(null);
  const view = useSyncExternalStore(subscribeAdminView, getAdminView, getAdminView);
  const show = (id) => view === "all" || view === id;

  async function reload() {
    const [teacherRows, studentRows, grantRows, auditRows, errorRows, sessionRow, ownRows] = await Promise.all([
      call("/api/admin/teachers"),
      call("/api/admin/students"),
      call("/api/admin/grants"),
      call("/api/admin/audit"),
      call("/api/admin/errors"),
      call("/api/session"),
      call("/api/account/sessions"),
    ]);
    setTeachers(teacherRows.teachers || []);
    setStudents(studentRows.students || []);
    setGrants(grantRows.grants || []);
    setAudit(auditRows.events || []);
    setErrors(errorRows.errors || []);
    setUserId(sessionRow.user_id || "");
    setSessions(ownRows.sessions || []);
  }

  useEffect(() => {
    reload().catch(setError);
  }, []);

  function setField(key) {
    return (event) => setForm((current) => ({ ...current, [key]: event.target.value }));
  }

  async function write(path, body, clear) {
    setError(null);
    setNotice("");
    try {
      const result = await callWithId(path, { method: "POST", body: JSON.stringify(body) });
      setNotice("request_id " + (result.requestId || ""));
      if (clear) setForm((current) => ({ ...current, ...clear }));
      await reload();
    } catch (reason) {
      setError(reason);
    }
  }

  return (
    <main className="p-gutter-lg flex flex-col gap-gutter-lg bg-light-surface">
      <h1 className="font-headline text-headline-lg">管理</h1>
      <ShellNav label="管理模块">
        {MODULES.map(([id, label]) => (
          <button key={id} type="button" className={view === id ? navOn : navOff} aria-pressed={view === id} onClick={() => focusAdminView(id)}>
            {label}
          </button>
        ))}
      </ShellNav>
      {notice && <p className="note">{notice}</p>}
      {error && (
        <p className="error">
          {error.code}：{error.message}
          {error.request_id ? " " + error.request_id : ""}
        </p>
      )}
      {show("import") && <BookImportPanel onImported={() => reload().catch(setError)} />}
      {show("template") && <LayoutTemplatePanel />}
      {show("override") && <LayoutOverridePanel />}
      {show("accuracy") && <AiAccuracyPanel />}
      {show("people") && <>
      <section className={card}>
        <h2 className="font-headline text-headline-md">老师</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-gutter-sm">
        <label>用户名<input className={field} name="teacher-username" value={form.username} onChange={setField("username")} /></label>
        <label>口令<input className={field} name="teacher-secret" type="password" value={form.secret} onChange={setField("secret")} /></label>
        <label>老师编号<input className={field} name="teacher-id" value={form.teacherId} onChange={setField("teacherId")} /></label>
        </div>
        <div className="flex flex-wrap gap-gutter-sm">
        <button type="button" className={btnPrimary} onClick={() => write("/api/admin/teachers", { username: form.username, secret: form.secret }, { username: "", secret: "" })}>
          创建老师
        </button>
        <button type="button" className={btnOutline} onClick={() => write("/api/admin/teachers/" + form.teacherId + "/password", { secret: form.secret }, { secret: "" })}>
          重置口令
        </button>
        </div>
        <People rows={teachers} idKey="user_id" label={(row) => row.username + " · " + row.user_id + " · " + row.status} onDisable={(id) => write("/api/admin/teachers/" + id + "/disable", {})} onEnable={(id) => write("/api/admin/teachers/" + id + "/enable", {})} />
      </section>
      <section className={card}>
        <h2 className="font-headline text-headline-md">学生</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-gutter-sm">
        <label>学号<input className={field} name="student-external-id" value={form.externalId} onChange={setField("externalId")} /></label>
        <label>姓名（可选）<input className={field} name="student-name" value={form.name} onChange={setField("name")} /></label>
        <label>年级<input className={field} name="student-grade" value={form.grade} onChange={setField("grade")} /></label>
        <label>学科<input className={field} name="student-subject" value={form.subjectId} onChange={setField("subjectId")} /></label>
        </div>
        <button type="button" className={btnPrimary} onClick={() => write("/api/admin/students", { external_id: form.externalId, name: form.name.trim() ? form.name.trim() : null, grade: form.grade, subject_id: form.subjectId }, { externalId: "", name: "", grade: "", subjectId: "" })}>
          创建学生
        </button>
        <People rows={students} idKey="student_id" label={(row) => (row.external_id || "") + " · " + row.student_id + " · " + row.status} onArchive={(id) => write("/api/admin/students/" + id + "/archive", {})} />
      </section>
      <section className={card}>
        <h2 className="font-headline text-headline-md">授权</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-gutter-sm">
        <label>老师编号<input className={field} name="grant-teacher" value={form.teacherId} onChange={setField("teacherId")} /></label>
        <label>学生编号<input className={field} name="grant-student" value={form.studentId} onChange={setField("studentId")} /></label>
        <label>学科<input className={field} name="grant-subject" value={form.subjectId} onChange={setField("subjectId")} /></label>
        </div>
        <button type="button" className={btnPrimary} onClick={() => write("/api/admin/grants", { teacher_id: form.teacherId, student_id: form.studentId, subject_id: form.subjectId })}>
          授权
        </button>
        <ul className="list-none p-0 m-0">
          {grants.map((row) => (
            <li key={row.grant_id} className="flex flex-wrap items-center justify-between gap-gutter-sm py-gutter-sm border-b border-light-outline-variant">
              <span>{row.teacher_id} · {row.student_id} · {row.subject_id} · {row.revoked ? "已撤销" : "有效"}</span>
              {!row.revoked && (
                <button type="button" className={btnDangerOutline} onClick={() => write("/api/admin/grants/revoke", { teacher_id: row.teacher_id, student_id: row.student_id, subject_id: row.subject_id })}>
                  撤销
                </button>
              )}
            </li>
          ))}
        </ul>
      </section>
      </>}
      {show("audit") && <>
      <section className={card}>
        <h2 className="font-headline text-headline-md">活跃会话</h2>
        <ul>
          {sessions.map((row) => (
            <li key={row.issued_at + row.last_seen_at + row.ip_hash_prefix}>
              {row.issued_at} · {row.last_seen_at} · {row.ip_hash_prefix}
            </li>
          ))}
        </ul>
        <button type="button" className={btnDangerOutline} onClick={() => userId && write("/api/admin/users/" + userId + "/sessions/revoke", {})}>
          一键吊销
        </button>
      </section>
      <section className={card}>
        <h2 className="font-headline text-headline-md">审计与错误</h2>
        <button type="button" className={btnOutline} onClick={() => reload().catch(setError)}>刷新</button>
        <h3>审计</h3>
        <ul>
          {audit.map((row) => (
            <li key={row.request_id + row.action + row.occurred_at}>
              {row.action} · {row.outcome} · {row.request_id}
            </li>
          ))}
        </ul>
        <h3>错误</h3>
        <ul>
          {errors.map((row) => (
            <li key={row.request_id + row.event + row.time}>
              {row.event} · {row.outcome} · {row.request_id}
            </li>
          ))}
        </ul>
      </section>
      </>}
    </main>
  );
}

function People({ rows, idKey, label, onDisable, onEnable, onArchive }) {
  return (
    <ul className="list-none p-0 m-0">
      {rows.map((row) => {
        const id = row[idKey];
        return (
          <li key={id} className="flex flex-wrap items-center justify-between gap-gutter-sm py-gutter-sm border-b border-light-outline-variant">
            <span>{label(row)}</span>
            <span className="ml-auto flex flex-wrap justify-end gap-gutter-sm">
              {onDisable && <button type="button" className={btnDangerOutline} onClick={() => onDisable(id)}>停用</button>}
              {onEnable && <button type="button" className={btnOutline} onClick={() => onEnable(id)}>启用</button>}
              {onArchive && <button type="button" className={btnDangerOutline} onClick={() => onArchive(id)}>归档</button>}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
