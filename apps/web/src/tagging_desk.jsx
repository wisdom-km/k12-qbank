import { useEffect, useRef, useState } from "react";
import { loadEnabledSubjects } from "./academic_subjects.js";
import { call } from "./auth.js";
import { DIFFICULTY_CHOICES, typeLabel } from "./catalog_search.js";
import { reasonText } from "./error_text.js";
import { Icon } from "./icons.jsx";
import { formatMathText } from "./math_text.js";
import { PAGE, addPoint, chunks, fillBlanks, isComplete, labelsOf, lessonName, pointGroups, sameLabels, visibleRows } from "./tagging_state.js";
import { btnOutline, btnPrimary, btnText, field, segOff, segOn } from "./ui_tone.js";

const LEVELS = DIFFICULTY_CHOICES.filter((option) => option.value);

export function TaggingDesk({ onBack }) {
  const [subject, setSubject] = useState("math");
  const [subjects, setSubjects] = useState([]);
  const [desk, setDesk] = useState(null);
  const [drafts, setDrafts] = useState({});
  const [reasons, setReasons] = useState({});
  const [picked, setPicked] = useState([]);
  const [onlyOpen, setOnlyOpen] = useState(true);
  const [query, setQuery] = useState("");
  const [lesson, setLesson] = useState("");
  const [limit, setLimit] = useState(PAGE);
  const [progress, setProgress] = useState(null);
  const [saving, setSaving] = useState(false);
  const [leaving, setLeaving] = useState(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  const stopRef = useRef(false);
  const draftCount = Object.keys(drafts).length;

  useEffect(() => {
    let live = true;
    loadEnabledSubjects().then((rows) => {
      if (live) setSubjects(rows);
    });
    return () => {
      live = false;
      stopRef.current = true;
    };
  }, []);

  useEffect(() => {
    let live = true;
    setDesk(null);
    setDrafts({});
    setReasons({});
    setPicked([]);
    setLesson("");
    setError("");
    call("/api/tagging/questions?subject_id=" + encodeURIComponent(subject))
      .then((body) => {
        if (live) setDesk(body);
      })
      .catch((reason) => {
        if (live) setError(reasonText(reason));
      });
    return () => {
      live = false;
    };
  }, [subject, tick]);

  useEffect(() => {
    if (!draftCount) return undefined;
    const warn = (event) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [draftCount]);

  const items = desk ? desk.items : [];
  const byId = new Map(items.map((row) => [row.question_version_id, row]));
  const done = items.filter(isComplete).length;
  const matched = visibleRows(items, { onlyOpen, query, lesson });
  const shown = matched.slice(0, limit);
  const lessons = Array.from(new Set(items.map(lessonName)));
  const maxPoints = desk ? desk.max_points : 3;
  const groups = pointGroups(desk ? desk.points : []);
  const names = new Map((desk ? desk.points : []).map((point) => [point.point_id, point.name]));
  const busy = Boolean(progress) || saving;
  // Ticks are for bulk setting. With no ticks, saving covers every changed row.
  const ready = picked.length ? picked.filter((id) => drafts[id]) : Object.keys(drafts);
  const targets = picked.length ? picked : shown.map((row) => row.question_version_id);
  const askable = targets.filter((id) => byId.has(id) && !isComplete(labelsOf(byId.get(id), drafts[id])));

  function change(ids, update) {
    setMessage("");
    setDrafts((current) => {
      const next = { ...current };
      ids.forEach((id) => {
        const row = byId.get(id);
        if (!row) return;
        const labels = update(labelsOf(row, current[id]), id);
        if (sameLabels(labels, labelsOf(row))) delete next[id];
        else next[id] = labels;
      });
      return next;
    });
  }

  function editRow(id, update) {
    change([id], update);
  }

  async function suggest() {
    const ids = askable;
    stopRef.current = false;
    setError("");
    setMessage("");
    setProgress({ done: 0, total: ids.length });
    let filled = 0;
    let notice = "";
    try {
      for (const part of chunks(ids, desk.suggest_limit)) {
        if (stopRef.current) break;
        const body = await call("/api/tagging/suggest", {
          method: "POST",
          body: JSON.stringify({ subject_id: subject, question_version_ids: part }),
        });
        notice = body.notice || "";
        const found = new Map(body.items.map((row) => [row.question_version_id, row]));
        const useful = part.filter((id) => {
          const row = found.get(id);
          return row && (row.point_ids.length || row.difficulty || row.ability_key);
        });
        change(useful, (labels, id) => fillBlanks(labels, found.get(id)));
        setReasons((current) => ({ ...current, ...Object.fromEntries(useful.map((id) => [id, found.get(id).reason || ""])) }));
        filled += useful.length;
        setProgress((current) => ({ done: Math.min(ids.length, (current ? current.done : 0) + part.length), total: ids.length }));
      }
      setPicked([]);
      setMessage((filled ? "给 " + filled + " 道题填了建议，还没有保存。请看一遍再保存。" : "这几道题没有找到合适的建议，请手动选。") + (notice ? notice + "。" : ""));
    } catch (reason) {
      setError(reasonText(reason));
    } finally {
      setProgress(null);
    }
  }

  async function save(ids) {
    setSaving(true);
    setError("");
    setMessage("");
    try {
      for (const part of chunks(ids, desk.save_limit)) {
        const sent = part.map((id) => ({ question_version_id: id, ...labelsOf(byId.get(id), drafts[id]) }));
        await call("/api/tagging/questions", { method: "PUT", body: JSON.stringify({ items: sent }) });
        const saved = new Map(sent.map((row) => [row.question_version_id, row]));
        setDesk((current) => ({ ...current, items: current.items.map((row) => ({ ...row, ...(saved.get(row.question_version_id) || {}) })) }));
        setDrafts((current) => Object.fromEntries(Object.entries(current).filter(([id]) => !saved.has(id))));
        setPicked((current) => current.filter((id) => !saved.has(id)));
      }
      setMessage("已保存 " + ids.length + " 道题");
    } catch (reason) {
      setError(reasonText(reason));
    } finally {
      setSaving(false);
    }
  }

  function leave(action) {
    if (draftCount) setLeaving(() => action);
    else action();
  }

  const allShown = shown.length > 0 && shown.every((row) => picked.includes(row.question_version_id));

  return (
    <main className="w-full min-h-screen bg-light-surface p-gutter-md lg:p-gutter-lg flex flex-col gap-gutter-md min-w-0">
      <header className="flex flex-col gap-gutter-xs">
        <button type="button" className={btnText + " self-start"} onClick={() => leave(onBack)}>返回题库</button>
        <div className="flex flex-wrap items-end justify-between gap-gutter-sm">
          <div>
            <h1 className="font-headline text-headline-lg">标注题目</h1>
            <p className="font-body text-body-md text-light-on-surface-variant">标好以后，错题才能对应到知识点，系统才能自动选题。</p>
          </div>
          {subjects.length > 1 ? (
            <select className={field + " max-w-40"} aria-label="学科" value={subject} disabled={busy} onChange={(event) => { const next = event.target.value; leave(() => setSubject(next)); }}>
              {subjects.map((row) => <option key={row.id} value={row.id}>{row.label}</option>)}
            </select>
          ) : null}
        </div>
      </header>
      {leaving ? (
        <div role="alert" className="rounded-lg bg-warning-container text-on-warning-container p-gutter-md flex flex-wrap items-center gap-gutter-sm">
          <p className="m-0 font-body text-body-md">还有 {draftCount} 道题没有保存，离开后要重新标。</p>
          <button type="button" className={btnOutline} onClick={() => setLeaving(null)}>继续标注</button>
          <button type="button" className={btnText} onClick={() => { const go = leaving; setLeaving(null); setDrafts({}); go(); }}>不保存，离开</button>
        </div>
      ) : null}
      {error ? (
        <div role="alert" className="flex flex-wrap items-center gap-gutter-sm">
          <p className="m-0 font-body text-body-md text-light-error">{error}</p>
          {!desk ? <button type="button" className={btnOutline} onClick={() => setTick((value) => value + 1)}>重新加载</button> : null}
        </div>
      ) : null}
      {!desk && !error ? <p className="font-body text-body-md text-light-on-surface-variant">正在载入题目</p> : null}
      {desk ? (
        <>
          <section className="flex flex-col gap-gutter-xs" aria-label="标注进度">
            <p className="m-0 font-title text-title-md tabular-nums">已标全 {done} / {items.length} 道</p>
            <div className="h-2 rounded-full bg-light-surface-container-high overflow-hidden" aria-hidden="true">
              <div className="h-full rounded-full bg-light-primary" style={{ width: (items.length ? Math.round((done / items.length) * 100) : 0) + "%" }} />
            </div>
          </section>
          {desk.points.length === 0 ? (
            <p role="status" className="m-0 rounded-lg bg-warning-container text-on-warning-container p-gutter-md font-body text-body-md">这个学科还没有知识点。先到<a className="underline" href="/knowledge">知识库</a>导入或新建，再回来标注。</p>
          ) : null}
          <div className="flex flex-wrap items-center gap-gutter-sm">
            <div className="bg-light-surface-container-high p-gutter-xs rounded-md flex gap-gutter-xs" role="group" aria-label="显示哪些题">
              <button type="button" className={onlyOpen ? segOn : segOff} aria-pressed={onlyOpen} onClick={() => setOnlyOpen(true)}>没标全 ({items.length - done})</button>
              <button type="button" className={onlyOpen ? segOff : segOn} aria-pressed={!onlyOpen} onClick={() => setOnlyOpen(false)}>全部 ({items.length})</button>
            </div>
            <input type="search" className={field + " flex-1 basis-60"} aria-label="搜索题干或题号" placeholder="搜索题干或题号" value={query} onChange={(event) => { setQuery(event.target.value); setLimit(PAGE); }} />
            <select className={field + " sm:max-w-64"} aria-label="课时" value={lesson} onChange={(event) => { setLesson(event.target.value); setLimit(PAGE); }}>
              <option value="">全部课时</option>
              {lessons.map((name) => <option key={name} value={name}>{name}</option>)}
            </select>
          </div>
          <div className="flex flex-wrap items-center gap-gutter-sm">
            <label className="inline-flex items-center gap-gutter-sm min-h-11 font-label text-label-lg cursor-pointer">
              <input
                type="checkbox"
                checked={allShown}
                disabled={!shown.length || busy}
                onChange={() => {
                  const ids = shown.map((row) => row.question_version_id);
                  setPicked((current) => (allShown ? current.filter((id) => !ids.includes(id)) : Array.from(new Set(current.concat(ids)))));
                }}
              />
              全选这一页
            </label>
            {progress ? (
              <>
                <p role="status" className="m-0 font-body text-body-md tabular-nums">正在给建议 {progress.done} / {progress.total}</p>
                <button type="button" className={btnText} onClick={() => { stopRef.current = true; }}>做完这一批就停</button>
              </>
            ) : (
              <button type="button" className={btnOutline} disabled={busy || !askable.length || !desk.points.length} onClick={suggest}>
                <Icon name="grade" />让系统给建议{askable.length ? "（" + askable.length + " 题）" : ""}
              </button>
            )}
          </div>
          {message ? <p role="status" className="m-0 font-body text-body-md text-light-on-surface-variant">{message}</p> : null}
          {shown.length === 0 ? (
            <p className="m-0 rounded-lg border border-light-outline-variant bg-light-surface-container-lowest p-gutter-lg font-body text-body-md text-light-on-surface-variant">
              {items.length === 0 ? "这个学科还没有题目。" : onlyOpen && done === items.length ? "全部标好了。" : "没有符合条件的题，换个条件试试。"}
            </p>
          ) : (
            <ul className="list-none m-0 p-0 rounded-lg border border-light-outline-variant bg-light-surface-container-lowest divide-y divide-light-outline-variant">
              {shown.map((row) => {
                const id = row.question_version_id;
                return (
                  <TagRow
                    key={id}
                    row={row}
                    labels={labelsOf(row, drafts[id])}
                    dirty={Boolean(drafts[id])}
                    reason={drafts[id] ? reasons[id] : ""}
                    picked={picked.includes(id)}
                    busy={busy}
                    groups={groups}
                    names={names}
                    abilities={desk.abilities}
                    maxPoints={maxPoints}
                    onPick={() => setPicked((current) => (current.includes(id) ? current.filter((item) => item !== id) : current.concat(id)))}
                    onEdit={(update) => editRow(id, update)}
                  />
                );
              })}
            </ul>
          )}
          {matched.length > shown.length ? <button type="button" className={btnOutline + " self-center"} onClick={() => setLimit((value) => value + PAGE)}>再显示 {Math.min(PAGE, matched.length - shown.length)} 道</button> : null}
          {picked.length ? (
            <section aria-label="批量设置" className="sticky bottom-16 lg:bottom-0 z-10 rounded-lg border border-light-outline-variant bg-light-surface-container-lowest shadow-md p-gutter-sm grid grid-cols-2 lg:flex lg:flex-wrap items-center gap-gutter-sm">
              <p className="m-0 col-span-2 font-label text-label-lg tabular-nums">选中 {picked.length} 道，统一设为</p>
              <PointSelect label="统一加知识点" groups={groups} disabled={busy} onChoose={(pointId) => change(picked, (labels) => addPoint(labels, pointId, maxPoints))} />
              <BulkSelect label="统一设难度" options={LEVELS.map((option) => [option.value, option.label])} disabled={busy} onChoose={(difficulty) => change(picked, (labels) => ({ ...labels, difficulty }))} />
              <BulkSelect label="统一设能力" options={desk.abilities.map((option) => [option.key, option.label])} disabled={busy} onChoose={(key) => change(picked, (labels) => ({ ...labels, ability_key: key }))} />
              <button type="button" className={btnText} disabled={busy} onClick={() => setPicked([])}>取消选择</button>
              <button type="button" className={btnPrimary + " lg:ml-auto"} disabled={busy || !ready.length} onClick={() => save(ready)}>{saving ? "正在保存" : "保存选中的 " + ready.length + " 道"}</button>
            </section>
          ) : null}
          {!picked.length && draftCount ? (
            <section aria-label="保存标注" className="sticky bottom-16 lg:bottom-0 z-10 rounded-lg border border-light-outline-variant bg-light-surface-container-lowest shadow-md p-gutter-sm flex items-center gap-gutter-sm">
              <p className="m-0 mr-auto font-label text-label-lg tabular-nums">{draftCount} 道没保存</p>
              <button type="button" className={btnText} disabled={busy} onClick={() => { setDrafts({}); setReasons({}); setMessage(""); }}>全部撤销</button>
              <button type="button" className={btnPrimary} disabled={busy} onClick={() => save(ready)}>{saving ? "正在保存" : "保存 " + ready.length + " 道"}</button>
            </section>
          ) : null}
        </>
      ) : null}
    </main>
  );
}

function TagRow({ row, labels, dirty, reason, picked, busy, groups, names, abilities, maxPoints, onPick, onEdit }) {
  const kind = typeLabel(row);
  return (
    <li className="p-gutter-md grid grid-cols-1 gap-gutter-sm lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1.2fr)_8rem_10rem] lg:items-start">
      <label className="min-w-0 flex items-start gap-gutter-sm cursor-pointer">
        <input className="mt-1 shrink-0" type="checkbox" checked={picked} disabled={busy} onChange={onPick} />
        <span className="min-w-0">
          <span className="formula block font-body text-body-md break-words">{formatMathText(row.stem || row.question_version_id)}</span>
          <span className="flex flex-wrap items-center gap-gutter-xs font-body text-body-sm text-light-on-surface-variant">
            {lessonName(row)}{kind ? " · " + kind : ""}{row.approved ? "" : " · 待核验"}
            {dirty ? <span className="px-gutter-xs rounded-full bg-warning-container text-on-warning-container font-label text-label-sm">没保存</span> : null}
          </span>
          {reason ? <span className="block font-body text-body-sm text-light-on-surface-variant">依据：{reason}</span> : null}
        </span>
      </label>
      <div className="min-w-0 flex flex-wrap items-center gap-gutter-xs">
        {labels.point_ids.map((id) => (
          <button key={id} type="button" disabled={busy} className="inline-flex items-center gap-1 min-h-11 px-gutter-sm rounded-full bg-light-on-primary-container text-light-primary font-label text-label-md disabled:opacity-50" aria-label={"去掉知识点 " + (names.get(id) || id)} onClick={() => onEdit((current) => ({ ...current, point_ids: current.point_ids.filter((item) => item !== id) }))}>
            {names.get(id) || "已停用的知识点"}<span aria-hidden="true">×</span>
          </button>
        ))}
        {labels.point_ids.length < maxPoints ? (
          <PointSelect label={labels.point_ids.length ? "再加一个知识点" : "选知识点"} groups={groups} disabled={busy} onChoose={(pointId) => onEdit((current) => addPoint(current, pointId, maxPoints))} />
        ) : null}
      </div>
      <select className={field} aria-label="难度" value={labels.difficulty} disabled={busy} onChange={(event) => { const difficulty = event.target.value; onEdit((current) => ({ ...current, difficulty })); }}>
        <option value="">选难度</option>
        {LEVELS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
      </select>
      <select className={field} aria-label="主要能力" value={labels.ability_key} disabled={busy} onChange={(event) => { const key = event.target.value; onEdit((current) => ({ ...current, ability_key: key })); }}>
        <option value="">选主要能力</option>
        {abilities.map((option) => <option key={option.key} value={option.key}>{option.label}</option>)}
      </select>
    </li>
  );
}

/** The select goes back to its label after each choice, because it adds rather than holds a value. */
function PointSelect({ label, groups, disabled, onChoose }) {
  return (
    <select className={field + " lg:max-w-52"} aria-label={label} value="" disabled={disabled} onChange={(event) => onChoose(event.target.value)}>
      <option value="">{label}</option>
      {groups.map((group) => (
        <optgroup key={group.name} label={group.name}>
          {group.rows.map((point) => <option key={point.point_id} value={point.point_id}>{point.name}</option>)}
        </optgroup>
      ))}
    </select>
  );
}

function BulkSelect({ label, options, disabled, onChoose }) {
  return (
    <select className={field + " lg:max-w-40"} aria-label={label} value="" disabled={disabled} onChange={(event) => { if (event.target.value) onChoose(event.target.value); }}>
      <option value="">{label}</option>
      {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
    </select>
  );
}
