import { useEffect, useState } from "react";
import { MASTERY_LEVELS as LEVELS } from "./mastery_levels.js";
import { btnOutline, field } from "./ui_tone.js";

function levelLabel(value) {
  const found = LEVELS.find((row) => row[0] === value);
  return found ? found[1] : "证据不足";
}

function emptyView() {
  return { points: [], methods: [], conflicts_or_regressions: [] };
}

export function MasteryPanel({ studentId, subjectId, call }) {
  const [view, setView] = useState(emptyView);
  const [drafts, setDrafts] = useState({});
  const [picked, setPicked] = useState({});
  const [batchLevel, setBatchLevel] = useState("insufficient_evidence");
  const [message, setMessage] = useState("");
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let live = true;
    (async () => {
      try {
        const body = await call("/api/practice/students/" + studentId + "/mastery?subject_id=" + encodeURIComponent(subjectId));
        if (!live) return;
        setView({
          points: Array.isArray(body && body.points) ? body.points : [],
          methods: Array.isArray(body && body.methods) ? body.methods : [],
          conflicts_or_regressions: Array.isArray(body && body.conflicts_or_regressions) ? body.conflicts_or_regressions : [],
        });
      } catch {
        if (live) setView(emptyView());
      }
    })();
    return () => {
      live = false;
    };
  }, [studentId, subjectId, call, tick]);

  function draftOf(row) {
    return drafts[row.target_kind + ":" + row.target_id] || {
      level: row.suggested_level || "insufficient_evidence",
      note: row.teacher_note || "",
    };
  }

  function setDraft(row, patch) {
    const key = row.target_kind + ":" + row.target_id;
    setDrafts({ ...drafts, [key]: { ...draftOf(row), ...patch } });
  }

  async function confirm(items) {
    setMessage("");
    try {
      await call("/api/practice/students/" + studentId + "/mastery", {
        method: "PUT",
        body: JSON.stringify({ subject_id: subjectId, items }),
      });
      setMessage("掌握度已确认");
      setTick((value) => value + 1);
    } catch (error) {
      setMessage((error && error.message) || "确认没有完成");
    }
  }

  function confirmOne(row) {
    const draft = draftOf(row);
    return confirm([{
      target_kind: row.target_kind,
      target_id: row.target_id,
      confirmed_level: draft.level,
      teacher_note: draft.note,
    }]);
  }

  function confirmPicked() {
    const rows = [...view.points, ...view.methods].filter((row) => picked[row.target_kind + ":" + row.target_id]);
    if (!rows.length) {
      setMessage("请先勾选要确认的项目");
      return;
    }
    return confirm(rows.map((row) => ({
      target_kind: row.target_kind,
      target_id: row.target_id,
      confirmed_level: batchLevel,
      teacher_note: draftOf(row).note,
    })));
  }

  return (
    <section className="flex flex-col gap-gutter-md min-w-0" aria-label="掌握度确认">
      {view.conflicts_or_regressions.length ? (
        <p className="font-body text-body-md">需要核对 {view.conflicts_or_regressions.length} 项证据变化或退步。</p>
      ) : null}
      {view.points.length + view.methods.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">还没有可以确认的内容。题目标好知识点、批改完之后，这里会出现建议。</p> : null}
      <Group title="知识点" rows={view.points} drafts={drafts} picked={picked} setDraft={setDraft} draftOf={draftOf} setPicked={setPicked} confirmOne={confirmOne} />
      <Group title="解题方法" rows={view.methods} drafts={drafts} picked={picked} setDraft={setDraft} draftOf={draftOf} setPicked={setPicked} confirmOne={confirmOne} />
      {view.points.length + view.methods.length > 1 ? <div className="flex flex-wrap items-end gap-gutter-sm">
        <label className="font-label text-label-md">勾选的都设为
          <select aria-label="批量等级" className={field} value={batchLevel} onChange={(event) => setBatchLevel(event.target.value)}>
            {LEVELS.map((row) => <option key={row[0]} value={row[0]}>{row[1]}</option>)}
          </select>
        </label>
        <button type="button" className={btnOutline} onClick={confirmPicked}>确认所选</button>
      </div> : null}
      {message ? <p className="font-body text-body-md">{message}</p> : null}
    </section>
  );
}

function Group({ title, rows, picked, setDraft, draftOf, setPicked, confirmOne }) {
  if (rows.length === 0) return null;
  return (
    <div className="flex flex-col gap-gutter-sm min-w-0">
      <h3 className="font-title text-title-md">{title}</h3>
      {rows.map((row) => {
        const key = row.target_kind + ":" + row.target_id;
        const draft = draftOf(row);
        return (
          <div key={key} className="flex flex-col gap-gutter-xs min-w-0 p-gutter-sm rounded bg-light-surface-container-low">
            <label className="font-body text-body-md flex items-center gap-gutter-xs">
              <input type="checkbox" checked={Boolean(picked[key])} onChange={() => setPicked({ ...picked, [key]: !picked[key] })} />
              <span>{row.target_name || row.target_id}</span>
            </label>
            <p className="font-label text-label-md">建议 {levelLabel(row.suggested_level)} · 证据 {row.evidence_count} · 独立验证 {row.verified_count}</p>
            {row.confirmed_level ? <p className="font-label text-label-md">已确认 {levelLabel(row.confirmed_level)}</p> : <p className="font-label text-label-md">尚未确认</p>}
            {row.evidence_changed ? <p className="font-label text-label-md">证据已变化，原确认仍保留</p> : null}
            {row.regression_flagged ? <p className="font-label text-label-md">出现退步</p> : null}
            <div className="grid grid-cols-1 md:grid-cols-[12rem_1fr_auto] items-end gap-gutter-sm">
            <label className="font-label text-label-md">等级
              <select aria-label={"确认等级 " + (row.target_name || row.target_id)} className={field} value={draft.level} onChange={(event) => setDraft(row, { level: event.target.value })}>
                {LEVELS.map((item) => <option key={item[0]} value={item[0]}>{item[1]}</option>)}
              </select>
            </label>
            <label className="font-label text-label-md">简评
              <input className={field} value={draft.note} onChange={(event) => setDraft(row, { note: event.target.value })} />
            </label>
            <button type="button" className={btnOutline} onClick={() => confirmOne(row)}>确认掌握度</button>
            </div>
          </div>
        );
      })}
    </div>
  );
}
