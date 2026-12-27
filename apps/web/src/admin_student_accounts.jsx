import { useEffect, useMemo, useState } from "react";
import { call } from "./auth.js";
import { AdminStudentAccountPanel } from "./admin_student_account_panel.jsx";
import { studentOption } from "./admin_labels.js";
import { Icon } from "./icons.jsx";
import { PasswordSheet } from "./password_sheet.jsx";
import { btnPrimary, btnText, card, field } from "./ui_tone.js";

const CHUNK = 20;
const SKIPPED = {
  already_issued: "已经有账号，密码没有变",
  not_issued: "还没有账号",
  disabled: "账号已停用，先恢复再重发",
  archived: "已归档",
  not_found: "名册里找不到",
  username_invalid: "学号不能当登录名，请单独发放并填写登录名",
  username_taken: "登录名已被占用，请单独发放并填写登录名",
  changed: "刚被别人改过，请重试",
};

export function AdminStudentAccounts({ students }) {
  const [accounts, setAccounts] = useState(null);
  const [group, setGroup] = useState("");
  const [checked, setChecked] = useState([]);
  const [progress, setProgress] = useState("");
  const [sheet, setSheet] = useState(null);
  const [skipped, setSkipped] = useState([]);
  const [error, setError] = useState("");
  const [managing, setManaging] = useState("");

  async function reload() {
    const body = await call("/api/admin/student-accounts");
    setAccounts(Object.fromEntries(((body && body.accounts) || []).map((row) => [row.student_id, row])));
  }

  function refresh() {
    return reload().catch((reason) => setError((current) => current || (reason && reason.message) || "学生账号暂时读不到"));
  }

  useEffect(() => {
    refresh();
  }, []);

  const groups = useMemo(() => [...new Set((students || []).map(groupOf))].sort((a, b) => a.localeCompare(b, "zh-CN", { numeric: true })), [students]);
  if (!accounts) return <section className={card} aria-label="学生账号"><p className="note" role={error ? "alert" : "status"}>{error || "正在读取学生账号"}</p></section>;

  const rows = (students || []).filter((row) => !group || groupOf(row) === group);
  const missing = rows.filter((row) => !accounts[row.student_id]);
  const picked = rows.filter((row) => checked.includes(row.student_id));
  const toIssue = picked.filter((row) => !accounts[row.student_id]);
  const toReset = picked.filter((row) => accounts[row.student_id] && accounts[row.student_id].status === "active");
  const busy = Boolean(progress);
  const allOn = rows.length > 0 && picked.length === rows.length;

  function chooseGroup(next) {
    setGroup(next);
    setChecked(next ? (students || []).filter((row) => groupOf(row) === next && !accounts[row.student_id]).map((row) => row.student_id) : []);
  }

  function toggle(id) {
    setChecked((current) => (current.includes(id) ? current.filter((item) => item !== id) : current.concat(id)));
  }

  async function run(mode, targets) {
    if (busy || !targets.length) return;
    if (mode === "reset" && !window.confirm("这 " + targets.length + " 名学生现在的密码会失效，已登录的设备也要重新登录。确定重发？")) return;
    setError("");
    setSkipped([]);
    const slips = [];
    const left = [];
    const byId = Object.fromEntries(targets.map((row) => [row.student_id, row]));
    try {
      for (let start = 0; start < targets.length; start += CHUNK) {
        setProgress("正在生成密码 " + start + " / " + targets.length);
        const ids = targets.slice(start, start + CHUNK).map((row) => row.student_id);
        const body = await call("/api/admin/student-accounts/batch", { method: "POST", body: JSON.stringify({ student_ids: ids, mode }) });
        for (const row of body.rows || []) {
          const student = byId[row.student_id];
          if (row.password) slips.push({ id: row.student_id, name: student.name || student.external_id, group: groupOf(student), username: row.username, password: row.password });
          else left.push({ id: row.student_id, label: studentOption(student), reason: SKIPPED[row.reason] || "没有处理" });
        }
      }
    } catch (reason) {
      setError(((reason && reason.message) || "发放中断") + "。已生成的密码在密码单上，没处理的学生可以再发一次。学生显示已开通却不在密码单上时，请给他重发密码。");
    }
    setProgress("");
    setSkipped(left);
    setChecked([]);
    if (slips.length) setSheet(slips);
    await refresh();
  }

  return (
    <section className={card} aria-label="学生账号">
      <div>
        <h2 className="font-headline text-headline-md">学生账号</h2>
        <p className="font-body text-body-md text-light-on-surface-variant">学生用学号登录。选好班级，一次发完，再把密码单打印出来剪开发给学生。</p>
      </div>
      <div className="flex flex-wrap items-end gap-gutter-sm">
        <label className="font-label text-label-md w-full sm:w-64">班级
          <select className={field} name="account-group" value={group} disabled={busy} onChange={(event) => chooseGroup(event.target.value)}>
            <option value="">全部班级</option>
            {groups.map((name) => <option key={name} value={name}>{name}</option>)}
          </select>
        </label>
        <button id="accounts-issue" type="button" className={btnPrimary} disabled={busy || !toIssue.length} onClick={() => run("issue", toIssue)}>
          <Icon name="key" />{toIssue.length ? "给 " + toIssue.length + " 名学生发账号" : "发账号"}
        </button>
        {toReset.length ? <button id="accounts-reset" type="button" className={btnText} disabled={busy} onClick={() => run("reset", toReset)}>重发 {toReset.length} 人的密码</button> : null}
      </div>
      {progress ? <p className="font-body text-body-md" role="status">{progress}，请不要关闭页面</p> : null}
      {error ? <p className="font-body text-body-md text-light-error" role="alert">{error}</p> : null}
      {skipped.length ? (
        <div role="status" className="font-body text-body-md">
          <p>有 {skipped.length} 名学生跳过了：</p>
          <ul className="list-none p-0 m-0">{skipped.map((row) => <li key={row.id}>{row.label}：{row.reason}</li>)}</ul>
        </div>
      ) : null}
      {rows.length ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
            <label className="inline-flex flex-row items-center gap-gutter-xs min-h-11 font-body text-body-md">
              <input type="checkbox" checked={allOn} disabled={busy} onChange={() => setChecked(allOn ? [] : rows.map((row) => row.student_id))} />全选
            </label>
            <span className="font-body text-body-md text-light-on-surface-variant">共 {rows.length} 人，{missing.length ? missing.length + " 人还没有账号" : "都有账号了"}</span>
          </div>
          <ul className="list-none p-0 m-0">
            {rows.map((row) => (
              <li key={row.student_id} className="border-t border-light-outline-variant">
                <div className="flex items-center justify-between gap-gutter-sm min-h-12">
                  <label className="inline-flex flex-row items-center gap-gutter-xs min-w-0 min-h-11 font-body text-body-md">
                    <input type="checkbox" data-account-student={row.student_id} checked={checked.includes(row.student_id)} disabled={busy} onChange={() => toggle(row.student_id)} />
                    <span className="truncate">{studentOption(row)}</span>
                  </label>
                  <span className="shrink-0 inline-flex items-center gap-gutter-xs">
                    <span className="font-body text-body-sm text-light-on-surface-variant">{statusText(accounts[row.student_id])}</span>
                    <button type="button" className={btnText} data-account-manage={row.student_id} aria-expanded={managing === row.student_id} onClick={() => { if (managing) refresh(); setManaging(managing === row.student_id ? "" : row.student_id); }}>{managing === row.student_id ? "收起" : "管理"}</button>
                  </span>
                </div>
                {managing === row.student_id ? <div className="pb-gutter-md"><AdminStudentAccountPanel studentId={row.student_id} externalId={row.external_id || ""} /></div> : null}
              </li>
            ))}
          </ul>
        </>
      ) : <p className="font-body text-body-md text-light-on-surface-variant">名册里还没有学生。先在「批量导入」里导入名册。</p>}
      {sheet ? <PasswordSheet slips={sheet} onClose={() => setSheet(null)} /> : null}
    </section>
  );
}

function groupOf(row) {
  return [row.grade_label || row.grade, row.class_name].map((part) => String(part || "").trim()).filter(Boolean).join(" ") || "未分班";
}

function statusText(account) {
  if (!account) return "没有账号";
  return account.status === "disabled" ? "已停用" : "已开通";
}
