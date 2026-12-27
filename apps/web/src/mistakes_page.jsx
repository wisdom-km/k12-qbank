import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { subjectLabel } from "./academic_subjects.js";
import { call } from "./auth.js";
import { MathRichText } from "./math_rich_text.jsx";
import { formatMathText } from "./math_text.js";
import { studentLabel } from "./student_label.js";
import { formatBeijingTime } from "./time_format.js";
import { btnOutline, btnPrimary, field } from "./ui_tone.js";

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
};

const card = "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md min-w-0";
const label = "font-label text-label-sm text-light-on-surface-variant";

export function MistakesPage() {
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
  const pickedNow = useRef("");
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

  async function issue(action, payload) {
    if (!detail || detail.mistake_id !== picked) return;
    const id = detail.mistake_id;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const body = await call("/api/practice/mistakes/" + id + action, { method: "POST", body: JSON.stringify(payload) });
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

  const summary = list && list.summary ? list.summary : null;
  const facets = list && list.facets ? list.facets : {};
  const classes = unique(students.map((row) => row.class_name));
  const grades = unique(students.map((row) => row.grade));
  const subjects = unique(students.map((row) => row.subject_id));
  const items = list && Array.isArray(list.items) ? list.items : [];
  const total = list ? Number(list.total) || items.length : 0;
  const pointName = (id) => nameIn(points, "point_id", id);
  const methodName = (id) => nameIn(methods, "method_id", id);

  return (
    <main className="p-gutter-md flex flex-col gap-gutter-md min-w-0 max-w-full">
      <h1 className="font-headline text-headline-lg">错题中心</h1>
      {error ? <p className="error break-words">{error}</p> : null}
      {notice ? <p className="note break-words">{notice}</p> : null}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-gutter-sm min-w-0" aria-label="错题汇总">
        <Card title="有效错题" value={summary ? String(summary.total_mistakes) : "…"} />
        <Card title="待订正" value={count(summary, "pending_correction")} />
        <Card title="已订正" value={count(summary, "corrected")} />
        <Card title="待独立验证" value={count(summary, "pending_verification")} />
        <Card title="已掌握" value={count(summary, "mastered")} />
        <Card title="需巩固/复评" value={pair(summary, "needs_consolidation", "reopened")} />
        <Card title="订正率" value={rateText(summary, "correction_rate")} />
        <Card title="验证掌握率" value={rateText(summary, "verified_mastery_rate")} />
      </section>
      <section className={card + " grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-gutter-sm"} aria-label="筛选">
        <Select label="学生" value={filters.student_id} onChange={(value) => setFilter("student_id", value)} options={students.map((row) => [row.student_id, studentLabel(row.student_id, students)])} />
        <Select label="班级" value={filters.class_name} onChange={(value) => setFilter("class_name", value)} options={classes.map((value) => [value, value])} />
        <Select label="年级" value={filters.grade} onChange={(value) => setFilter("grade", value)} options={grades.map((value) => [value, value])} />
        <Select label="学科" value={filters.subject_id} onChange={(value) => setFilter("subject_id", value)} options={subjects.map((value) => [value, subjectLabel(value)])} />
        <Select label="题型" value={filters.question_type} onChange={(value) => setFilter("question_type", value)} options={(facets.question_types || []).map((value) => [value, TYPE[value] || value])} />
        <Select label="知识点" value={filters.point_id} onChange={(value) => setFilter("point_id", value)} options={(facets.point_ids || []).map((value) => [value, pointName(value)])} />
        <Select label="方法" value={filters.method_id} onChange={(value) => setFilter("method_id", value)} options={(facets.method_ids || []).map((value) => [value, methodName(value)])} />
        <Select label="状态" value={filters.status} onChange={(value) => setFilter("status", value)} options={Object.entries(STATUS)} />
        <Select label="错因" value={filters.cause_category} onChange={(value) => setFilter("cause_category", value)} options={Object.entries(CAUSE)} />
        <DateField label="开始日期" value={filters.date_from} onChange={(value) => setFilter("date_from", value)} />
        <DateField label="结束日期" value={filters.date_to} onChange={(value) => setFilter("date_to", value)} />
      </section>
      <div className="grid grid-cols-1 xl:grid-cols-[18rem_minmax(0,1fr)] gap-gutter-md min-w-0">
        <section className={card + " flex flex-col gap-gutter-xs"} aria-label="错题列表">
          {list === null && !error ? <p className="note">正在载入错题</p> : null}
          {list !== null && items.length === 0 ? <p className="note">没有符合筛选的错题</p> : null}
          {items.length ? <p className={label}>显示 {items.length} / {total} 条</p> : null}
          {items.map((row) => (
            <button key={row.mistake_id} type="button" className="text-left min-w-0 break-words p-gutter-sm rounded border border-light-outline-variant" aria-pressed={row.mistake_id === picked} onClick={() => setPicked(row.mistake_id)}>
              <span className="font-label text-label-sm">{VERDICT[row.first_verdict] || row.first_verdict}</span>
              <span className="mx-gutter-xs font-label text-label-sm">{STATUS[row.lifecycle_status] || row.lifecycle_status}</span>
              <span className="block font-label text-label-sm text-light-on-surface-variant">{studentLabel(row.student_id, students)}</span>
              <span className="block">{formatMathText(row.stem) || "题干暂缺"}</span>
            </button>
          ))}
          {items.length < total && limit < LIST_CAP ? <button type="button" className={btnOutline} onClick={() => setLimit((value) => Math.min(value + PAGE, LIST_CAP))}>加载更多</button> : null}
          {items.length < total && limit >= LIST_CAP ? <p className="note">最多显示 {LIST_CAP} 条，请用上面的筛选缩小范围。</p> : null}
        </section>
        {detail ? (
          <section className={card + " flex flex-col gap-gutter-md"} aria-label="错题详情">
            <p className="font-title text-title-md break-words">{studentLabel(detail.student_id, students)} · {subjectLabel(detail.subject_id)}</p>
            <p className="break-words">
              <span className="font-label text-label-md">{VERDICT[detail.first_verdict] || detail.first_verdict}</span>
              <span className="mx-gutter-sm">{STATUS[detail.lifecycle_status] || detail.lifecycle_status}</span>
              <span>复错 {detail.repeat_error_count || 0} 次</span>
            </p>
            {detail.previous_mastery_status === "mastered" ? <p>前次掌握结论仍保留</p> : null}
            <div className="break-words whitespace-pre-wrap"><MathRichText text={detail.stem || ""} /></div>
            <div className="break-words">标准答案：{detail.answer_text ? <MathRichText text={detail.answer_text} /> : "（空）"}</div>
            <p className="break-words">知识点：{(detail.point_ids || []).map(pointName).join("、") || "未标注"}</p>
            <p className="break-words">方法：{(detail.method_ids || []).map(methodName).join("、") || "未标注"}</p>
            <p className="break-words">页码 {detail.page_no}，原图{detail.photo_available ? "可用" : "不可用"}{detail.source_paper_id ? <> · <PaperLink id={detail.source_paper_id} text="打开原卷" /></> : null}</p>
            {detail.correction_paper_id ? <p>订正卷 <PaperLink id={detail.correction_paper_id} /></p> : null}
            {detail.verification_paper_id ? <p>验证卷 <PaperLink id={detail.verification_paper_id} /></p> : null}
            <form className="flex flex-col gap-gutter-sm min-w-0" onSubmit={(event) => { event.preventDefault(); saveAnalysis(); }}>
              <Select label="错因类别" value={form.cause_category} onChange={(value) => setForm({ ...form, cause_category: value })} options={Object.entries(CAUSE)} allowEmpty={false} />
              <Select label="致错知识点" value={form.attributed_point_id} onChange={(value) => setForm({ ...form, attributed_point_id: value })} options={unique([...(detail.point_ids || []), form.attributed_point_id]).map((value) => [value, pointName(value)])} />
              <Select label="致错方法" value={form.attributed_method_id} onChange={(value) => setForm({ ...form, attributed_method_id: value })} options={unique([...(detail.method_ids || []), form.attributed_method_id]).map((value) => [value, methodName(value)])} />
              <label className="flex flex-col gap-gutter-xs min-w-0">
                <span className={label}>教师分析</span>
                <textarea className={field + " min-h-24"} aria-label="教师分析" value={form.teacher_analysis} onChange={(event) => setForm({ ...form, teacher_analysis: event.target.value })} />
              </label>
              <button type="submit" className={btnPrimary} disabled={busy}>保存归因</button>
            </form>
            <section aria-label="AI 解释">
              <p className={label}>AI 解释</p>
              <p className="break-words whitespace-pre-wrap">{detail.ai_explanation || "暂无"}</p>
            </section>
            <div className="flex flex-wrap gap-gutter-sm">
              <button type="button" className={btnOutline} disabled={busy} onClick={() => issue("/issue-correction", {})}>发放原题订正卷</button>
            </div>
            <div className="flex flex-col gap-gutter-xs min-w-0">
              <p>原题重做不算独立验证</p>
              <Select label="独立验证新题" value={candidate} onChange={setCandidate} options={(detail.candidates || []).map((row) => [row.question_version_id, formatMathText(row.stem) || row.question_version_id])} />
              <button type="button" className={btnOutline} disabled={busy || !candidate} onClick={() => issue("/issue-verification", { question_version_id: candidate })}>发放独立验证卷</button>
            </div>
            <div className="flex flex-wrap gap-gutter-sm">
              <button type="button" className={btnPrimary} disabled={busy} onClick={() => mastery("mastered")}>确认掌握</button>
              <button type="button" className={btnOutline} disabled={busy} onClick={() => mastery("needs_consolidation")}>继续巩固</button>
              <button type="button" className={btnOutline} disabled={busy} onClick={() => mastery("interval_review")}>标记间隔检查</button>
            </div>
            <ol className="flex flex-col gap-gutter-xs min-w-0" aria-label="事件时间线">
              {(detail.events || []).map((event) => (
                <li key={event.event_id} className="break-words">
                  {EVENT[event.event_type] || event.event_type} {formatBeijingTime(event.occurred_at)} {STATUS[event.to_status] || ""}
                </li>
              ))}
            </ol>
          </section>
        ) : (
          <p className="note">{picked ? "正在载入这条错题" : "选择一条错题查看详情"}</p>
        )}
      </div>
    </main>
  );
}

function Card({ title, value }) {
  return (
    <article className={card}>
      <p className={label}>{title}</p>
      <p className="font-title text-title-md break-words">{value}</p>
    </article>
  );
}

function Select({ label: name, value, onChange, options, allowEmpty = true }) {
  return (
    <label className="flex flex-col gap-gutter-xs min-w-0 max-w-full">
      <span className={label}>{name}</span>
      <select className={field} aria-label={name} value={value || ""} onChange={(event) => onChange(event.target.value)}>
        {allowEmpty ? <option value="">全部</option> : null}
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

function pair(summary, left, right) {
  if (!summary) return "…";
  return String((summary[left] || 0) + (summary[right] || 0));
}

function rateText(summary, key) {
  if (!summary) return "…";
  const value = summary[key];
  if (value === null || value === undefined) return "暂无有效数据";
  const percent = Math.round(Number(value) * 1000) / 10;
  return String(percent).replace(/\.0$/, "") + "%";
}
