import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { subjectLabel } from "./academic_subjects.js";
import { call } from "./auth.js";
import { ConsolidationPanel } from "./consolidation_panel.jsx";
import { MathRichText } from "./math_rich_text.jsx";
import { formatMathText } from "./math_text.js";
import { freshKey } from "./operation_key.js";
import { studentLabel } from "./student_label.js";
import { formatBeijingTime } from "./time_format.js";
import { btnOutline, btnPrimary, btnText, chipOff, chipOn, field, segOff, segOn } from "./ui_tone.js";

const VERDICT = { incorrect: "错", partial: "部分对", blank: "未答" };
const TYPE = {
  single_choice: "单选",
  multiple_choice: "多选",
  fill_blank: "填空",
  solution: "解答",
  composite: "综合",
};
const PAGE = 50;
const LIST_CAP = 200;
const STATUS = {
  pending_correction: "待订正",
  corrected: "已订正",
  pending_verification: "待独立验证",
  mastered: "已掌握",
  needs_consolidation: "需巩固",
  interval_review: "间隔检查",
  reopened: "再次出错待复评",
  invalidated: "已撤销",
};
const CAUSE = {
  concept: "概念",
  method: "方法",
  execution: "运算",
  reading: "审题",
  blank_unattempted: "未作答",
  unattributed: "未归因",
};
/** The states a teacher acts on. The rest stay reachable in 更多筛选. */
const QUEUE = [
  ["", "全部", "total_mistakes"],
  ["pending_correction", "待订正", "pending_correction"],
  ["corrected", "待出新题", "corrected"],
  ["pending_verification", "验证中", "pending_verification"],
  ["needs_consolidation", "需巩固", "needs_consolidation"],
  ["mastered", "已掌握", "mastered"],
];
const MORE = ["class_name", "grade", "question_type", "point_id", "method_id", "cause_category", "date_from", "date_to"];
const EVENT = {
  mistake_recorded: "建立错题",
  analysis_saved: "保存归因",
  correction_issued: "发放原题订正",
  correction_confirmed: "订正判对",
  verification_issued: "发放独立验证",
  verification_confirmed: "独立验证判对",
  repeat_error: "再次出错",
  mastery_set: "掌握判定",
  reverted_by_correction: "原判改对撤销",
  source_reconfirmed: "原题再次判错",
  ai_explanation_saved: "写入 AI 解释",
  paper_withdrawn: "删除未用的卷",
};

const card = "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md min-w-0";
const label = "font-label text-label-sm text-light-on-surface-variant";

export function MistakesPage() {
  const [search, setSearch] = useSearchParams();
  const byPoint = search.get("view") === "points";
  const [marking, setMarking] = useState(false);
  const [marked, setMarked] = useState([]);
  const [ticked, setTicked] = useState([]);
  const [word, setWord] = useState("");
  const [students, setStudents] = useState([]);
  const [filters, setFilters] = useState({
    student_id: "",
    class_name: "",
    grade: "",
    subject_id: "",
    question_type: "",
    point_id: "",
    method_id: "",
    status: "",
    cause_category: "",
    date_from: "",
    date_to: "",
    q: "",
  });
  const [list, setList] = useState(null);
  const [detail, setDetail] = useState(null);
  const [picked, setPicked] = useState("");
  const [form, setForm] = useState({ cause_category: "unattributed", attributed_point_id: "", attributed_method_id: "", teacher_analysis: "" });
  const [candidate, setCandidate] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [limit, setLimit] = useState(PAGE);
  const [points, setPoints] = useState([]);
  const [methods, setMethods] = useState([]);
  const [moreOpen, setMoreOpen] = useState(false);
  const pickedNow = useRef("");
  const issued = useRef({ intent: "", key: "" });
  pickedNow.current = picked;

  useEffect(() => {
    let live = true;
    call("/api/practice/students/summary")
      .then((body) => {
        if (live) setStudents(Array.isArray(body.students) ? body.students : []);
      })
      .catch(() => {
        if (live) setStudents([]);
      });
    call("/api/knowledge/points").then((body) => live && setPoints(body.points || []), () => live && setPoints([]));
    call("/api/knowledge/methods").then((body) => live && setMethods(body.methods || []), () => live && setMethods([]));
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    let live = true;
    const query = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (value) query.set(key, value);
    });
    if (limit !== PAGE) query.set("limit", String(limit));
    const suffix = query.toString();
    call("/api/practice/mistakes" + (suffix ? "?" + suffix : ""))
      .then((body) => {
        if (!live) return;
        setList(body);
        setError("");
        const items = Array.isArray(body.items) ? body.items : [];
        setPicked((current) => (current && items.some((row) => row.mistake_id === current) ? current : items[0] ? items[0].mistake_id : ""));
      })
      .catch((reason) => {
        if (!live) return;
        setError(reason && reason.message ? reason.message : "错题列表暂时不可用");
      });
    return () => {
      live = false;
    };
  }, [filters, limit]);

  useEffect(() => {
    setDetail(null);
    if (!picked) return undefined;
    let live = true;
    call("/api/practice/mistakes/" + picked)
      .then((body) => {
        if (!live) return;
        setDetail(body);
        setForm({
          cause_category: body.cause_category || "unattributed",
          attributed_point_id: body.attributed_point_id || "",
          attributed_method_id: body.attributed_method_id || "",
          teacher_analysis: body.teacher_analysis || "",
        });
        const options = Array.isArray(body.candidates) ? body.candidates : [];
        setCandidate(options[0] ? options[0].question_version_id : "");
      })
      .catch((reason) => {
        if (live) setError(reason && reason.message ? reason.message : "错题详情暂时不可用");
      });
    return () => {
      live = false;
    };
  }, [picked]);

  // The list follows the search box once typing pauses.
  useEffect(() => {
    const timer = setTimeout(() => {
      const next = word.trim();
      setFilters((current) => (current.q === next ? current : { ...current, q: next }));
    }, 300);
    return () => clearTimeout(timer);
  }, [word]);

  function show(view) {
    if (view !== "points") setTicked([]);
    setSearch(view === "points" ? { view } : {});
  }

  function toggleMark(row) {
    setMarked((current) => (current.some((item) => item.mistake_id === row.mistake_id) ? current.filter((item) => item.mistake_id !== row.mistake_id) : current.concat([row])));
  }

  function sheetFromMarked() {
    setTicked(marked);
    setMarked([]);
    setMarking(false);
    setSearch({ view: "points", subject: marked[0].subject_id });
  }

  function setFilter(key, value) {
    setLimit(PAGE);
    setFilters((current) => ({ ...current, [key]: value }));
  }

  /** A slow answer for the previous row must not replace the row on screen. */
  function showDetail(id, body) {
    if (pickedNow.current === id) setDetail(body);
  }

  async function reload(id) {
    const body = await call("/api/practice/mistakes/" + id);
    showDetail(id, body);
    setList((current) => {
      if (!current || !Array.isArray(current.items)) return current;
      return {
        ...current,
        items: current.items.map((row) => (row.mistake_id === id ? { ...row, ...body } : row)),
      };
    });
  }

  async function saveAnalysis() {
    if (!detail || detail.mistake_id !== picked) return;
    const id = detail.mistake_id;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const body = await call("/api/practice/mistakes/" + id + "/analysis", {
        method: "PUT",
        body: JSON.stringify(form),
      });
      showDetail(id, body);
      setNotice("已保存教师归因");
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "归因没有保存");
    } finally {
      setBusy(false);
    }
  }

  // The same click sent twice, or sent again after a lost reply, gets the same paper.
  function issueKey(intent) {
    if (issued.current.intent !== intent) issued.current = { intent, key: freshKey() };
    return issued.current.key;
  }

  async function issue(action, payload) {
    if (!detail || detail.mistake_id !== picked) return;
    const id = detail.mistake_id;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const body = await call("/api/practice/mistakes/" + id + action, { method: "POST", body: JSON.stringify({ ...payload, operation_key: issueKey(id + action + JSON.stringify(payload)) }) });
      issued.current = { intent: "", key: "" };
      if (body.mistake) showDetail(id, body.mistake);
      setNotice("已生成「" + (body.paper_title || "新卷") + "」，下方可以打开。打印并发放后再收卷。");
      if (body.mistake && body.mistake.mistake_id) await reload(body.mistake.mistake_id);
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "发卷没有完成");
    } finally {
      setBusy(false);
    }
  }

  async function mastery(action) {
    if (!detail || detail.mistake_id !== picked) return;
    const id = detail.mistake_id;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const body = await call("/api/practice/mistakes/" + id + "/mastery", {
        method: "POST",
        body: JSON.stringify({ action }),
      });
      showDetail(id, body);
      setNotice(STATUS[body.lifecycle_status] || "已更新");
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "掌握状态没有更新");
    } finally {
      setBusy(false);
    }
  }

  function choose(id) {
    if (id === picked) return;
    if (dirty && !window.confirm("这条错题的归因还没保存，换一条会丢掉。继续吗？")) return;
    setPicked(id);
  }

  const summary = list && list.summary ? list.summary : null;
  const counts = (list && list.status_counts) || summary;
  const facets = list && list.facets ? list.facets : {};
  const classes = unique(students.map((row) => row.class_name));
  const grades = unique(students.map((row) => row.grade));
  const subjects = unique(students.map((row) => row.subject_id));
  const items = list && Array.isArray(list.items) ? list.items : [];
  const total = list ? Number(list.total) || items.length : 0;
  const pointName = (id) => nameIn(points, "point_id", id);
  const methodName = (id) => nameIn(methods, "method_id", id);
  const moreCount = MORE.filter((key) => filters[key]).length;
  const dirty = Boolean(detail) && ["cause_category", "attributed_point_id", "attributed_method_id", "teacher_analysis"].some((key) => form[key] !== (detail[key] || (key === "cause_category" ? "unattributed" : "")));
  const step = detail ? nextStep(detail) : null;
  const correction = <button key="correction" type="button" className={step && step.action === "correction" ? btnPrimary : btnOutline} disabled={busy} onClick={() => issue("/issue-correction", {})}>发放原题订正卷</button>;
  const verification = (
    <div key="verification" className="flex flex-col gap-gutter-xs min-w-0">
      {detail && (detail.candidates || []).length ? (
        <Select label="独立验证新题" value={candidate} onChange={setCandidate} allowEmpty={false} options={detail.candidates.map((row) => [row.question_version_id, formatMathText(row.stem) || row.question_version_id])} />
      ) : <p className="note">题库里没有同知识点的其他题。先去题库录一道并核准，才能出验证卷。</p>}
      <p className={label}>原题重做不算独立验证，要换一道没做过的题。</p>
      <button type="button" className={(step && step.action === "verification" ? btnPrimary : btnOutline) + " self-start"} disabled={busy || !candidate} onClick={() => issue("/issue-verification", { question_version_id: candidate })}>发放独立验证卷</button>
    </div>
  );
  const master = <button key="mastered" type="button" className={step && step.action === "mastered" ? btnPrimary : btnOutline} disabled={busy} onClick={() => mastery("mastered")}>确认掌握</button>;
  const actions = { correction, verification, mastered: master };

  return (
    <main className="p-gutter-md lg:p-gutter-lg flex flex-col gap-gutter-md min-w-0 max-w-full">
      <header className="flex flex-wrap items-end justify-between gap-gutter-sm min-w-0">
        <div className="min-w-0">
          <h1 className="font-headline text-headline-lg">错题中心</h1>
          <p className="font-body text-body-md text-light-on-surface-variant">{byPoint ? "看每名学生哪些知识点不会，选好后每人打印一份巩固单。" : "订正原题，换一道新题验证，再确认掌握。"}</p>
        </div>
        <div role="group" aria-label="错题中心视图" className="flex p-1 rounded-lg bg-light-surface-container">
          <button type="button" className={byPoint ? segOff : segOn} aria-pressed={!byPoint} onClick={() => show("")}>逐题处理</button>
          <button type="button" className={byPoint ? segOn : segOff} aria-pressed={byPoint} onClick={() => show("points")}>出巩固单</button>
        </div>
      </header>
      {byPoint ? <ConsolidationPanel key={search.toString()} students={students} subject={search.get("subject") || ""} wantedStudents={search.getAll("student")} wantedPoints={search.getAll("point")} ticked={ticked} /> : <>
      <div className="flex justify-end">
        <p className={label}>订正率 {rateText(summary, "correction_rate")} · 验证掌握率 {rateText(summary, "verified_mastery_rate")}</p>
      </div>
      {error ? <p className="error break-words" role="alert">{error}</p> : null}
      {notice ? <p className="note break-words" role="status">{notice}</p> : null}
      <div className="flex gap-gutter-xs overflow-x-auto no-scrollbar min-w-0" role="group" aria-label="按状态查看">
        {QUEUE.map(([value, text, key]) => (
          <button key={value || "all"} type="button" className={(filters.status === value ? chipOn : chipOff) + " shrink-0 whitespace-nowrap"} aria-pressed={filters.status === value} onClick={() => setFilter("status", value)}>
            {text} {count(counts, key)}
          </button>
        ))}
      </div>
      <section className="flex flex-col gap-gutter-sm min-w-0" aria-label="筛选">
        <div className="flex flex-wrap items-end gap-gutter-sm min-w-0">
          <div className="min-w-0 flex-1 max-w-64"><Select label="学生" value={filters.student_id} onChange={(value) => setFilter("student_id", value)} options={students.map((row) => [row.student_id, studentLabel(row.student_id, students)])} /></div>
          <label className="flex flex-col gap-gutter-xs min-w-0 flex-1 max-w-64"><span className={label}>搜题干</span><input className={field} type="search" aria-label="搜题干" value={word} onChange={(event) => { setLimit(PAGE); setWord(event.target.value); }} /></label>
          {subjects.length > 1 ? <div className="min-w-0 flex-1 max-w-40"><Select label="学科" value={filters.subject_id} onChange={(value) => setFilter("subject_id", value)} options={subjects.map((value) => [value, subjectLabel(value)])} /></div> : null}
          <button type="button" className={btnText} aria-expanded={moreOpen} onClick={() => setMoreOpen((open) => !open)}>{moreOpen ? "收起筛选" : "更多筛选"}{moreCount ? "（已用 " + moreCount + "）" : ""}</button>
          <button type="button" className={btnText} aria-pressed={marking} onClick={() => { setMarking((on) => !on); setMarked([]); }}>{marking ? "取消多选" : "多选出巩固单"}</button>
        </div>
        {marking ? (
          <div className="flex flex-wrap items-center gap-gutter-sm rounded-lg bg-light-surface-container-low p-gutter-sm" role="group" aria-label="多选">
            <span className={label}>已选 {marked.length} 条，{unique(marked.map((row) => row.student_id)).length} 名学生</span>
            <button type="button" className={btnText} disabled={!items.length} onClick={() => setMarked(items)}>选中列表里的 {items.length} 条</button>
            <button type="button" className={btnPrimary} disabled={!marked.length || unique(marked.map((row) => row.subject_id)).length > 1} onClick={sheetFromMarked}>按学生出巩固单</button>
            {unique(marked.map((row) => row.subject_id)).length > 1 ? <span className={label}>一次只能出同一学科的，请先筛选学科。</span> : null}
          </div>
        ) : null}
        {moreOpen ? (
          <div className={card + " grid grid-cols-2 md:grid-cols-4 gap-gutter-sm"}>
            <Select label="班级" value={filters.class_name} onChange={(value) => setFilter("class_name", value)} options={classes.map((value) => [value, value])} />
            <Select label="年级" value={filters.grade} onChange={(value) => setFilter("grade", value)} options={grades.map((value) => [value, value])} />
            <Select label="题型" value={filters.question_type} onChange={(value) => setFilter("question_type", value)} options={(facets.question_types || []).map((value) => [value, TYPE[value] || value])} />
            <Select label="错因" value={filters.cause_category} onChange={(value) => setFilter("cause_category", value)} options={Object.entries(CAUSE)} />
            <Select label="知识点" value={filters.point_id} onChange={(value) => setFilter("point_id", value)} options={(facets.point_ids || []).map((value) => [value, pointName(value)])} />
            <Select label="方法" value={filters.method_id} onChange={(value) => setFilter("method_id", value)} options={(facets.method_ids || []).map((value) => [value, methodName(value)])} />
            <DateField label="开始日期" value={filters.date_from} onChange={(value) => setFilter("date_from", value)} />
            <DateField label="结束日期" value={filters.date_to} onChange={(value) => setFilter("date_to", value)} />
            <Select label="状态" value={filters.status} onChange={(value) => setFilter("status", value)} options={Object.entries(STATUS)} />
            {moreCount ? <button type="button" className={btnText + " self-end"} onClick={() => { setLimit(PAGE); setFilters((current) => ({ ...current, ...Object.fromEntries(MORE.map((key) => [key, ""])) })); }}>清空这些筛选</button> : null}
          </div>
        ) : null}
      </section>
      <div className="grid grid-cols-1 lg:grid-cols-[20rem_minmax(0,1fr)] gap-gutter-md items-start min-w-0">
        <section className="flex flex-col min-w-0 bg-light-surface-container-lowest border border-light-outline-variant rounded-lg overflow-hidden lg:sticky lg:top-gutter-md lg:max-h-[calc(100vh-2rem)] max-lg:max-h-72 overflow-y-auto" aria-label="错题列表">
          {list === null && !error ? <p className="note p-gutter-md">正在载入错题</p> : null}
          {list !== null && items.length === 0 ? <p className="note p-gutter-md">没有符合筛选的错题</p> : null}
          {items.map((row) => (
            <div key={row.mistake_id} className="flex items-stretch min-w-0">
            {marking ? <label className="flex items-center justify-center min-w-11 border-b border-light-outline-variant"><input type="checkbox" aria-label={"选择：" + (formatMathText(row.stem) || "题干暂缺")} checked={marked.some((item) => item.mistake_id === row.mistake_id)} onChange={() => toggleMark(row)} /></label> : null}
            <button type="button" className={"flex-1 text-left min-w-0 break-words p-gutter-sm border-b border-light-outline-variant " + (row.mistake_id === picked ? "bg-light-primary/10" : "hover:bg-light-surface-container-low")} aria-pressed={row.mistake_id === picked} onClick={() => choose(row.mistake_id)}>
              <span className="block truncate">{formatMathText(row.stem) || "题干暂缺"}</span>
              <span className={"block " + label}>{studentLabel(row.student_id, students)} · {VERDICT[row.first_verdict] || row.first_verdict} · {STATUS[row.lifecycle_status] || row.lifecycle_status}</span>
            </button>
            </div>
          ))}
          {items.length && items.length < total ? <p className={label + " p-gutter-sm"}>显示 {items.length} / {total} 条</p> : null}
          {items.length < total && limit < LIST_CAP ? <button type="button" className={btnText + " self-center"} onClick={() => setLimit((value) => Math.min(value + PAGE, LIST_CAP))}>加载更多</button> : null}
          {items.length < total && limit >= LIST_CAP ? <p className="note p-gutter-sm">最多显示 {LIST_CAP} 条，请用上面的筛选缩小范围。</p> : null}
        </section>
        {detail ? (
          <section className={card + " lg:p-gutter-lg flex flex-col gap-gutter-lg"} aria-label="错题详情">
            <div className="flex flex-col gap-gutter-sm min-w-0">
              <p className={label + " break-words"}>
                {studentLabel(detail.student_id, students)} · {subjectLabel(detail.subject_id)} · {VERDICT[detail.first_verdict] || detail.first_verdict} · {STATUS[detail.lifecycle_status] || detail.lifecycle_status}{detail.repeat_error_count ? " · 复错 " + detail.repeat_error_count + " 次" : ""}
              </p>
              <div className="break-words whitespace-pre-wrap font-title text-title-lg"><MathRichText text={detail.stem || ""} /></div>
              <div className="break-words">标准答案：{detail.answer_text ? <MathRichText text={detail.answer_text} /> : "（空）"}</div>
              <p className={label + " break-words"}>知识点：{(detail.point_ids || []).map(pointName).join("、") || "未标注"} · 方法：{(detail.method_ids || []).map(methodName).join("、") || "未标注"}</p>
              {detail.source_paper_id ? <p><PaperLink id={detail.source_paper_id} text={detail.photo_available ? "看学生当时怎么写的" : "打开原卷（原图不可用）"} /></p> : null}
              {detail.previous_mastery_status === "mastered" ? <p className={label}>前次掌握结论仍保留</p> : null}
            </div>
            {detail.lifecycle_status === "invalidated" ? <p className="note">原判已改对，这条错题已撤销，不用处理。</p> : (
              <section className="flex flex-col gap-gutter-sm min-w-0 rounded-lg bg-light-surface-container-low p-gutter-md" aria-label="下一步">
                <h2 className="font-title text-title-md">{step.title}</h2>
                {step.hint ? <p className="font-body text-body-md text-light-on-surface-variant">{step.hint}</p> : null}
                {step.paper ? <p><PaperLink id={step.paper} text={step.paperText} /></p> : null}
                {step.action ? <div>{actions[step.action]}</div> : null}
                <details>
                  <summary className="cursor-pointer py-gutter-xs font-label text-label-lg text-light-primary">其他处理</summary>
                  <div className="flex flex-col items-start gap-gutter-sm pt-gutter-xs min-w-0">
                    {["correction", "verification", "mastered"].filter((name) => name !== step.action).map((name) => actions[name])}
                    <div className="flex flex-wrap gap-gutter-sm">
                      <button type="button" className={btnOutline} disabled={busy} onClick={() => mastery("needs_consolidation")}>继续巩固</button>
                      <button type="button" className={btnOutline} disabled={busy} onClick={() => mastery("interval_review")}>标记间隔检查</button>
                    </div>
                  </div>
                </details>
              </section>
            )}
            <form className="flex flex-col gap-gutter-sm min-w-0" onSubmit={(event) => { event.preventDefault(); saveAnalysis(); }}>
              <h2 className="font-title text-title-md">为什么错</h2>
              <div className="flex flex-wrap gap-gutter-xs" role="radiogroup" aria-label="错因类别">
                {Object.entries(CAUSE).map(([value, text]) => (
                  <button key={value} type="button" role="radio" aria-checked={form.cause_category === value} data-cause={value} className={form.cause_category === value ? chipOn : chipOff} onClick={() => setForm({ ...form, cause_category: value })}>{text}</button>
                ))}
              </div>
              {(detail.point_ids || []).length || form.attributed_point_id || (detail.method_ids || []).length || form.attributed_method_id ? (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
                  <Select label="致错知识点" emptyText="不指定" value={form.attributed_point_id} onChange={(value) => setForm({ ...form, attributed_point_id: value })} options={unique([...(detail.point_ids || []), form.attributed_point_id]).map((value) => [value, pointName(value)])} />
                  <Select label="致错方法" emptyText="不指定" value={form.attributed_method_id} onChange={(value) => setForm({ ...form, attributed_method_id: value })} options={unique([...(detail.method_ids || []), form.attributed_method_id]).map((value) => [value, methodName(value)])} />
                </div>
              ) : null}
              <textarea className={field + " min-h-20"} aria-label="教师分析" placeholder="给自己或同事留一句分析（可不写）" value={form.teacher_analysis} onChange={(event) => setForm({ ...form, teacher_analysis: event.target.value })} />
              <button type="submit" className={btnOutline + " self-start"} disabled={busy || !dirty}>{dirty ? "保存归因" : "归因已保存"}</button>
            </form>
            {detail.ai_explanation ? (
              <section aria-label="AI 解释">
                <h2 className="font-title text-title-md">AI 解释（仅供参考）</h2>
                <p className="break-words whitespace-pre-wrap">{detail.ai_explanation}</p>
              </section>
            ) : null}
            <details>
              <summary className="cursor-pointer py-gutter-xs font-label text-label-lg text-light-primary">处理记录</summary>
              <ol className="flex flex-col gap-gutter-xs min-w-0 list-none p-0" aria-label="事件时间线">
                {(detail.events || []).map((event) => (
                  <li key={event.event_id} className="break-words">
                    {EVENT[event.event_type] || event.event_type} {formatBeijingTime(event.occurred_at)} {STATUS[event.to_status] || ""}
                  </li>
                ))}
              </ol>
              {detail.correction_paper_id ? <p>订正卷 <PaperLink id={detail.correction_paper_id} /></p> : null}
              {detail.verification_paper_id ? <p>验证卷 <PaperLink id={detail.verification_paper_id} /></p> : null}
            </details>
          </section>
        ) : (
          <p className="note">{picked ? "正在载入这条错题" : list && !items.length ? "批改时判「错」「部分对」或「未答」的题会自动进来。" : "选择一条错题查看详情"}</p>
        )}
      </div>
      </>}
    </main>
  );
}

/** One mistake has one next step. The page puts that step first and folds the rest. */
function nextStep(row) {
  const status = row.lifecycle_status;
  if (status === "mastered") return { title: "已确认掌握", hint: "没有要做的了。过一阵可以标记间隔检查，再出一道新题。", action: "" };
  if (status === "pending_verification") {
    if (row.verification_confirmed_at) return { title: "新题也做对了，可以确认掌握", hint: "", action: "mastered" };
    return { title: "验证卷已生成，等学生做完", hint: "打印发放，收回后照常批改，结果会自动回到这里。", action: "", paper: row.verification_paper_id, paperText: "打开验证卷" };
  }
  if (status === "corrected" || status === "interval_review") return { title: "换一道新题，看是不是真会了", hint: "", action: "verification" };
  if (row.correction_paper_id && status === "pending_correction" && !failedSince(row.events)) {
    return { title: "订正卷已生成，等学生做完", hint: "打印发放，收回后照常批改，结果会自动回到这里。需要重发时在「其他处理」里。", action: "", paper: row.correction_paper_id, paperText: "打开订正卷" };
  }
  return { title: row.correction_paper_id ? "还没订正对，再练一次原题" : "让学生重做原题", hint: "生成一张只有这道题的订正卷。", action: "correction" };
}

/** True when the last correction paper has already come back wrong. */
function failedSince(events) {
  const last = (events || [])
    .filter((row) => ["correction_issued", "repeat_error", "source_reconfirmed"].includes(row.event_type))
    .reduce((best, row) => (!best || String(row.occurred_at) > String(best.occurred_at) ? row : best), null);
  return Boolean(last) && last.event_type !== "correction_issued";
}

function Select({ label: name, value, onChange, options, allowEmpty = true, emptyText = "全部" }) {
  return (
    <label className="flex flex-col gap-gutter-xs min-w-0 max-w-full">
      <span className={label}>{name}</span>
      <select className={field} aria-label={name} value={value || ""} onChange={(event) => onChange(event.target.value)}>
        {allowEmpty ? <option value="">{emptyText}</option> : null}
        {options.filter((row) => row[0]).map((row) => (
          <option key={row[0]} value={row[0]}>{row[1]}</option>
        ))}
      </select>
    </label>
  );
}

function DateField({ label: name, value, onChange }) {
  return (
    <label className="flex flex-col gap-gutter-xs min-w-0">
      <span className={label}>{name}</span>
      <input className={field} type="date" aria-label={name} value={value} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function PaperLink({ id, text = "" }) {
  return <Link className="break-all text-light-primary underline" to={"/papers/" + id + "/grade"}>{text || "#" + String(id).slice(0, 14)}</Link>;
}

function nameIn(rows, key, id) {
  const found = rows.find((row) => row && row[key] === id);
  return (found && (found.title || found.name)) || id;
}

function unique(values) {
  const found = [];
  values.forEach((value) => {
    if (value && !found.includes(value)) found.push(value);
  });
  return found;
}

function count(summary, key) {
  if (!summary) return "…";
  return String(summary[key] || 0);
}

function rateText(summary, key) {
  if (!summary) return "…";
  const value = summary[key];
  if (value === null || value === undefined) return "暂无有效数据";
  const percent = Math.round(Number(value) * 1000) / 10;
  return String(percent).replace(/\.0$/, "") + "%";
}
