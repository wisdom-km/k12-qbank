import { useEffect, useMemo, useRef, useState } from "react";
import { isoToday } from "./academic_subjects.js";
import { reasonText } from "./error_text.js";
import { Icon } from "./icons.jsx";
import {
  ALL_POINTS,
  audienceBody,
  booksOf,
  chaptersOf,
  isFull,
  lackText,
  mergeSteps,
  moveStep,
  stepKey,
  stepsBody,
  togglePoints,
} from "./lesson_builder_state.js";
import { MathRichText } from "./math_rich_text.jsx";
import { formatMathText } from "./math_text.js";
import { btnOutline, btnPrimary, btnText, field } from "./ui_tone.js";
import { ClassroomTool } from "./widgets/index.jsx";

const BASE = "/api/practice/teaching";
const KIND = { card: "知识卡", question: "例题", interactive: "互动", note: "讲解" };
const box = "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md min-w-0 flex flex-col gap-gutter-sm";
const hint = "m-0 font-body text-body-sm text-light-on-surface-variant";
const chip = "inline-flex items-center gap-1 min-h-11 px-gutter-sm rounded-full border font-label text-label-lg text-left disabled:opacity-50 ";
const chipPlain = chip + "border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface hover:bg-light-surface-container";
const chipPicked = chip + "border-light-primary bg-light-primary text-light-on-primary";
const chipWeak = chip + "border-transparent bg-warning-container text-on-warning-container";

/** Pick what to teach, look over the lesson, start. A class is optional. */
export function LessonBuilder({ call, subject, courses, students, questions, navigate, onPlan, onSession }) {
  const [content, setContent] = useState(null);
  const [source, setSource] = useState(ALL_POINTS);
  const [query, setQuery] = useState("");
  const [picked, setPicked] = useState([]);
  const [audience, setAudience] = useState("");
  const [weak, setWeak] = useState(null);
  const [draft, setDraft] = useState(null);
  const [steps, setSteps] = useState([]);
  const [title, setTitle] = useState("");
  const [titled, setTitled] = useState(false);
  const [edited, setEdited] = useState(false);
  const [adding, setAdding] = useState("");
  const [day, setDay] = useState(isoToday);
  const [busy, setBusy] = useState("");
  const [drafting, setDrafting] = useState(false);
  const [error, setError] = useState("");
  const drafted = useRef([]);
  const serial = useRef(0);
  const lesson = useRef(null);

  useEffect(() => {
    let live = true;
    setContent(null);
    setPicked([]);
    setAudience("");
    setError("");
    call(BASE + "/content?subject_id=" + subject)
      .then((body) => {
        if (!live) return;
        const loaded = { nodes: [], points: [], widgets: [], max_points: 12, ...body };
        const books = booksOf(loaded.nodes);
        setContent(loaded);
        setSource(books.length ? books[0].key : ALL_POINTS);
      })
      .catch((reason) => live && setError(reasonText(reason)));
    return () => {
      live = false;
    };
  }, [call, subject]);

  useEffect(() => {
    setWeak(null);
    if (!audience) return undefined;
    let live = true;
    call(BASE + "/weak-points", { method: "POST", body: JSON.stringify({ subject_id: subject, ...audienceBody(audience) }) })
      .then((body) => live && setWeak(body))
      .catch((reason) => live && setError(reasonText(reason)));
    return () => {
      live = false;
    };
  }, [call, subject, audience]);

  useEffect(() => {
    if (!picked.length) {
      setDraft(null);
      setSteps((current) => (edited ? current.filter((step) => !step.point_id) : []));
      drafted.current = [];
      return undefined;
    }
    let live = true;
    setDrafting(true);
    call(BASE + "/draft", { method: "POST", body: JSON.stringify({ subject_id: subject, point_ids: picked, ...audienceBody(audience) }) })
      .then((body) => {
        if (!live) return;
        const before = drafted.current;
        drafted.current = picked;
        setDraft(body);
        setSteps((current) => mergeSteps(current, body.steps, { edited, before, after: picked }));
        if (!titled) setTitle(body.title);
        setError("");
      })
      .catch((reason) => live && setError(reasonText(reason)))
      .finally(() => live && setDrafting(false));
    return () => {
      live = false;
    };
    // edited and titled are read when an answer arrives. They must not ask for a new draft.
  }, [call, subject, picked, audience]);

  const books = useMemo(() => booksOf(content ? content.nodes : []), [content]);
  const chapters = useMemo(() => (content ? chaptersOf(content, source, query) : []), [content, source, query]);
  const names = useMemo(() => new Map((content ? content.points : []).map((row) => [row.point_id, row.name])), [content]);
  const limit = content ? content.max_points : 12;
  const full = picked.length >= limit;
  const ready = steps.length > 0 && !busy && !drafting;

  const toggle = (ids) => setPicked((current) => togglePoints(current, ids, limit));

  function edit(update) {
    setEdited(true);
    setSteps(update);
  }

  function add(step) {
    serial.current += 1;
    edit((current) => current.concat({ ...step, key: "own-" + serial.current }));
    setAdding("");
  }

  async function run(name, work) {
    setBusy(name);
    setError("");
    try {
      await work();
    } catch (reason) {
      setError(reasonText(reason));
    } finally {
      setBusy("");
    }
  }

  function saveSession(date) {
    return call(BASE + "/sessions", {
      method: "POST",
      body: JSON.stringify({
        subject_id: subject,
        course_id: audienceBody(audience).course_id,
        title: title.trim() || "未命名课次",
        scheduled_on: date,
        planned_steps: stepsBody(steps),
      }),
    });
  }

  const start = () => run("start", async () => {
    const saved = await saveSession(isoToday());
    await call(BASE + "/sessions/" + saved.session_id + "/presentation/start", { method: "POST", body: "{}" });
    if (navigate) navigate("/teaching/sessions/" + saved.session_id + "/present");
  });

  const schedule = () => run("schedule", async () => onSession(await saveSession(day)));

  const keep = () => run("plan", async () => onPlan(await call(BASE + "/plans", {
    method: "POST",
    body: JSON.stringify({ subject_id: subject, title: title.trim() || "未命名教案", plan_kind: "template", path_mode: "custom", point_ids: picked, steps: stepsBody(steps) }),
  })));

  if (!content) return error ? <p role="alert" className="font-body text-body-md text-light-error">{error}</p> : <p role="status" className={hint}>正在载入知识点</p>;
  if (!content.points.length) {
    return (
      <div className={box + " items-start"}>
        <h2 className="font-title text-title-md">这个学科还没有知识点</h2>
        <p className={hint}>先在知识库里导入教材目录或新建知识点，再回来选这节课讲什么。</p>
        <a className={btnPrimary} href="/knowledge">去知识库</a>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-gutter-md items-start min-w-0">
      <section className={box} aria-label="选内容">
        <div className="flex flex-wrap items-baseline justify-between gap-gutter-xs">
          <h2 className="font-title text-title-md">这节课讲什么</h2>
          <span className={hint + " tabular-nums"}>已选 {picked.length} / {limit}</span>
          {steps.length ? <button type="button" className={btnText + " xl:hidden"} onClick={() => lesson.current.scrollIntoView({ behavior: "smooth", block: "start" })}>看排好的 {steps.length} 步</button> : null}
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
          <select aria-label="教材" className={field} value={source} onChange={(event) => setSource(event.target.value)}>
            {books.map((book) => <option key={book.key} value={book.key}>{book.label}</option>)}
            <option value={ALL_POINTS}>不按教材，看全部知识点</option>
          </select>
          <input aria-label="搜索知识点" type="search" className={field} placeholder="搜索知识点，例如：绝对值" value={query} onChange={(event) => setQuery(event.target.value)} />
        </div>
        <select aria-label="给谁讲" className={field} value={audience} onChange={(event) => setAudience(event.target.value)}>
          <option value="">给谁讲：先不指定</option>
          {courses.length ? <optgroup label="小班">{courses.map((row) => <option key={row.course_id} value={"course:" + row.course_id}>{row.title}（{(row.student_ids || []).length} 人）</option>)}</optgroup> : null}
          {students.length ? <optgroup label="单个学生">{students.map((row) => <option key={row.student_id} value={"student:" + row.student_id}>{row.name}</option>)}</optgroup> : null}
        </select>
        {weak ? (
          <div className="rounded bg-light-surface-container-low p-gutter-sm flex flex-col gap-gutter-xs" aria-label="常错的知识点" role="group">
            {weak.points.length ? (
              <>
                <p className={hint}>他们常错，点一下加进这节课：</p>
                <div className="flex flex-wrap gap-gutter-xs">
                  {weak.points.slice(0, 8).map((row) => (
                    <button key={row.point_id} type="button" aria-pressed={picked.includes(row.point_id)} disabled={full && !picked.includes(row.point_id)} className={picked.includes(row.point_id) ? chipPicked : chipWeak} onClick={() => toggle([row.point_id])}>
                      {row.name}{weak.student_count > 1 ? " · " + row.student_count + " 人" : ""}
                    </button>
                  ))}
                </div>
              </>
            ) : <p className={hint}>还没有能对应到知识点的错题。</p>}
            {weak.unlabeled_question_count ? <p className={hint}>另有 {weak.unlabeled_question_count} 道错题没标知识点。<a className="underline" href="/?view=tagging">去标注</a></p> : null}
          </div>
        ) : null}
        {full ? <p role="status" className={hint}>一节课最多选 {limit} 个知识点。</p> : null}
        <div className="flex flex-col gap-gutter-md xl:max-h-[62vh] xl:overflow-y-auto min-w-0">
          {chapters.map((chapter) => (
            <section key={chapter.title} aria-label={chapter.title} className="flex flex-col gap-gutter-sm min-w-0">
              <h3 className="m-0 font-title text-title-sm font-semibold">{chapter.title}</h3>
              {chapter.units.map((unit) => {
                const ids = unit.points.map((row) => row.point_id);
                return (
                  <div key={unit.id} className="flex flex-col gap-gutter-xs min-w-0">
                    {unit.title ? (
                      <div className="flex items-center justify-between gap-gutter-sm">
                        <span className="font-body text-body-md text-light-on-surface-variant min-w-0 break-words">{unit.title}</span>
                        {ids.length > 1 ? <button type="button" className={btnText + " shrink-0"} disabled={full && !ids.every((id) => picked.includes(id))} onClick={() => toggle(ids)}>{ids.every((id) => picked.includes(id)) ? "取消整节" : "选整节"}</button> : null}
                      </div>
                    ) : null}
                    <div className="flex flex-wrap gap-gutter-xs">
                      {unit.points.map((row) => {
                        const on = picked.includes(row.point_id);
                        return (
                          <button key={row.point_id} type="button" aria-pressed={on} disabled={full && !on} className={on ? chipPicked : chipPlain} onClick={() => toggle([row.point_id])}>
                            {row.name}
                            <span className="font-body text-body-sm opacity-75 tabular-nums">{stockText(row)}</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </section>
          ))}
          {chapters.length ? null : <p className={hint}>没有找到。换个词，或者在上面换一本教材。</p>}
        </div>
      </section>

      <section ref={lesson} className={box + " scroll-mt-20 xl:sticky xl:top-gutter-md"} aria-label="这节课">
        {steps.length || picked.length ? (
          <>
            <input aria-label="课名" className={field + " !text-title-md font-title"} value={title} placeholder="这节课的名字" onChange={(event) => { setTitle(event.target.value); setTitled(true); }} />
            {draft && draft.prerequisites.length ? (
              <div className="flex flex-wrap items-center gap-gutter-xs">
                <span className={hint}>需要先会：</span>
                {draft.prerequisites.map((row) => (
                  <button key={row.point_id} type="button" disabled={full} className={row.student_count ? chipWeak : chipPlain} onClick={() => toggle([row.point_id])}>
                    <Icon name="plus" />{row.name}{row.student_count ? " · " + row.student_count + " 人错过" : ""}
                  </button>
                ))}
              </div>
            ) : null}
            <ol className="list-none m-0 p-0 flex flex-col divide-y divide-light-outline-variant xl:max-h-[46vh] xl:overflow-y-auto min-w-0" aria-busy={drafting}>
              {steps.map((step, index) => (
                <Step
                  key={stepKey(step)}
                  call={call}
                  step={step}
                  index={index}
                  last={index === steps.length - 1}
                  onChange={(patch) => edit((current) => current.map((row, at) => (at === index ? { ...row, ...patch } : row)))}
                  onMove={(by) => edit((current) => moveStep(current, index, by))}
                  onRemove={() => edit((current) => current.filter((_, at) => at !== index))}
                />
              ))}
            </ol>
            {draft && draft.trimmed ? <p className={hint}>内容较多，每个知识点只放了一部分。可以少选几个，或者自己增减。</p> : null}
            {draft && draft.lacking.length ? (
              <p className={hint}>{draft.lacking.map(lackText).join("；")}。可以<a className="underline" href="/knowledge">去知识库补卡片</a>，或者<a className="underline" href="/?view=tagging">去标注题目</a>。</p>
            ) : null}
            <AddStep open={adding} full={isFull(steps)} questions={questions} widgets={content.widgets} onOpen={setAdding} onAdd={add} />
            {error ? <p role="alert" className="m-0 font-body text-body-md text-light-error">{error}</p> : null}
            <div className="flex flex-wrap items-center gap-gutter-sm pt-gutter-sm border-t border-light-outline-variant max-xl:sticky max-xl:bottom-16 lg:max-xl:bottom-0 bg-light-surface-container-lowest">
              <button type="button" id="lesson-start" className={btnPrimary} disabled={!ready} onClick={start}>{busy === "start" ? "正在打开" : "直接开讲"}</button>
              <button type="button" className={btnOutline} disabled={!ready} onClick={keep}>{busy === "plan" ? "正在保存" : "存成教案"}</button>
              <details className="min-w-0">
                <summary className={btnText + " cursor-pointer list-none"}>排到别的日子</summary>
                <div className="flex flex-wrap items-center gap-gutter-sm pt-gutter-xs">
                  <input type="date" aria-label="上课日期" className={field + " !w-44"} value={day} onChange={(event) => setDay(event.target.value)} />
                  <button type="button" className={btnOutline} disabled={!ready || !day} onClick={schedule}>{busy === "schedule" ? "正在保存" : "排好"}</button>
                </div>
              </details>
            </div>
          </>
        ) : (
          <div className="py-gutter-lg flex flex-col gap-gutter-xs">
            <h2 className="font-title text-title-md">选好内容，这节课就排好了</h2>
            <p className={hint}>选一个或多个知识点，可以跨章节、跨教材。系统会按先修顺序放好知识卡、互动和例题，您再增减。</p>
            <p className={hint}>不用先建小班也能直接上课。选了小班或学生，会提示他们常错的知识点。</p>
            {error ? <p role="alert" className="m-0 font-body text-body-md text-light-error">{error}</p> : null}
          </div>
        )}
        {picked.length ? <p className="sr-only" role="status">已选：{picked.map((id) => names.get(id)).join("、")}</p> : null}
      </section>
    </div>
  );
}

function stockText(row) {
  return [row.card_count ? row.card_count + " 卡" : "", row.question_count ? row.question_count + " 题" : "", row.widget ? "可互动" : ""].filter(Boolean).join(" · ");
}

function Step({ call, step, index, last, onChange, onMove, onRemove }) {
  const [sections, setSections] = useState(null);
  const [failed, setFailed] = useState("");
  const [trying, setTrying] = useState(false);
  const own = step.step_type === "note";

  async function look() {
    if (sections) {
      setSections(null);
      return;
    }
    setFailed("");
    try {
      const body = await call("/api/knowledge/cards/" + step.card_id);
      setSections((body.active_version && body.active_version.sections) || []);
    } catch (reason) {
      setFailed(reasonText(reason));
    }
  }

  return (
    <li className="py-gutter-sm flex items-start gap-gutter-sm min-w-0">
      <span className="shrink-0 w-6 pt-gutter-xs text-right font-label text-label-md text-light-on-surface-variant tabular-nums">{index + 1}</span>
      <div className="flex-1 min-w-0 flex flex-col gap-gutter-xs">
        <span className="font-label text-label-md text-light-on-surface-variant">{KIND[step.step_type]}</span>
        {own ? (
          <>
            <input aria-label={"第 " + (index + 1) + " 步标题"} className={field} value={step.title} onChange={(event) => onChange({ title: event.target.value })} />
            <textarea aria-label={"第 " + (index + 1) + " 步投到大屏上的内容"} className={field} rows={2} placeholder="投到大屏上的内容，可以留空" value={step.public_body || ""} onChange={(event) => onChange({ public_body: event.target.value })} />
          </>
        ) : <span className="font-title text-title-sm break-words">{step.title}</span>}
        {step.preview ? <span className="formula font-body text-body-md break-words">{formatMathText(step.preview)}</span> : null}
        {step.step_type === "card" ? <button type="button" className={btnText + " self-start !px-0"} aria-expanded={Boolean(sections)} onClick={look}>{sections ? "收起内容" : "看内容"}</button> : null}
        {step.widget ? <button type="button" className={btnText + " self-start !px-0"} aria-expanded={trying} onClick={() => setTrying((now) => !now)}>{trying ? "收起" : "试一试"}</button> : null}
        {trying ? <div className="rounded border border-light-outline-variant p-gutter-sm min-w-0"><ClassroomTool name={step.widget} /></div> : null}
        {failed ? <p role="alert" className="m-0 font-body text-body-sm text-light-error">{failed}</p> : null}
        {sections ? sections.map((row, at) => (
          <div key={at} className="rounded bg-light-surface-container-low p-gutter-sm min-w-0 overflow-x-auto">
            <p className="m-0 font-label text-label-md text-light-on-surface-variant">{row.heading}</p>
            <MathRichText text={row.body || ""} />
          </div>
        )) : null}
      </div>
      <span className="shrink-0 flex">
        <IconButton name="arrow-up" label={"上移第 " + (index + 1) + " 步"} disabled={index === 0} onClick={() => onMove(-1)} />
        <IconButton name="arrow-down" label={"下移第 " + (index + 1) + " 步"} disabled={last} onClick={() => onMove(1)} />
        <IconButton name="close" label={"去掉第 " + (index + 1) + " 步"} onClick={onRemove} />
      </span>
    </li>
  );
}

function IconButton({ name, label, disabled = false, onClick }) {
  return (
    <button type="button" aria-label={label} title={label} disabled={disabled} className="inline-flex items-center justify-center min-h-11 min-w-9 lg:min-w-11 rounded text-light-on-surface-variant hover:bg-light-surface-container disabled:opacity-30" onClick={onClick}>
      <Icon name={name} />
    </button>
  );
}

function AddStep({ open, full, questions, widgets, onOpen, onAdd }) {
  const [query, setQuery] = useState("");
  if (full) return <p className={hint}>一节课最多 30 步。</p>;
  const needle = query.trim();
  const found = questions.filter((row) => !needle || formatMathText(row.stem || "").includes(needle)).slice(0, 20);
  return (
    <div className="flex flex-col gap-gutter-xs min-w-0">
      <div className="flex flex-wrap gap-gutter-xs" role="group" aria-label="自己加一步">
        <button type="button" className={btnText} aria-expanded={open === "question"} onClick={() => onOpen(open === "question" ? "" : "question")}><Icon name="plus" />例题</button>
        <button type="button" className={btnText} onClick={() => onAdd({ step_type: "note", title: "", public_body: "" })}><Icon name="plus" />讲解</button>
        {widgets.length ? <button type="button" className={btnText} aria-expanded={open === "widget"} onClick={() => onOpen(open === "widget" ? "" : "widget")}><Icon name="plus" />互动</button> : null}
      </div>
      {open === "widget" ? (
        <div role="group" aria-label="选互动组件" className="rounded border border-light-outline-variant p-gutter-sm flex flex-wrap gap-gutter-xs min-w-0">
          {widgets.map((row) => <button key={row.key} type="button" className={chipPlain} onClick={() => onAdd({ step_type: "interactive", title: row.label, widget: row.key })}>{row.label}</button>)}
        </div>
      ) : null}
      {open === "question" ? (
        <div className="rounded border border-light-outline-variant p-gutter-sm flex flex-col gap-gutter-xs min-w-0">
          <input aria-label="搜索题库" type="search" className={field} placeholder="搜索题干" value={query} onChange={(event) => setQuery(event.target.value)} />
          <ul className="list-none m-0 p-0 max-h-60 overflow-y-auto divide-y divide-light-outline-variant">
            {found.map((row) => (
              <li key={row.question_version_id}>
                <button type="button" className="formula w-full min-h-11 py-gutter-xs text-left font-body text-body-md hover:text-light-primary break-words" onClick={() => onAdd({ step_type: "question", title: "例题", question_version_id: row.question_version_id, preview: row.stem })}>{formatMathText(row.stem || row.question_version_id)}</button>
              </li>
            ))}
          </ul>
          {found.length ? null : <p className={hint}>没有找到核准过的题。</p>}
        </div>
      ) : null}
    </div>
  );
}
