import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { subjectLabel } from "./academic_subjects.js";
import { call, getSession } from "./auth.js";
import { MathRichText } from "./math_rich_text.jsx";
import { freshKey } from "./operation_key.js";
import { studentLabel } from "./student_label.js";
import { btnOutline, btnPrimary, btnText, chipOff, chipOn, field, segOff, segOn } from "./ui_tone.js";

const LEVEL = { basic: "基础", medium: "中等", hard: "较难" };
const KIND = { redo: "原题再做", verify: "换新题验证", practice: "练习" };
const FIRST_POINTS = 3;
const MOST_STUDENTS = 100;
const box = "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-sm min-w-0";
const small = "font-label text-label-md text-light-on-surface-variant";

/** Choose students and points, look at the questions, then print one sheet per student. */
export function ConsolidationPanel({ students, subject: asked = "", wantedStudents = [], wantedPoints = [], ticked = [] }) {
  const subjects = unique(students.map((row) => row.subject_id));
  const first = students.find((row) => row.student_id === wantedStudents[0]);
  const [chosenSubject, setChosenSubject] = useState(asked);
  const subject = chosenSubject || (first && first.subject_id) || subjects[0] || "math";
  const [data, setData] = useState(null);
  const [rows, setRows] = useState({});
  const [only, setOnly] = useState(ticked);
  const [group, setGroup] = useState("");
  const [perPoint, setPerPoint] = useState(2);
  const [redo, setRedo] = useState(true);
  const [sheets, setSheets] = useState(null);
  const [result, setResult] = useState(null);
  const [pdf, setPdf] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [round, setRound] = useState(0);
  const sent = useRef({ text: "", key: "" });
  const seeds = useRef({ wantedStudents, wantedPoints, ticked });
  const previewBox = useRef(null);

  // On a narrow screen the preview sits below the students, so bring it into view.
  const shown = Boolean(sheets);
  useEffect(() => {
    const node = previewBox.current;
    if (shown && node && node.scrollIntoView && window.innerWidth < 1280) node.scrollIntoView({ block: "start" });
  }, [shown]);

  useEffect(() => () => { if (pdf) URL.revokeObjectURL(pdf); }, [pdf]);

  useEffect(() => {
    let live = true;
    setData(null);
    setSheets(null);
    call("/api/practice/consolidation/weak-points?subject_id=" + encodeURIComponent(subject)).then(
      (body) => {
        if (!live) return;
        setData(body);
        setRows(startRows(body, seeds.current));
        setError("");
      },
      (reason) => live && setError(messageOf(reason, "薄弱知识点暂时读不到")),
    );
    return () => { live = false; };
  }, [subject, round]);

  const names = useMemo(() => Object.fromEntries(((data && data.all_points) || []).map((row) => [row.point_id, row.name])), [data]);
  const weak = useMemo(() => Object.fromEntries(((data && data.students) || []).map((row) => [row.student_id, row])), [data]);
  const classOf = (id) => (students.find((row) => row.student_id === id) || {}).class_name || "";
  const classes = unique(Object.keys(rows).map(classOf));
  const label = (id) => studentLabel(id, students);
  const listed = Object.keys(rows).filter((id) => !group || classOf(id) === group).sort((left, right) => label(left).localeCompare(label(right), "zh", { numeric: true }));
  const bare = ((data && data.students) || []).reduce((sum, row) => sum + row.unlabeled_count, 0);
  const picked = Object.keys(rows).filter((id) => rows[id].on);
  const ready = picked.filter((id) => rows[id].points.length || only.some((row) => row.student_id === id));
  const across = ((data && data.points) || []).slice(0, 12);

  function change(edit) {
    setRows(edit);
    setSheets(null);
    setResult(null);
    setPdf("");
  }

  const toggleStudent = (id) => change((now) => ({ ...now, [id]: { ...now[id], on: !now[id].on } }));
  const togglePoint = (id, point) => change((now) => ({
    ...now,
    [id]: { on: true, points: now[id].points.includes(point) ? now[id].points.filter((item) => item !== point) : now[id].points.concat([point]).slice(0, data.max_points) },
  }));

  /** One tap on a point: everyone listed who is weak there gets exactly this point. */
  function pickPoint(point) {
    change((now) => Object.fromEntries(Object.entries(now).map(([id, row]) => {
      const has = listed.includes(id) && ((weak[id] || {}).points || []).some((item) => item.point_id === point);
      return [id, has ? { on: true, points: [point] } : { ...row, on: false }];
    })));
  }

  function setAll(on) {
    change((now) => Object.fromEntries(Object.entries(now).map(([id, row]) => [id, listed.includes(id) ? { ...row, on } : row])));
  }

  async function preview(current = rows) {
    setBusy("preview");
    setError("");
    setResult(null);
    setPdf("");
    try {
      const body = await call("/api/practice/consolidation/preview", {
        method: "POST",
        body: JSON.stringify({
          subject_id: subject,
          per_point: perPoint,
          include_redo: redo,
          students: ready.map((id) => ({
            student_id: id,
            point_ids: current[id].points,
            mistake_ids: only.filter((row) => row.student_id === id).map((row) => row.mistake_id),
          })),
        }),
      });
      setSheets((body.students || []).sort((left, right) => label(left.student_id).localeCompare(label(right.student_id), "zh", { numeric: true })));
    } catch (reason) {
      setError(messageOf(reason, "没有排出题目"));
    } finally {
      setBusy("");
    }
  }

  function removeItem(id, version) {
    setResult(null);
    setPdf("");
    setSheets((now) => now.map((row) => (row.student_id === id ? { ...row, items: row.items.filter((item) => item.question_version_id !== version) } : row)));
  }

  function addPrerequisite(id, point) {
    const next = { ...rows, [id]: { on: true, points: rows[id].points.concat([point]).slice(0, data.max_points) } };
    setRows(next);
    preview(next);
  }

  // The same sheets sent twice, or sent again after a lost reply or a partial failure, keep the papers already made.
  async function print() {
    const filled = sheets.filter((row) => row.items.length);
    const body = {
      subject_id: subject,
      template_id: "builtin-default",
      students: filled.map((row) => ({
        student_id: row.student_id,
        point_ids: row.point_ids,
        items: row.items.map((item) => ({ question_version_id: item.question_version_id, kind: item.kind, mistake_id: item.mistake_id })),
      })),
    };
    const text = JSON.stringify(body);
    if (sent.current.text !== text) sent.current = { text, key: freshKey() };
    setBusy("print");
    setError("");
    try {
      const made = await call("/api/practice/consolidation/papers", { method: "POST", body: JSON.stringify({ ...body, operation_key: sent.current.key }) });
      setResult(made);
      const ids = (made.results || []).map((row) => row.paper_id).filter(Boolean);
      if (ids.length) setPdf(await bundle(ids));
    } catch (reason) {
      setError(messageOf(reason, "巩固单没有生成"));
    } finally {
      setBusy("");
    }
  }

  if (!data) return error ? <p className="error" role="alert">{error}</p> : <p className="note">正在汇总错题</p>;

  const failed = ((result && result.results) || []).filter((row) => !row.paper_id);
  const made = ((result && result.results) || []).length - failed.length;
  const missed = Object.values((result && result.unlinked) || {}).reduce((sum, value) => sum + value, 0);
  const printable = (sheets || []).filter((row) => row.items.length);

  return (
    <div className="flex flex-col gap-gutter-md min-w-0">
      {error ? <p className="error break-words" role="alert">{error}</p> : null}
      <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] gap-gutter-md items-start min-w-0">
      <section className={box} aria-label="选学生和知识点">
        <div className="flex flex-wrap items-end gap-gutter-sm">
          {subjects.length > 1 ? (
            <label className="flex flex-col gap-gutter-xs w-32"><span className={small}>学科</span>
              <select className={field} aria-label="学科" value={subject} onChange={(event) => { setOnly([]); seeds.current = { wantedStudents: [], wantedPoints: [], ticked: [] }; setChosenSubject(event.target.value); }}>
                {subjects.map((value) => <option key={value} value={value}>{subjectLabel(value)}</option>)}
              </select>
            </label>
          ) : null}
          {classes.length > 1 ? (
            <label className="flex flex-col gap-gutter-xs w-40"><span className={small}>班级</span>
              <select className={field} aria-label="班级" value={group} onChange={(event) => setGroup(event.target.value)}>
                <option value="">全部</option>
                {classes.map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>
          ) : null}
          <button type="button" className={btnText} disabled={!listed.length} onClick={() => setAll(true)}>全选</button>
          <button type="button" className={btnText} disabled={!picked.length} onClick={() => setAll(false)}>全不选</button>
        </div>
        {across.length ? (
          <div className="flex flex-col gap-gutter-xs">
            <p className={small}>按知识点选人：点一个，选中所有在这里出错的学生</p>
            <div className="flex flex-wrap gap-gutter-xs" role="group" aria-label="按知识点选人">
              {across.map((row) => <button key={row.point_id} type="button" className={chipOff} onClick={() => pickPoint(row.point_id)}>{row.name}　{row.student_count} 人</button>)}
            </div>
          </div>
        ) : null}
        {bare ? <p className={small}>共 {bare} 道错题没标知识点，没算进上面。<Link className={btnText} to="/?view=tagging">去标注</Link></p> : null}
        {only.length ? (
          <p className="note">只放入你勾选的 {only.length} 道错题。<button type="button" className={btnText} onClick={() => { setOnly([]); change((now) => now); }}>改为这些学生的全部错题</button></p>
        ) : null}
        {listed.length ? (
          <ul className="flex flex-col divide-y divide-light-outline-variant list-none p-0 m-0">
            {listed.map((id) => <StudentRow key={id} id={id} name={label(id)} row={rows[id]} weak={weak[id]} names={names} onStudent={toggleStudent} onPoint={togglePoint} />)}
          </ul>
        ) : <p className="note">还没有要补的知识点。批改时判「错」「部分对」或「未答」的题会自动汇总到这里。</p>}
      </section>

      <div className="flex flex-col gap-gutter-md min-w-0 xl:sticky xl:top-gutter-md xl:max-h-[calc(100vh-2rem)] xl:overflow-y-auto">
      <section className={box + " sm:flex-row sm:flex-wrap sm:items-center sm:justify-between"} aria-label="出题设置">
        <div className="flex flex-wrap items-center gap-gutter-md">
          <div className="flex items-center gap-gutter-xs">
            <span className={small}>每个知识点新题</span>
            <div role="group" aria-label="每个知识点新题" className="flex p-1 rounded-lg bg-light-surface-container">
              {[1, 2, 3, 5].map((value) => <button key={value} type="button" className={perPoint === value ? segOn : segOff} aria-pressed={perPoint === value} onClick={() => { setPerPoint(value); setSheets(null); }}>{value} 道</button>)}
            </div>
          </div>
          <label className="flex items-center gap-gutter-xs min-h-11"><input type="checkbox" checked={redo} onChange={() => { setRedo((on) => !on); setSheets(null); }} />放入做错的原题</label>
        </div>
        <button type="button" className={sheets ? btnOutline : btnPrimary} disabled={Boolean(busy) || !ready.length || ready.length > MOST_STUDENTS} onClick={() => preview()}>
          {busy === "preview" ? "正在排题" : ready.length > MOST_STUDENTS ? "一次最多 " + MOST_STUDENTS + " 人" : "预览题目（" + ready.length + " 人）"}
        </button>
      </section>

      {sheets ? (
        <section ref={previewBox} className="flex flex-col gap-gutter-sm min-w-0" aria-label="巩固单预览">
          <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
            <h2 className="font-title text-title-lg">预览</h2>
            {!result || failed.length || !pdf ? (
              <button type="button" className={btnPrimary} disabled={Boolean(busy) || !printable.length} onClick={print}>
                {busy === "print" ? "正在生成" : failed.length ? "补出没成功的 " + failed.length + " 份" : "生成 PDF（" + printable.length + " 份）"}
              </button>
            ) : null}
          </div>
          {result ? (
            <div className="note" role="status">
              <p>已生成 {made} 份，每名学生一份。收回后照常拍照批改，结果会回到错题中心。</p>
              {failed.map((row) => <p key={row.student_id}>{label(row.student_id)} 没有成功：{row.message || row.code || "请重试"}</p>)}
              {missed ? <p>有 {missed} 道错题在预览之后已经另外出过卷，这次按普通练习计。</p> : null}
              {result.heading_printed === false ? <p>当前版式的卷头放不下知识点名称，所以没有印。</p> : null}
              <button type="button" className={btnText} onClick={() => { seeds.current = { wantedStudents: [], wantedPoints: [], ticked: [] }; setOnly([]); setResult(null); setPdf(""); setRound((now) => now + 1); }}>再出一批</button>
            </div>
          ) : null}
          {pdf ? (
            <div className={box}>
              <a className={btnOutline + " self-start"} href={pdf} target="_blank" rel="noreferrer">在新标签页打开并打印</a>
              <iframe className="w-full min-h-[70vh] border border-light-outline-variant rounded" title="巩固单 PDF" src={pdf} />
            </div>
          ) : null}
          <div className="flex flex-col gap-gutter-md">
            {sheets.map((sheet) => <Sheet key={sheet.student_id} sheet={sheet} name={label(sheet.student_id)} locked={Boolean(result) || Boolean(busy)} onRemove={removeItem} onAdd={addPrerequisite} />)}
          </div>
        </section>
      ) : <p className="note">选好学生和知识点后点「预览题目」。先补前置知识点，再由易到难；预览不会生成试卷。</p>}
      </div>
      </div>
    </div>
  );
}

function StudentRow({ id, name, row, weak, names, onStudent, onPoint }) {
  const counts = Object.fromEntries(((weak && weak.points) || []).map((item) => [item.point_id, item.wrong_count]));
  const shown = unique([...Object.keys(counts), ...row.points]);
  const rest = Object.keys(names).filter((point) => !shown.includes(point));
  const notes = [
    weak && weak.unlabeled_count ? weak.unlabeled_count + " 道错题没标知识点" : "",
    weak && weak.waiting_count ? weak.waiting_count + " 道已出卷，等批改" : "",
    weak && weak.recheck_count ? weak.recheck_count + " 道待复核，未计入" : "",
  ].filter(Boolean);
  return (
    <li className="grid grid-cols-1 sm:grid-cols-[11rem_minmax(0,1fr)] gap-gutter-xs py-gutter-sm" data-student-id={id}>
      <label className="flex items-center gap-gutter-xs min-h-11 min-w-0 font-title text-title-sm">
        <input type="checkbox" checked={row.on} onChange={() => onStudent(id)} />
        <span className="truncate">{name}</span>
      </label>
      <div className="flex flex-col gap-gutter-xs min-w-0">
        <div className="flex flex-wrap items-center gap-gutter-xs">
          {shown.map((point) => {
            const on = row.on && row.points.includes(point);
            return <button key={point} type="button" className={on ? chipOn : chipOff} aria-pressed={on} onClick={() => onPoint(id, point)}>{names[point] || "已停用"}{counts[point] ? "　错 " + counts[point] : ""}</button>;
          })}
          {rest.length ? (
            <select className={field + " max-w-40 min-h-11"} aria-label={"给" + name + "加知识点"} value="" onChange={(event) => event.target.value && onPoint(id, event.target.value)}>
              <option value="">加知识点</option>
              {rest.map((point) => <option key={point} value={point}>{names[point]}</option>)}
            </select>
          ) : null}
        </div>
        {notes.length ? <p className={small}>{notes.join(" · ")}</p> : null}
      </div>
    </li>
  );
}

function Sheet({ sheet, name, locked, onRemove, onAdd }) {
  return (
    <article className={box} aria-label={name + "的巩固单"}>
      <h3 className="font-title text-title-md">{name}<span className={small}>　{sheet.items.length} 题</span></h3>
      {sheet.gaps.map((gap) => <p key={gap.point_id} className={small}>{gapText(gap)}</p>)}
      {sheet.withdrawn_count ? <p className={small}>{sheet.withdrawn_count} 道原题已经下架，没有放入。</p> : null}
      {sheet.trimmed ? <p className={small}>题目太多，后面的没有放入。</p> : null}
      {sheet.items.length ? (
        <ol className="flex flex-col divide-y divide-light-outline-variant list-none p-0 m-0">
          {sheet.items.map((item, index) => (
            <li key={item.question_version_id} className="flex items-start gap-gutter-sm py-gutter-xs">
              <div className="flex-1 min-w-0">
                <div className="flex gap-gutter-xs min-w-0"><span className="tabular-nums">{index + 1}.</span><div className="min-w-0 break-words line-clamp-3"><MathRichText text={item.stem || ""} /></div></div>
                <p className={small}>{[KIND[item.kind], item.point_name || "未标知识点", LEVEL[item.difficulty], item.prerequisite_of ? "「" + item.prerequisite_of + "」的前置" : ""].filter(Boolean).join(" · ")}</p>
              </div>
              {locked ? null : <button type="button" className={btnText} aria-label={"移除第 " + (index + 1) + " 题"} onClick={() => onRemove(sheet.student_id, item.question_version_id)}>移除</button>}
            </li>
          ))}
        </ol>
      ) : <p className="note">没有可用的题，这名学生这次不出卷。</p>}
      {!locked && sheet.prerequisites.length ? (
        <div className="flex flex-wrap items-center gap-gutter-xs">
          <span className={small}>先补前置：</span>
          {sheet.prerequisites.map((row) => <button key={row.point_id} type="button" className={chipOff} onClick={() => onAdd(sheet.student_id, row.point_id)}>加上 {row.name}{row.weak ? "（也出过错）" : ""}</button>)}
        </div>
      ) : null}
    </article>
  );
}

function gapText(gap) {
  const lacks = (gap.lacks || []).map((level) => LEVEL[level]).filter(Boolean);
  return "「" + gap.name + "」还缺 " + gap.missing_count + " 道没做过的题" + (lacks.length ? "，缺的是" + lacks.join("、") + "题" : "") + "。";
}

/** Everyone starts off with the points they miss most. Students named in the link start ticked. */
function startRows(body, { wantedStudents, wantedPoints, ticked }) {
  const known = new Set((body.all_points || []).map((row) => row.point_id));
  const rows = {};
  (body.students || []).forEach((row) => {
    rows[row.student_id] = { on: false, points: row.points.slice(0, FIRST_POINTS).map((item) => item.point_id) };
  });
  wantedStudents.forEach((id) => {
    const extra = wantedPoints.filter((point) => known.has(point));
    rows[id] = { on: true, points: extra.length ? extra : (rows[id] || { points: [] }).points };
  });
  unique(ticked.map((row) => row.student_id)).forEach((id) => {
    const points = unique(ticked.filter((row) => row.student_id === id).flatMap((row) => row.point_ids || [])).filter((point) => known.has(point));
    rows[id] = { on: true, points: points.slice(0, body.max_points) };
  });
  return rows;
}

async function bundle(ids) {
  const session = getSession();
  const response = await fetch("/api/practice/papers/print-bundle", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", Accept: "application/pdf", "X-K12-CSRF": (session && session.csrf_token) || "" },
    body: JSON.stringify({ paper_ids: ids }),
  });
  if (!response.ok) throw new Error("巩固单已经生成，但 PDF 没有打开。再点一次「生成 PDF」，不会重复出卷。");
  return URL.createObjectURL(await response.blob());
}

function messageOf(reason, fallback) {
  return (reason && reason.message) || fallback;
}

function unique(values) {
  return [...new Set(values.filter(Boolean))];
}
