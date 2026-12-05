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

const EMPTY = { username: "", secret: "", externalId: "", name: "", grade: "", className: "", subjectId: "", teacherId: "", studentId: "" };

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
    <main className="max-w-6xl w-full mx-auto p-gutter-lg flex flex-col gap-gutter-lg bg-light-surface">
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
        <label>账号<input className={field} name="teacher-username" value={form.username} onChange={setField("username")} /></label>
        <label>密码<input className={field} name="teacher-secret" type="password" value={form.secret} onChange={setField("secret")} /></label>
        <label>老师编号<input className={field} name="teacher-id" value={form.teacherId} onChange={setField("teacherId")} /></label>
        </div>
        <div className="flex flex-wrap gap-gutter-sm">
        <button type="button" className={btnPrimary} onClick={() => write("/api/admin/teachers", { username: form.username, secret: form.secret }, { username: "", secret: "" })}>
          创建老师
        </button>
        <button type="button" className={btnOutline} onClick={() => write("/api/admin/teachers/" + form.teacherId + "/password", { secret: form.secret }, { secret: "" })}>
          重置密码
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
        <label>班级（可选）<input className={field} name="student-class" value={form.className} onChange={setField("className")} /></label>
        <label>学科<input className={field} name="student-subject" value={form.subjectId} onChange={setField("subjectId")} /></label>
        </div>
        <div className="flex flex-wrap items-center gap-gutter-sm">
          <button type="button" className={btnPrimary} onClick={() => write("/api/admin/students", { external_id: form.externalId, name: form.name.trim() ? form.name.trim() : null, grade: form.grade, class_name: form.className.trim(), subject_id: form.subjectId }, { externalId: "", name: "", grade: "", className: "", subjectId: "" })}>
            创建学生
          </button>
        </div>
        <People rows={students} idKey="student_id" label={studentBits} statusText={(row) => row.status || ""} quiet={(row) => row.student_id || ""} onArchive={(id) => write("/api/admin/students/" + id + "/archive", {})} />
      </section>
      <section className={card}>
        <h2 className="font-headline text-headline-md">授权</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-gutter-sm">
        <label>老师编号<input className={field} name="grant-teacher" value={form.teacherId} onChange={setField("teacherId")} /></label>
        <label>学生编号<input className={field} name="grant-student" value={form.studentId} onChange={setField("studentId")} /></label>
        <label>学科<input className={field} name="grant-subject" value={form.subjectId} onChange={setField("subjectId")} /></label>
        </div>
        <div className="flex flex-wrap items-center gap-gutter-sm">
          <button type="button" className={btnPrimary} onClick={() => write("/api/admin/grants", { teacher_id: form.teacherId, student_id: form.studentId, subject_id: form.subjectId })}>
            授权
          </button>
        </div>
        <ul className="list-none p-0 m-0">
          {grants.map((row) => {
            const teacher = teachers.find((item) => item.user_id === row.teacher_id);
            const student = students.find((item) => item.student_id === row.student_id);
            const teacherName = teacher && teacher.username ? teacher.username : row.teacher_id;
            const external = student && student.external_id ? student.external_id : row.student_id;
            const name = student && String(student.name || "").trim();
            return (
              <li key={row.grant_id} className="flex flex-wrap items-center justify-between gap-gutter-sm py-gutter-sm border-b border-light-outline-variant">
                <span className="min-w-0 flex flex-wrap items-center gap-gutter-xs">
                  <span>{teacherName} · {external}{name ? " · " + name : ""} · {row.subject_id}</span>
                  <span className={row.revoked ? pillOff : pillOn}>{row.revoked ? "已撤销" : "有效"}</span>
                  <span className="sr-only">{row.teacher_id} {row.student_id}</span>
                </span>
                {!row.revoked && (
                  <button type="button" className={btnDangerOutline} onClick={() => write("/api/admin/grants/revoke", { teacher_id: row.teacher_id, student_id: row.student_id, subject_id: row.subject_id })}>
                    撤销
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      </section>
      </>}
      {show("audit") && <>
      <section className={card}>
        <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
          <h2 className="font-headline text-headline-md">活跃会话</h2>
          <button type="button" className={btnDangerOutline} onClick={() => userId && write("/api/admin/users/" + userId + "/sessions/revoke", {})}>
            一键吊销
          </button>
        </div>
        <div className="report-scroll">
          <table>
            <thead>
              <tr>
                <th>签发</th>
                <th>最近</th>
                <th>地址摘要</th>
              </tr>
            </thead>
            <tbody>
              {sessions.map((row) => (
                <tr key={row.issued_at + row.last_seen_at + row.ip_hash_prefix}>
                  <td>{row.issued_at}</td>
                  <td>{row.last_seen_at}</td>
                  <td className="font-mono">{row.ip_hash_prefix}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section className={card}>
        <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
          <h2 className="font-headline text-headline-md">审计与错误</h2>
          <button type="button" className={btnOutline} onClick={() => reload().catch(setError)}>刷新</button>
        </div>
        <h3 className="font-label text-label-lg text-light-on-surface-variant">审计</h3>
        <div className="report-scroll">
          <table>
            <thead>
              <tr>
                <th>时间</th>
                <th>动作</th>
                <th>结果</th>
                <th>request_id</th>
              </tr>
            </thead>
            <tbody>
              {audit.map((row) => (
                <tr key={row.request_id + row.action + row.occurred_at}>
                  <td>{row.occurred_at}</td>
                  <td>{row.action}</td>
                  <td><span className={tone(row.outcome)}>{row.outcome}</span></td>
                  <td className="font-mono">{row.request_id}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <h3 className="font-label text-label-lg text-light-on-surface-variant">错误</h3>
        <div className="report-scroll">
          <table>
            <thead>
              <tr>
                <th>时间</th>
                <th>事件</th>
                <th>结果</th>
                <th>request_id</th>
              </tr>
            </thead>
            <tbody>
              {errors.map((row) => (
                <tr key={row.request_id + row.event + row.time}>
                  <td>{row.time}</td>
                  <td>{row.event}</td>
                  <td><span className={tone(row.outcome)}>{row.outcome}</span></td>
                  <td className="font-mono">{row.request_id}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      </>}
    </main>
  );
}

const pillOn = "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-success-container text-on-success-container font-label text-label-sm whitespace-nowrap";
const pillOff = "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-light-surface-container text-light-on-surface-variant font-label text-label-sm whitespace-nowrap";
const pillErr = "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-light-error-container text-light-error font-label text-label-sm whitespace-nowrap";

function tone(text) {
  if (text === "active" || text === "ok" || text === "有效") return pillOn;
  if (text === "err" || text === "error") return pillErr;
  return pillOff;
}

function studentBits(row) {
  return [row.external_id || "", row.name || "", row.grade || "", row.class_name || "", row.subject_id || ""].filter((part) => String(part).trim()).join(" · ");
}

function People({ rows, idKey, label, statusText, quiet, onDisable, onEnable, onArchive }) {
  return (
    <ul className="list-none p-0 m-0">
      {rows.map((row) => {
        const id = row[idKey];
        const status = statusText ? statusText(row) : "";
        return (
          <li key={id} className="flex flex-wrap items-center justify-between gap-gutter-sm py-gutter-sm border-b border-light-outline-variant">
            <span className="min-w-0 flex flex-wrap items-center gap-gutter-xs">
              <span>{label(row)}</span>
              {status ? <span className={tone(status)}>{status}</span> : null}
              {quiet ? <span className="font-mono text-label-sm text-light-on-surface-variant">{quiet(row)}</span> : null}
            </span>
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
