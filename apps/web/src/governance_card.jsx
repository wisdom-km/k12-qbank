import { useEffect, useState } from "react";
import { call } from "./auth.js";
import { Icon } from "./icons.jsx";
import { formatBeijingTime, formatBytes } from "./time_format.js";
import { btnDangerOutline, btnOutline, btnPrimary, card, field } from "./ui_tone.js";

export function GovernanceCard({ students, onPurged }) {
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");
  const [studentId, setStudentId] = useState("");
  const [typed, setTyped] = useState("");
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let live = true;
    call("/api/admin/governance/summary")
      .then((body) => {
        if (live) setSummary(body);
      })
      .catch((reason) => {
        if (live) setError(reason.message || "无法读取系统健康");
      });
    return () => {
      live = false;
    };
  }, []);

  const chosen = (students || []).find((row) => row.student_id === studentId) || null;

  async function purge() {
    setError("");
    await call("/api/admin/students/" + studentId + "/purge", {
      method: "POST",
      body: JSON.stringify({ confirm_external_id: typed.trim() }),
    });
    setOpen(false);
    setTyped("");
    setStudentId("");
    const next = await call("/api/admin/governance/summary");
    setSummary(next);
    if (onPurged) onPurged();
  }

  return (
    <section className={card}>
      <h2 className="font-headline text-headline-md inline-flex items-center gap-2"><Icon name="database" />系统健康与数据治理</h2>
      {error ? <p className="font-body text-body-md text-light-error" role="alert">{error}</p> : null}
      {summary ? (
        <ul className="list-none p-0 m-0 font-body text-body-md">
          <li>迁移版本 {summary.migration_version}</li>
          <li>在读 {summary.active_students} · 归档 {summary.archived_students}</li>
          <li>在线照片 {summary.live_photos} · 占用 {formatBytes(summary.photo_bytes)} · 已归档照片 {summary.archived_photos}</li>
          <li>最近审计 {summary.latest_audit_at ? formatBeijingTime(summary.latest_audit_at) : "暂无"}</li>
        </ul>
      ) : null}
      <label className="font-label text-label-md">清理一名学生
        <select className={field} name="purge-student" aria-label="选择要清理的学生" value={studentId} onChange={(event) => { setStudentId(event.target.value); setOpen(false); setTyped(""); }}>
          <option value="">选择学生</option>
          {(students || []).map((row) => <option key={row.student_id} value={row.student_id}>{row.external_id}{row.name ? " · " + row.name : ""}</option>)}
        </select>
      </label>
      <button type="button" className={btnDangerOutline} disabled={!chosen} onClick={() => setOpen(true)}><Icon name="archive" />物理清理该生数据</button>
      {open && chosen ? (
        <div className="border border-light-outline-variant rounded p-gutter-sm flex flex-col gap-gutter-xs" role="dialog" aria-label="确认物理清理">
          <p className="font-body text-body-md">此操作会删除该生的照片、作答、成绩和学籍，且不能恢复。请再次输入学号 {chosen.external_id}。</p>
          <label className="font-label text-label-md">再次输入学号
            <input className={field} name="purge-confirm" value={typed} onChange={(event) => setTyped(event.target.value)} />
          </label>
          <div className="flex gap-gutter-xs">
            <button type="button" className={btnPrimary} disabled={typed.trim() !== String(chosen.external_id)} onClick={() => purge().catch((reason) => setError(reason.message || "清理失败"))}>确认清理</button>
            <button type="button" className={btnOutline} onClick={() => setOpen(false)}>取消</button>
          </div>
        </div>
      ) : null}
    </section>
  );
}
