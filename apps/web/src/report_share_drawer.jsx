import { useState } from "react";
import IconLink from "@tabler/icons-react/dist/esm/icons/IconLink.mjs";
import { call } from "./auth.js";
import { formatBeijingTime } from "./time_format.js";
import { btnDangerOutline, btnOutline, btnPrimary, field } from "./ui_tone.js";

export function parentScript(origin, shareUrl, passcode) {
  return (
    "您好，请打开链接查看孩子的成长报告：\n" +
    origin +
    shareUrl +
    "\n访问码：" +
    passcode +
    "\n链接在有效期内可查看。"
  );
}

export function ShareDrawer({ studentId, subjectId, scope, termKey, className = btnOutline }) {
  const [open, setOpen] = useState(false);
  const [days, setDays] = useState("7");
  const [includeName, setIncludeName] = useState(false);
  const [secret, setSecret] = useState(null);
  const [shares, setShares] = useState([]);
  const [concealed, setConcealed] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    const body = await call(
      "/api/practice/students/" + studentId + "/report/shares?subject_id=" + encodeURIComponent(subjectId),
    );
    setShares((body && body.shares) || []);
  }

  async function show() {
    setOpen(true);
    setError("");
    try {
      await load();
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "读取分享记录失败");
    }
  }

  function close() {
    if (secret) setConcealed(true);
    setSecret(null);
    setOpen(false);
  }

  async function create(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const body = await call("/api/practice/students/" + studentId + "/report/shares", {
        method: "POST",
        body: JSON.stringify({
          subject_id: subjectId,
          scope,
          term_key: scope === "term" ? termKey : "",
          expires_days: Number(days),
          include_name: includeName,
        }),
      });
      setSecret(body);
      setConcealed(false);
      await load();
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "生成失败");
    } finally {
      setBusy(false);
    }
  }

  async function copyScript() {
    if (!secret) return;
    const text = parentScript(window.location.origin, secret.share_url, secret.passcode);
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try {
        await navigator.clipboard.writeText(text);
      } catch {
        /* The textarea stays selected for a manual copy. */
      }
    }
  }

  async function revoke(shareId) {
    setError("");
    try {
      await call("/api/practice/shares/" + shareId + "/revoke", { method: "POST", body: "{}" });
      await load();
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "撤销失败");
    }
  }

  const scopeLabel = scope === "all" ? "全周期" : "当前学期";

  return (
    <>
      <button type="button" className={className} onClick={show}>
        <IconLink className="icon" stroke={1.75} aria-hidden="true" />
        分享给家长
      </button>
      {open ? (
        <div className="fixed inset-0 z-40 bg-light-on-surface/40 flex items-end sm:items-center justify-center p-gutter-sm" role="presentation">
          <div role="dialog" aria-modal="true" aria-label="分享给家长" className="w-full max-w-lg max-h-[90vh] overflow-y-auto overflow-x-hidden bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-sm">
            <div className="flex items-center justify-between gap-gutter-sm">
              <h2 className="font-title text-title-lg">分享给家长</h2>
              <button type="button" className={btnOutline} onClick={close}>关闭</button>
            </div>
            <p className="font-body text-body-md text-light-on-surface-variant">范围：当前视图（{scopeLabel}）</p>
            {concealed && !secret ? (
              <p className="font-body text-body-md text-light-on-surface" role="status">访问码已隐藏，关闭后不再明文显示。</p>
            ) : null}
            <form className="flex flex-col gap-gutter-sm" onSubmit={create}>
              <fieldset className="flex flex-wrap items-center gap-gutter-sm">
                <legend className="font-label text-label-md">有效期</legend>
                <label className="font-label text-label-md inline-flex items-center gap-gutter-xs">
                  <input type="radio" name="expires-days" value="7" checked={days === "7"} onChange={() => setDays("7")} />
                  7 天
                </label>
                <label className="font-label text-label-md inline-flex items-center gap-gutter-xs">
                  <input type="radio" name="expires-days" value="30" checked={days === "30"} onChange={() => setDays("30")} />
                  30 天
                </label>
              </fieldset>
              <label className="font-label text-label-md inline-flex items-center gap-gutter-xs">
                <input name="share-include-name" type="checkbox" checked={includeName} onChange={(event) => setIncludeName(event.target.checked)} />
                展示学生姓名
              </label>
              <button type="submit" className={btnPrimary} disabled={busy}>{busy ? "正在生成" : "生成分享链接"}</button>
            </form>
            {secret ? (
              <div className="flex flex-col gap-gutter-xs p-gutter-sm rounded bg-light-surface-container-low">
                <p className="font-label text-label-md">链接与访问码只在这次显示。</p>
                <p className="font-body text-body-md break-all">{window.location.origin}{secret.share_url}</p>
                <p className="font-mono text-mono-md tabular-nums">访问码 {secret.passcode}</p>
                <textarea className={field} readOnly aria-label="家长查看话术" rows={4} value={parentScript(window.location.origin, secret.share_url, secret.passcode)} />
                <button type="button" className={btnOutline} onClick={copyScript}>一键复制家长查看话术</button>
              </div>
            ) : null}
            {error ? <p role="alert" className="font-body text-body-md text-light-error">{error}</p> : null}
            <ul className="flex flex-col gap-gutter-xs">
              {shares.map((row) => (
                <li key={row.share_id} className="flex flex-wrap items-center justify-between gap-gutter-xs p-gutter-sm rounded bg-light-surface-container-low">
                  <span className="font-body text-body-md">{row.status} · 查看 {row.view_count} 次 · {row.scope === "all" ? "全周期" : "单学期"} · {formatBeijingTime(row.created_at)}</span>
                  {row.revoked_at ? null : (
                    <button type="button" className={btnDangerOutline} onClick={() => revoke(row.share_id)}>撤销</button>
                  )}
                </li>
              ))}
            </ul>
          </div>
        </div>
      ) : null}
    </>
  );
}
