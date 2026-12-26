import { useEffect, useState } from "react";
import { formatBeijingTime } from "./time_format.js";
import { btnPrimary, btnText, btnTextDanger, field } from "./ui_tone.js";

const ABILITIES = [
  ["math_computation", "数学运算"],
  ["conceptual_understanding", "概念理解"],
  ["logical_reasoning", "逻辑推理"],
  ["spatial_intuition", "空间与直观"],
  ["math_modeling", "数学建模"],
  ["transfer_synthesis", "综合迁移"],
];

const HABITS = [
  ["homework", "作业"],
  ["correction", "订正"],
  ["review", "复习"],
  ["autonomy", "自主"],
  ["handwriting", "书写"],
  ["careful_reading", "审题"],
];

const HABIT_STATUS = [
  ["", "未评价"],
  ["good", "良好"],
  ["fair", "一般"],
  ["needs_work", "需加强"],
  ["not_observed", "未观察到"],
];

function emptyAbilities() {
  return Object.fromEntries(ABILITIES.map((row) => [row[0], ""]));
}

function emptyHabits() {
  return Object.fromEntries(HABITS.map((row) => [row[0], { status: "", note: "" }]));
}

function statusLabel(status) {
  if (status === "paused") return "已暂停";
  if (status === "superseded") return "已有更新更正版";
  return "已发布";
}

function banner(status) {
  if (status === "paused") return "已暂停外发";
  if (status === "superseded") return "已有更新更正版，本件为历史版本";
  return "";
}

export function ReportEditionsPanel({ studentId, subjectId, call, downloadPdf }) {
  const [abilities, setAbilities] = useState(emptyAbilities);
  const [habits, setHabits] = useState(emptyHabits);
  const [familyAdvice, setFamilyAdvice] = useState("");
  const [nextPlan, setNextPlan] = useState("");
  const [publications, setPublications] = useState([]);
  const [view, setView] = useState(null);
  const [message, setMessage] = useState("");
  const [tick, setTick] = useState(0);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    (async () => {
      try {
        const body = await call("/api/practice/students/" + studentId + "/report/publications?subject_id=" + encodeURIComponent(subjectId));
        if (!live) return;
        setPublications(Array.isArray(body && body.publications) ? body.publications : []);
      } catch {
        if (live) {
          setPublications([]);
          setMessage("已发布的版本没有载入，请刷新后再发布");
        }
      }
    })();
    return () => {
      live = false;
    };
  }, [studentId, subjectId, call, tick]);

  async function publish() {
    if (busy || !window.confirm("发布后，已开通的学生可以看到这份正式报告。确定发布？")) return;
    setBusy(true);
    setMessage("");
    const abilityBody = {};
    ABILITIES.forEach((row) => {
      const text = String(abilities[row[0]] ?? "").trim();
      abilityBody[row[0]] = { score: text === "" ? null : Number(text), evidence_count: 0, note: "" };
    });
    const habitBody = {};
    HABITS.forEach((row) => {
      const item = habits[row[0]] || { status: "", note: "" };
      habitBody[row[0]] = { status: item.status || "", note: item.note || "" };
    });
    const current = publications.find((row) => row.status === "published" || row.status === "paused");
    try {
      await call("/api/practice/students/" + studentId + "/report/publish", {
        method: "POST",
        body: JSON.stringify({
          subject_id: subjectId,
          period_kind: "term",
          period_key: "",
          ability_v2: abilityBody,
          habits: habitBody,
          family_advice: familyAdvice,
          next_plan: nextPlan,
          supersedes_publication_id: current ? current.publication_id : "",
        }),
      });
      setMessage("正式版已发布");
      setTick((value) => value + 1);
    } catch (error) {
      if (error && error.code === "report_has_pending_recheck") {
        setMessage("还有待复核的题目，不能发布正式报告");
        return;
      }
      setMessage((error && error.message) || "发布没有完成");
    } finally {
      setBusy(false);
    }
  }

  async function pause(publicationId) {
    setMessage("");
    try {
      await call("/api/practice/report-publications/" + publicationId + "/pause", {
        method: "POST",
        body: JSON.stringify({ reason: "证据已更新" }),
      });
      setMessage("已暂停外发");
      setTick((value) => value + 1);
    } catch (error) {
      setMessage((error && error.message) || "暂停没有完成");
    }
  }

  async function openEdition(publicationId) {
    setMessage("");
    try {
      const body = await call("/api/practice/report-publications/" + publicationId);
      setView(body && body.snapshot ? body : null);
    } catch (error) {
      setMessage((error && error.message) || "版本没有打开");
    }
  }

  async function download(publicationId) {
    if (downloadPdf) {
      await downloadPdf(publicationId);
      return;
    }
    const response = await fetch("/api/practice/report-publications/" + publicationId + "/report.pdf", { credentials: "same-origin" });
    if (!response.ok) {
      setMessage("下载没有完成");
      return;
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "report-edition.pdf";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  const snapshot = view && view.snapshot ? view.snapshot : null;
  const shownAbilities = snapshot && Array.isArray(snapshot.ability_v2) ? snapshot.ability_v2 : null;

  return (
    <section className="flex flex-col gap-gutter-md min-w-0" aria-label="正式版报告">
      <h3 className="font-title text-title-md">能力分（0–100，可以不填）</h3>
      <p className="font-label text-label-md text-light-on-surface-variant">没填的能力会写「证据不足」，不会当成 0 分。</p>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-gutter-sm min-w-0">
        {ABILITIES.map((row) => (
          <label key={row[0]} className="font-label text-label-md min-w-0">
            {row[1]}
            <input className={field} inputMode="numeric" aria-label={row[1]} value={abilities[row[0]]} onChange={(event) => setAbilities({ ...abilities, [row[0]]: event.target.value })} />
          </label>
        ))}
      </div>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-gutter-sm min-w-0">
        {HABITS.map((row) => {
          const item = habits[row[0]] || { status: "", note: "" };
          return (
            <label key={row[0]} className="font-label text-label-md min-w-0">
              {row[1]}
              <select aria-label={row[1]} className={field} value={item.status} onChange={(event) => setHabits({ ...habits, [row[0]]: { ...item, status: event.target.value } })}>
                {HABIT_STATUS.map((status) => <option key={status[0]} value={status[0]}>{status[1]}</option>)}
              </select>
            </label>
          );
        })}
      </div>
      <h3 className="font-title text-title-md">写给家长和学生</h3>
      <label className="font-label text-label-md">家庭建议
        <textarea name="family-advice" className={field} value={familyAdvice} onChange={(event) => setFamilyAdvice(event.target.value)} />
      </label>
      <label className="font-label text-label-md">下阶段安排
        <textarea name="next-plan" className={field} value={nextPlan} onChange={(event) => setNextPlan(event.target.value)} />
      </label>
      <button type="button" className={btnPrimary + " self-start"} disabled={busy} onClick={publish}>{busy ? "正在发布" : "确认并发布正式版"}</button>
      {message ? <p className="font-body text-body-md">{message}</p> : null}
      <div className="flex flex-col gap-gutter-sm min-w-0">
        {publications.length ? <h3 className="font-title text-title-md">发布过的版本</h3> : null}
        {publications.map((row) => (
          <div key={row.publication_id} className="flex flex-col gap-gutter-xs min-w-0 p-gutter-sm rounded bg-light-surface-container-low">
            <p className="font-body text-body-md">第 v{row.edition_no} 版 · {formatBeijingTime(row.published_at)} · {statusLabel(row.status)}</p>
            {banner(row.status) ? <p className="font-label text-label-md">{banner(row.status)}</p> : null}
            {row.evidence_changed ? <p className="font-label text-label-md">证据已更新，请核对后发布更正版</p> : null}
            {row.has_pending_recheck ? <p className="font-label text-label-md">还有待复核的题目</p> : null}
            <div className="flex flex-wrap gap-gutter-sm">
              {row.status === "published" ? <button type="button" className={btnTextDanger} onClick={() => pause(row.publication_id)}>暂停外发</button> : null}
              <button type="button" className={btnText} onClick={() => openEdition(row.publication_id)}>查看此版本</button>
              <button type="button" className={btnText} onClick={() => download(row.publication_id)}>下载此版本 PDF</button>
            </div>
          </div>
        ))}
      </div>
      {snapshot ? (
        <div className="flex flex-col gap-gutter-xs min-w-0">
          <h3 className="font-title text-title-md">第 v{snapshot.edition_no} 版</h3>
          <p className="font-body text-body-md">发布时间 {formatBeijingTime(snapshot.published_at)}</p>
          <p className="font-body text-body-md">指标版本 {snapshot.metrics_version || ""}</p>
          {banner(view.status) ? <p className="font-label text-label-md">{banner(view.status)}</p> : null}
          <p className="font-body text-body-md">家庭建议 {snapshot.family_advice || "待评估"}</p>
          <p className="font-body text-body-md">下阶段安排 {snapshot.next_plan || "待评估"}</p>
          {(shownAbilities || []).map((item) => (
            <p key={item.key} className="font-body text-body-md">{item.label} {item.score === null || item.score === undefined ? "证据不足" : item.score}</p>
          ))}
        </div>
      ) : null}
    </section>
  );
}
