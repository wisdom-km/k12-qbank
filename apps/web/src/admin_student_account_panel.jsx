import { useEffect, useState } from "react";
import { call } from "./auth.js";
import { btnDangerOutline, btnOutline, btnPrimary, card, field } from "./ui_tone.js";

const HANDOFF = "初始密码不会印在纸卷上，请当面交付";

export function AdminStudentAccountPanel({ studentId, externalId }) {
  const [account, setAccount] = useState(null);
  const [loginName, setLoginName] = useState("");
  const [secret, setSecret] = useState("");
  const [resetSecret, setResetSecret] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!studentId) {
      setAccount(null);
      setNotice("");
      setError("");
      return undefined;
    }
    let live = true;
    setAccount(null);
    setNotice("");
    setError("");
    setLoginName("");
    setSecret("");
    setResetSecret("");
    call("/api/admin/students/" + encodeURIComponent(studentId) + "/account")
      .then((body) => {
        if (live) setAccount(viewOf(body, studentId));
      })
      .catch((reason) => {
        if (live) setError(reason && reason.message ? reason.message : "学生账号暂时读不到");
      });
    return () => {
      live = false;
    };
  }, [studentId]);

  async function issue() {
    if (!studentId || busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const body = await call("/api/admin/students/" + encodeURIComponent(studentId) + "/account", {
        method: "POST",
        body: JSON.stringify({ login_name: loginName.trim(), secret }),
      });
      setAccount(viewOf({ ...body, issued: true }, studentId));
      setSecret("");
      setLoginName("");
      setNotice("已发放登录账号 " + (body.username || "") + "。" + HANDOFF);
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "发放失败");
    } finally {
      setBusy(false);
    }
  }

  async function reset() {
    if (!studentId || busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const body = await call("/api/admin/students/" + encodeURIComponent(studentId) + "/account/reset-password", {
        method: "POST",
        body: JSON.stringify({ secret: resetSecret }),
      });
      setAccount(viewOf({ ...body, issued: true }, studentId));
      setResetSecret("");
      setNotice("已重置密码，并已撤销该生全部旧会话。" + HANDOFF);
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "重置失败");
    } finally {
      setBusy(false);
    }
  }

  async function setStatus(status) {
    if (!studentId || busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const body = await call("/api/admin/students/" + encodeURIComponent(studentId) + "/account/status", {
        method: "POST",
        body: JSON.stringify({ status }),
      });
      setAccount(viewOf({ ...body, issued: true }, studentId));
      setNotice(status === "disabled" ? "已停用账号" : "已恢复账号");
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "状态没有改成");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={card} aria-label="学生登录账号">
      <h2 className="font-headline text-headline-md">学生登录账号</h2>
      {!studentId ? <p className="font-body text-body-md text-light-on-surface-variant">请先在上方选择学生。</p> : null}
      {studentId && !account && !error ? <p className="note">正在读取学生账号</p> : null}
      {error ? <p className="font-body text-body-md text-light-error" role="alert">{error}</p> : null}
      {notice ? <p className="font-body text-body-md" role="status">{notice}</p> : null}
      {account ? <AccountStatus account={account} /> : null}
      {account && !account.issued ? (
        <form className="flex flex-col gap-gutter-sm" onSubmit={(event) => { event.preventDefault(); issue(); }}>
          <p className="font-body text-body-md text-light-on-surface-variant">{HANDOFF}</p>
          <label className="font-label text-label-md" htmlFor="admin-student-login-name">
            登录名
            <input id="admin-student-login-name" className={field + " mt-2"} autoComplete="off" value={loginName} placeholder={externalId ? "留空则使用学号 " + externalId : "留空则使用学号"} onChange={(event) => setLoginName(event.target.value)} />
          </label>
          <label className="font-label text-label-md" htmlFor="admin-student-initial-secret">
            初始密码
            <input id="admin-student-initial-secret" className={field + " mt-2"} type="password" autoComplete="new-password" value={secret} onChange={(event) => setSecret(event.target.value)} />
          </label>
          <button id="admin-student-issue" type="submit" className={btnPrimary} disabled={busy}>发放学生登录账号</button>
        </form>
      ) : null}
      {account && account.issued ? (
        <div className="flex flex-col gap-gutter-sm">
          <label className="font-label text-label-md" htmlFor="admin-student-reset-secret">
            新密码
            <input id="admin-student-reset-secret" className={field + " mt-2"} type="password" autoComplete="new-password" value={resetSecret} onChange={(event) => setResetSecret(event.target.value)} />
          </label>
          <div className="flex flex-wrap gap-gutter-sm">
            <button id="admin-student-reset" type="button" className={btnOutline} disabled={busy} onClick={reset}>重置密码</button>
            {account.status === "disabled" ? (
              <button id="admin-student-enable" type="button" className={btnPrimary} disabled={busy} onClick={() => setStatus("active")}>恢复账号</button>
            ) : (
              <button id="admin-student-disable" type="button" className={btnDangerOutline} disabled={busy} onClick={() => setStatus("disabled")}>停用账号</button>
            )}
          </div>
        </div>
      ) : null}
    </section>
  );
}

function AccountStatus({ account }) {
  return (
    <p className="font-body text-body-md">
      <span id="admin-account-status">{statusLabel(account)}</span>
      {account.issued ? <span id="admin-account-username"> · 登录名 {account.username}</span> : null}
    </p>
  );
}

function statusLabel(account) {
  if (!account.issued) return "未开通";
  if (account.status === "disabled") return "已停用";
  return "已开通活跃";
}

function viewOf(body, studentId) {
  const row = body || {};
  return {
    student_id: row.student_id || studentId,
    issued: Boolean(row.issued) || Boolean(row.user_id),
    user_id: row.user_id || "",
    username: row.username || "",
    status: row.status || "",
  };
}
