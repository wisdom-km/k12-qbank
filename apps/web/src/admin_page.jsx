import { useEffect, useState, useSyncExternalStore } from "react";
import { call, callWithId } from "./auth.js";
import { ErrorNote } from "./page_states.jsx";
import { loadEnabledSubjects } from "./academic_subjects.js";
import { AiAccuracyPanel } from "./ai_accuracy_panel.jsx";
import { BookImportPanel } from "./book_import_panel.jsx";
import { LayoutOverridePanel } from "./layout_override_panel.jsx";
import { LayoutTemplatePanel } from "./layout_template_panel.jsx";
import { AdminStudentAccounts } from "./admin_student_accounts.jsx";
import { HandoverPanel } from "./admin_handover.jsx";
import { AdminFirstRun } from "./first_run.jsx";
import { UpkeepBanner, UpkeepCard } from "./upkeep.jsx";
import { TeacherList, subjectText, tone } from "./admin_people.jsx";
import { AdminRoster } from "./admin_roster.jsx";
import { GovernanceCard } from "./governance_card.jsx";
import { KnowledgeStudio } from "./knowledge_studio.jsx";
import { RosterImportCard } from "./roster_import_card.jsx";
import { SUBJECTS, actionLabel, studentOption } from "./admin_labels.js";
import { formatBeijingTime } from "./time_format.js";
import { Icon } from "./icons.jsx";
import { focusAdminView, getAdminView, subscribeAdminView } from "./nav_state.js";
import { AiWorkspace, AppearanceWorkspace, BrandWorkspace } from "./settings_page.jsx";
import { ShellNav } from "./shell_nav.jsx";
import { SubjectPicker } from "./subject_picker.jsx";
import { btnDangerOutline, btnOutline, btnPrimary, card, field, navOff, navOn, segOff, segOn } from "./ui_tone.js";

const GROUPS = [
  ["机构初始化", [
    ["brand", "机构品牌与校历", "settings"],
    ["people", "教师与学生授权", "students"],
    ["ai", "共享 AI 接口", "key"],
  ]],
  ["题库与排版", [
    ["import", "整书导入", "book"],
    ["template", "卷面模板画布", "edit"],
    ["override", "逐题排版复核", "check"],
    ["knowledge", "知识库与知识包", "database"],
  ]],
  ["质量与治理", [
    ["accuracy", "AI 识别率对账", "heartbeat"],
    ["audit", "会话与审计", "timeline"],
  ]],
  ["偏好", [
    ["general", "常规与外观", "settings"],
  ]],
];

const PEOPLE = [
  ["teachers", "老师"],
  ["students", "学生"],
  ["accounts", "学生账号"],
  ["grants", "谁教谁"],
  ["import", "批量导入"],
  ["data", "数据与备份"],
];

const EMPTY = { username: "", secret: "", teacherId: "", studentId: "" };

export function AdminPage() {
  const [teachers, setTeachers] = useState([]);
  const [students, setStudents] = useState([]);
  const [rosterActive, setRosterActive] = useState(null);
  const [rosterArchived, setRosterArchived] = useState([]);
  const [grants, setGrants] = useState([]);
  const [audit, setAudit] = useState([]);
  const [errors, setErrors] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [userId, setUserId] = useState("");
  const [form, setForm] = useState(EMPTY);
  const [grantSubjectIds, setGrantSubjectIds] = useState([]);
  const [subjectRows, setSubjectRows] = useState([]);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState(null);
  const [auditFilter, setAuditFilter] = useState("all");
  const [people, setPeople] = useState("teachers");
  const [grantQuery, setGrantQuery] = useState("");
  const [version, setVersion] = useState(0);
  const view = useSyncExternalStore(subscribeAdminView, getAdminView, getAdminView);
  const known = GROUPS.some((group) => group[1].some((item) => item[0] === view));
  const current = known ? view : "brand";

  async function reload() {
    const [teacherRows, studentRows, grantRows, auditRows, errorRows, sessionRow, ownRows, activeBody, archivedBody] = await Promise.all([
      call("/api/admin/teachers"),
      call("/api/admin/students"),
      call("/api/admin/grants"),
      call("/api/admin/audit"),
      call("/api/admin/errors"),
      call("/api/session"),
      call("/api/account/sessions"),
      call("/api/students?status=active").catch(() => null),
      call("/api/students?status=archived").catch(() => null),
    ]);
    setTeachers(teacherRows.teachers || []);
    setStudents(studentRows.students || []);
    setGrants(grantRows.grants || []);
    setAudit(auditRows.events || []);
    setErrors(errorRows.errors || []);
    setUserId(sessionRow.user_id || "");
    setSessions(ownRows.sessions || []);
    setRosterActive(activeBody && Array.isArray(activeBody.students) ? activeBody.students : null);
    setRosterArchived(archivedBody && Array.isArray(archivedBody.students) ? archivedBody.students : []);
    setVersion((value) => value + 1);
  }

  useEffect(() => {
    reload().catch(setError);
    loadEnabledSubjects().then((rows) => setSubjectRows(rows.length ? rows : SUBJECTS.map(([id, label]) => ({ id, label })))).catch(() => {
      setSubjectRows(SUBJECTS.map(([id, label]) => ({ id, label })));
    });
  }, []);

  async function grantSelected() {
    const ids = grantSubjectIds.filter(Boolean);
    if (!form.teacherId || !form.studentId || !ids.length) {
      setError({ code: "validation_failed", message: "请选择老师、学生和学科" });
      return;
    }
    const ok = await write("/api/admin/grants", {
      teacher_id: form.teacherId,
      student_id: form.studentId,
      subject_id: ids[0],
      subject_ids: ids,
    }, {});
    if (ok) setGrantSubjectIds([]);
  }

  function setField(key) {
    return (event) => setForm((current) => ({ ...current, [key]: event.target.value }));
  }

  async function write(path, body, clear, method = "POST") {
    setError(null);
    setNotice("");
    try {
      const result = await callWithId(path, { method, body: JSON.stringify(body) });
      const granted = result.body && Array.isArray(result.body.granted) ? result.body.granted.length : null;
      const skipped = result.body && Array.isArray(result.body.skipped) ? result.body.skipped.length : null;
      if (granted !== null || skipped !== null) setNotice("已授权 " + (granted || 0) + " 科，已有授权跳过 " + (skipped || 0) + " 科");
      else setNotice("已保存");
      if (clear) setForm((current) => ({ ...current, ...clear }));
      await reload();
      return true;
    } catch (reason) {
      setError(reason);
      return false;
    }
  }

  return (
    <main className="w-full min-h-screen p-gutter-lg flex flex-col gap-gutter-lg bg-light-surface">
      <h1 className="font-headline text-headline-lg">{groupLabel(current)}</h1>
      <ShellNav label="管理工作流">
        {GROUPS.map(([title, items]) => (
          <div key={title} className="flex flex-col gap-gutter-xs">
            <span className="px-gutter-sm font-label text-label-sm text-light-on-surface-variant">{title}</span>
            {items.map(([id, label, icon]) => (
              <button key={id} type="button" className={current === id ? navOn : navOff} aria-pressed={current === id} onClick={() => focusAdminView(id)}>
                <span className="inline-flex items-center gap-gutter-xs"><Icon name={icon} />{label}</span>
              </button>
            ))}
          </div>
        ))}
      </ShellNav>
      {notice && <p className="note">{notice}</p>}
      {error && (
        <ErrorNote error={error} />
      )}
      <AdminFirstRun
        version={version}
        view={current}
        tab={people}
        onGo={(next, tab) => {
          focusAdminView(next);
          if (tab) setPeople(tab);
        }}
      />
      {current === "people" && people === "data" ? null : <UpkeepBanner
        onOpen={() => {
          focusAdminView("people");
          setPeople("data");
        }}
      />}
      {current === "brand" && <BrandWorkspace />}
      {current === "ai" && <AiWorkspace />}
      {current === "general" && <AppearanceWorkspace />}
      {current === "import" && <BookImportPanel onImported={() => reload().catch(setError)} />}
      {current === "template" && <LayoutTemplatePanel />}
      {current === "override" && <LayoutOverridePanel />}
      {current === "knowledge" && <KnowledgeStudio role="admin" showPack embedded />}
      {current === "accuracy" && <AiAccuracyPanel />}
      {current === "people" && <>
      <div className="flex flex-wrap w-fit max-w-full p-1 rounded-lg bg-light-surface-container" role="group" aria-label="人员与授权">
        {PEOPLE.map(([id, text]) => <button key={id} type="button" className={people === id ? segOn : segOff} aria-pressed={people === id} data-people={id} onClick={() => setPeople(id)}>{text}</button>)}
      </div>
      <div className={people === "teachers" ? "contents" : "hidden"}>
      <section className={card}>
        <h2 className="font-headline text-headline-md">老师</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-gutter-sm">
        <label>账号<input className={field} name="teacher-username" value={form.username} onChange={setField("username")} /></label>
        <label>密码<input className={field} name="teacher-secret" type="password" value={form.secret} onChange={setField("secret")} /></label>
        </div>
        <div className="flex flex-wrap gap-gutter-sm">
        <button type="button" className={btnPrimary} onClick={() => write("/api/admin/teachers", { username: form.username, secret: form.secret }, { username: "", secret: "" })}>
          创建老师
        </button>
        </div>
        <TeacherList rows={teachers} onDisable={(id) => write("/api/admin/teachers/" + id + "/disable", {})} onEnable={(id) => write("/api/admin/teachers/" + id + "/enable", {})} onReset={(id, secret) => write("/api/admin/teachers/" + id + "/password", { secret }, {})} onKick={(id) => write("/api/admin/users/" + id + "/sessions/revoke", {})} onPermissions={(id, scope, allSubjects) => write("/api/admin/teachers/" + id + "/permissions", { student_roster_scope: scope, can_view_all_subjects: allSubjects }, {}, "PUT")} />
      </section>
      </div>
      <div className={people === "students" ? "contents" : "hidden"}>
      <AdminRoster
        activeRows={rosterActive || students}
        archivedRows={rosterArchived}
        onCreate={(body) => write("/api/students", body)}
        onArchive={(id) => write("/api/admin/students/" + id + "/archive", {})}
        onSave={(id, draft) => write("/api/admin/students/" + id, { external_id: draft.external_id, name: String(draft.name || "").trim() ? String(draft.name).trim() : null, grade: draft.grade, class_name: String(draft.class_name || "").trim(), subject_id: draft.subject_id }, {}, "PUT")}
        onReactivate={(id) => write("/api/students/" + id + "/reactivate", {})}
        onEvents={(id) => call("/api/students/" + id + "/enrollment-events")}
      />
      </div>
      {people === "accounts" && <AdminStudentAccounts students={rosterActive || students} />}
      <div className={people === "grants" ? "contents" : "hidden"}>
      <section className={card}>
        <h2 className="font-headline text-headline-md">授权</h2>
        <p className="font-body text-body-md text-light-on-surface-variant">老师只能看到、出卷和批改授权给他的学生与学科。</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-gutter-sm">
        <label>老师
          <select className={field} name="grant-teacher" aria-label="授权老师" value={form.teacherId} onChange={setField("teacherId")}>
            <option value="">选择老师</option>
            {teachers.map((row) => <option key={row.user_id} value={row.user_id}>{row.username}</option>)}
          </select>
        </label>
        <label>学生
          <select className={field} name="grant-student" aria-label="授权学生" value={form.studentId} onChange={setField("studentId")}>
            <option value="">选择学生</option>
            {(rosterActive || students).map((row) => <option key={row.student_id} value={row.student_id}>{studentOption(row)}</option>)}
          </select>
        </label>
        </div>
        <SubjectPicker subjects={subjectRows} value={grantSubjectIds} onChange={setGrantSubjectIds} label="授权学科" showActions />
        <div className="flex flex-wrap items-center gap-gutter-sm">
          <button type="button" className={btnPrimary} onClick={grantSelected}>
            授权
          </button>
        </div>
        <input className={field} type="search" aria-label="查找授权" placeholder="按老师、学号或姓名查找" value={grantQuery} onChange={(event) => setGrantQuery(event.target.value)} />
        <ul className="list-none p-0 m-0">
          {[...grants].sort((left, right) => Number(Boolean(left.revoked)) - Number(Boolean(right.revoked))).map((row) => {
            const teacher = teachers.find((item) => item.user_id === row.teacher_id);
            const student = (rosterActive || students).find((item) => item.student_id === row.student_id);
            const teacherName = teacher && teacher.username ? teacher.username : "未知老师";
            const external = student && student.external_id ? student.external_id : "未填学号";
            const name = student && String(student.name || "").trim();
            if (![teacherName, external, name || ""].join(" ").includes(grantQuery.trim())) return null;
            return (
              <li key={row.grant_id} className="flex flex-wrap items-center justify-between gap-gutter-sm py-gutter-sm border-b border-light-outline-variant">
                <span className="min-w-0 flex flex-wrap items-center gap-gutter-xs">
                  <span>{teacherName} · {external}{name ? " · " + name : ""} · {subjectText(row.subject_id)}</span>
                  <span className={tone(row.revoked ? "revoked" : "有效")}>{row.revoked ? "已撤销" : "有效"}</span>
                  <span className="sr-only">{row.teacher_id} {row.student_id}</span>
                </span>
                {!row.revoked && (
                  <button type="button" className={btnDangerOutline} onClick={() => window.confirm("撤销后，" + teacherName + " 不能再打开这名学生的卷。没批完的卷只能由管理员批。确定撤销？") && write("/api/admin/grants/revoke", { teacher_id: row.teacher_id, student_id: row.student_id, subject_id: row.subject_id })}>
                    撤销
                  </button>
                )}
              </li>
            );
          })}
        </ul>
        <HandoverPanel teachers={teachers} students={rosterActive || students} grants={grants} onDone={() => reload().catch(setError)} />
      </section>
      </div>
      <div className={people === "import" ? "contents" : "hidden"}>
      <RosterImportCard onImported={() => reload().catch(setError)} />
      </div>
      <div className={people === "data" ? "contents" : "hidden"}>
      {people === "data" ? <UpkeepCard /> : null}
      <GovernanceCard students={rosterActive || students} onPurged={() => reload().catch(setError)} />
      </div>
      </>}
      {current === "audit" && <>
      <section className={card}>
        <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
          <h2 className="font-headline text-headline-md">活跃会话</h2>
          <button type="button" className={btnDangerOutline} onClick={() => userId && window.confirm("你在所有设备上的登录都会失效，包括这一台。确定吊销？") && write("/api/admin/users/" + userId + "/sessions/revoke", {})}>
            一键吊销
          </button>
        </div>
        <div className="report-scroll">
          <table>
            <thead>
              <tr>
                <th>签发（北京时间 UTC+8）</th>
                <th>最近（北京时间 UTC+8）</th>
                <th>地址摘要</th>
              </tr>
            </thead>
            <tbody>
              {sessions.map((row) => (
                <tr key={row.issued_at + row.last_seen_at + row.ip_hash_prefix}>
                  <td>{formatBeijingTime(row.issued_at)}</td>
                  <td>{formatBeijingTime(row.last_seen_at)}</td>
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
          <div className="flex flex-wrap items-center gap-gutter-sm">
            <button type="button" className={btnOutline} onClick={() => reload().catch(setError)}><Icon name="refresh" />刷新</button>
            <button type="button" className={btnOutline} onClick={() => downloadLogs("log").catch(setError)}>导出排查日志 (.log)</button>
            <button type="button" className={btnOutline} onClick={() => downloadLogs("jsonl").catch(setError)}>导出 JSONL</button>
            <button type="button" className={btnOutline} onClick={() => downloadLogs("csv").catch(setError)}>导出 CSV</button>
          </div>
        </div>
        <div className="flex flex-wrap gap-gutter-sm" aria-label="审计结果筛选">
          <button type="button" className={auditFilter === "all" ? btnPrimary : btnOutline} onClick={() => setAuditFilter("all")}>全部</button>
          <button type="button" className={auditFilter === "ok" ? btnPrimary : btnOutline} onClick={() => setAuditFilter("ok")}>成功</button>
          <button type="button" className={auditFilter === "err" ? btnPrimary : btnOutline} onClick={() => setAuditFilter("err")}>失败</button>
        </div>
        <h3 className="font-label text-label-lg text-light-on-surface-variant">审计</h3>
        <div className="report-scroll">
          <table>
            <thead>
              <tr>
                <th>时间（北京时间 UTC+8）</th>
                <th>操作者</th>
                <th>动作</th>
                <th>结果</th>
                <th>原因/明细</th>
                <th>request_id</th>
              </tr>
            </thead>
            <tbody>
              {audit.filter((row) => auditKeeps(auditFilter, row.outcome)).map((row) => (
                <tr key={row.request_id + row.action + row.occurred_at}>
                  <td>{formatBeijingTime(row.occurred_at)}</td>
                  <td>{row.actor_username || "system"}</td>
                  <td>
                    <span>{actionLabel(row.action)}</span>
                    <span className="ml-gutter-xs font-mono text-label-sm text-light-on-surface-variant">{row.action}</span>
                  </td>
                  <td><span className={tone(row.outcome)}>{row.outcome}</span></td>
                  <td>{[row.reason_code, row.detail].filter((part) => String(part || "").trim()).join(" · ") || "—"}</td>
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
                <th>时间（北京时间 UTC+8）</th>
                <th>事件</th>
                <th>结果</th>
                <th>request_id</th>
              </tr>
            </thead>
            <tbody>
              {errors.map((row) => (
                <tr key={row.request_id + row.event + row.time}>
                  <td>{formatBeijingTime(row.time)}</td>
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

function groupLabel(id) {
  for (const group of GROUPS) {
    const found = group[1].find((item) => item[0] === id);
    if (found) return found[1];
  }
  return "机构品牌与校历";
}

async function downloadLogs(format) {
  const response = await fetch("/api/admin/logs/export?format=" + encodeURIComponent(format) + "&hours=24", {
    credentials: "same-origin",
    headers: { Accept: "*/*" },
  });
  if (!response.ok) {
    const error = new Error("导出失败");
    error.status = response.status;
    throw error;
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  const named = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") || "");
  link.href = url;
  link.download = named ? named[1] : "k12-diagnostic." + format;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function auditKeeps(filter, outcome) {
  if (filter === "ok") return outcome === "ok";
  if (filter === "err") return outcome !== "ok";
  return true;
}
