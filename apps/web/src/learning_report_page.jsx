import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ALL_SUBJECTS, loadEnabledSubjects } from "./academic_subjects.js";
import { call } from "./auth.js";
import { reasonText } from "./error_text.js";
import { AbilityRadar, ScoreTrend } from "./report_charts.jsx";
import { GrowthPanel, PdfExportDialog } from "./report_panels.jsx";
import { AiDraftButton } from "./report_ai_draft.jsx";
import { ShareDrawer } from "./report_share_drawer.jsx";
import { MasteryPanel } from "./mastery_panel.jsx";
import { ReportEditionsPanel } from "./report_editions_panel.jsx";
import { btnOutline, btnPrimary, field } from "./ui_tone.js";
const ABILITY_KEYS = ["concept", "calculation", "reasoning", "presentation", "reading", "application"];
const chipOn = "px-gutter-md py-gutter-xs rounded-full bg-light-primary text-light-on-primary font-label text-label-lg";
const chipOff = "px-gutter-md py-gutter-xs rounded-full bg-light-surface-container-low border border-light-outline-variant text-light-on-surface-variant hover:text-light-on-surface font-label text-label-lg";
const rowOn = "text-left p-gutter-sm rounded bg-light-surface-container-lowest border-2 border-light-primary flex flex-col gap-gutter-xs";
const rowOff = "text-left p-gutter-sm rounded bg-light-surface-container-lowest border border-light-outline-variant hover:border-light-primary/50 flex flex-col gap-gutter-xs";
const card = "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-sm";
const reportAction = "inline-flex items-center justify-center gap-gutter-xs min-h-11 px-gutter-sm rounded border border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface font-label text-label-lg hover:bg-light-surface-container disabled:opacity-50 whitespace-nowrap shrink-0";

function sameSubjects(current, rows) {
  if (current.length !== rows.length) return false;
  return current.every((row, index) => row.id === rows[index].id && row.label === rows[index].label);
}

function labelOf(row) {
  const external = String((row && row.external_id) || "").trim();
  const name = String((row && row.name) || "").trim();
  if (external && name) return external + " · " + name;
  return external || name || String((row && row.student_id) || "");
}

function emptyScore() {
  return { title: "", source: "institution", score: "", max: "100", date: "" };
}

function scoreText(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return Number(value).toFixed(1);
}

function deltaText(value) {
  if (value === null || value === undefined) return "较首次 —";
  const number = Number(value);
  return "较首次 " + (number > 0 ? "+" : "") + number.toFixed(1);
}

function pillClass(score) {
  if (score === null || score === undefined) return "bg-light-surface-container text-light-on-surface-variant";
  if (Number(score) >= 85) return "bg-success-container text-on-success-container";
  if (Number(score) >= 60) return "bg-warning-container text-on-warning-container";
  return "bg-light-secondary-container text-light-on-secondary-container";
}

function sourceLabel(source) {
  if (source === "school") return "学校统考";
  if (source === "paper") return "已确认纸卷";
  return "机构测试";
}

function noteBlock(saved, generated) {
  if (String(saved || "").trim()) return { text: saved, mark: "老师已保存" };
  if (String(generated || "").trim()) return { text: generated, mark: "基于已确认答题数据汇总" };
  return { text: "待评估", mark: "待评估" };
}

export function LearningReportPage() {
  const { studentId = "" } = useParams();
  const navigate = useNavigate();
  const [subject, setSubject] = useState("math");
  const [subjects, setSubjects] = useState(ALL_SUBJECTS);
  const [students, setStudents] = useState([]);
  const [report, setReport] = useState(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [entryOpen, setEntryOpen] = useState(false);
  const [editing, setEditing] = useState(false);
  const [tick, setTick] = useState(0);
  const [form, setForm] = useState(emptyScore);
  const [draft, setDraft] = useState(null);
  const [scope, setScope] = useState("term");
  const [termKey, setTermKey] = useState("");
  const [pdfOpen, setPdfOpen] = useState(false);
  const [aiBanner, setAiBanner] = useState(false);
  const [phase, setPhase] = useState("loading");
  const [actionError, setActionError] = useState("");
  const [saving, setSaving] = useState(false);
  const [armedScore, setArmedScore] = useState("");
  const context = [studentId, subject, scope, termKey].join("|");
  const contextNow = useRef(context);
  const loadedContext = useRef("");
  contextNow.current = context;

  /** A draft belongs to one student, subject, and term. It never follows the teacher to the next one. */
  useEffect(() => {
    setEditing(false);
    setDraft(null);
    setAiBanner(false);
    setEntryOpen(false);
    setForm(emptyScore());
    setActionError("");
    setArmedScore("");
    setSaving(false);
  }, [context]);

  useEffect(() => {
    let live = true;
    loadEnabledSubjects().then((rows) => {
      if (!live || !rows.length) return;
      if (!sameSubjects(ALL_SUBJECTS, rows)) setSubjects(rows);
      if (rows.length === 1 && rows[0].id !== "math") setSubject(rows[0].id);
      else if (!rows.some((row) => row.id === "math")) setSubject(rows[0].id);
    });
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    let live = true;
    if (loadedContext.current !== context) setPhase("loading");
    setError("");
    const listUrl = "/api/practice/reports/students?subject_id=" + encodeURIComponent(subject);
    call(listUrl)
      .then(async (list) => {
        if (!live) return;
        const rows = list && Array.isArray(list.students) ? list.students : [];
        setStudents(rows);
        if (rows.length === 0) {
          setReport(null);
          setError("");
          setPhase("empty");
          return;
        }
        const visible = Boolean(studentId) && rows.some((row) => row.student_id === studentId);
        if (!visible) {
          setReport(null);
          setPhase("loading");
          navigate("/reports/" + rows[0].student_id, { replace: true });
          return;
        }
        try {
          const body = await call("/api/practice/students/" + studentId + "/report?subject_id=" + encodeURIComponent(subject) + "&scope=" + encodeURIComponent(scope) + "&term_key=" + encodeURIComponent(termKey));
          if (!live) return;
          setReport(body);
          setError("");
          loadedContext.current = context;
          setPhase("ready");
        } catch (reason) {
          if (!live) return;
          setReport(null);
          if (reason && (reason.status === 403 || reason.code === "permission_denied")) {
            setError("");
            setPhase("denied");
            return;
          }
          setError(reason && reason.message ? reason.message : "加载失败");
          setPhase("failed");
        }
      })
      .catch((reason) => {
        if (!live) return;
        setStudents([]);
        setReport(null);
        if (reason && (reason.status === 403 || reason.code === "permission_denied")) {
          setError("");
          setPhase("denied");
          return;
        }
        setError(reason && reason.message ? reason.message : "加载失败");
        setPhase("failed");
      });
    return () => {
      live = false;
    };
  }, [subject, studentId, tick, scope, termKey, navigate]);

  useEffect(() => {
    if (!studentId && students.length > 0) {
      navigate("/reports/" + students[0].student_id, { replace: true });
    }
  }, [navigate, studentId, students]);

  const subjectLabel = (subjects.find((row) => row.id === subject) || subjects[0] || { label: "数学" }).label;
  const shown = students.filter((row) => {
    const needle = query.trim();
    if (!needle) return true;
    return labelOf(row).includes(needle) || String(row.external_id || "").includes(needle) || String(row.name || "").includes(needle);
  });
  const student = report && report.student ? report.student : null;
  const summary = report && report.summary ? report.summary : {};
  const review = report && report.review ? report.review : {};
  const auto = report && report.auto_summary ? report.auto_summary : {};
  const trajectory = report && report.trajectory ? report.trajectory : [];
  const dimensions = report && report.abilities ? report.abilities.dimensions : [];
  async function downloadPdf(includeName) {
    const params = new URLSearchParams({
      subject_id: subject,
      scope,
      term_key: termKey,
      include_name: includeName ? "1" : "0",
    });
    setActionError("");
    let response;
    try {
      response = await fetch("/api/practice/students/" + studentId + "/report.pdf?" + params.toString(), { credentials: "same-origin" });
    } catch (reason) {
      setPdfOpen(false);
      setActionError(reasonText({ code: "network", message: String(reason) }));
      return;
    }
    if (!response.ok) {
      setPdfOpen(false);
      setActionError("报告没有导出，请稍后重试");
      return;
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "report.pdf";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    setPdfOpen(false);
  }

  async function submitScore(event) {
    event.preventDefault();
    if (saving) return;
    const started = context;
    setSaving(true);
    setActionError("");
    try {
      await call("/api/practice/students/" + studentId + "/exam-scores", {
        method: "POST",
        body: JSON.stringify({
          subject_id: subject,
          source: form.source,
          title: form.title.trim(),
          score: Number(form.score),
          max_score: Number(form.max || 100),
          taken_on: form.date,
        }),
      });
      if (contextNow.current !== started) return;
      setEntryOpen(false);
      setForm(emptyScore());
      setTick((value) => value + 1);
    } catch (reason) {
      if (contextNow.current === started) setActionError(reasonText(reason, "成绩没有保存"));
    } finally {
      if (contextNow.current === started) setSaving(false);
    }
  }

  function openEditor() {
    const scores = {};
    for (const row of dimensions) scores[row.key] = row.score === null || row.score === undefined ? "" : String(row.score);
    setDraft({
      rating: review.teacher_rating === null || review.teacher_rating === undefined ? "" : String(review.teacher_rating),
      strengths: review.strengths || "",
      weaknesses: review.weaknesses || "",
      suggestions: review.suggestions || "",
      ...scores,
    });
    setEditing(true);
    setAiBanner(false);
  }

  function applyAiDraft(body) {
    if (contextNow.current !== context) return;
    if (editing && !window.confirm("正在编辑的评价会被 AI 草稿替换，继续吗？")) return;
    const scores = {};
    for (const row of dimensions) scores[row.key] = row.score === null || row.score === undefined ? "" : String(row.score);
    setDraft({
      rating: review.teacher_rating === null || review.teacher_rating === undefined ? "" : String(review.teacher_rating),
      strengths: body.strengths || "",
      weaknesses: body.weaknesses || "",
      suggestions: body.suggestions || "",
      suggested: body.suggested_abilities || {},
      ...scores,
    });
    setEditing(true);
    setAiBanner(true);
  }

  function adoptSuggested() {
    if (!draft || !draft.suggested) return;
    const next = { ...draft };
    for (const key of ABILITY_KEYS) {
      if (draft.suggested[key] !== undefined && draft.suggested[key] !== null) next[key] = String(draft.suggested[key]);
    }
    setDraft(next);
  }

  async function saveReview(event) {
    event.preventDefault();
    if (saving || !draft) return;
    const started = context;
    setSaving(true);
    setActionError("");
    const ability = {};
    for (const key of ABILITY_KEYS) {
      const raw = String(draft[key] ?? "").trim();
      if (raw !== "") ability[key] = Number(raw);
    }
    const ratingRaw = String(draft.rating ?? "").trim();
    try {
      await call("/api/practice/students/" + studentId + "/report-review", {
        method: "PUT",
        body: JSON.stringify({
          subject_id: subject,
          teacher_rating: ratingRaw === "" ? null : Number(ratingRaw),
          ability_scores: ability,
          strengths: draft.strengths,
          weaknesses: draft.weaknesses,
          suggestions: draft.suggestions,
          term_key: scope === "term" ? termKey : "",
        }),
      });
      if (contextNow.current !== started) return;
      setEditing(false);
      setAiBanner(false);
      setTick((value) => value + 1);
    } catch (reason) {
      if (contextNow.current === started) setActionError(reasonText(reason, "评价没有保存，内容还在下面"));
    } finally {
      if (contextNow.current === started) setSaving(false);
    }
  }

  async function removeScore(scoreId) {
    if (armedScore !== scoreId) {
      setArmedScore(scoreId);
      return;
    }
    setArmedScore("");
    setActionError("");
    try {
      await call("/api/practice/students/" + studentId + "/exam-scores/" + scoreId + "?subject_id=" + encodeURIComponent(subject), {
        method: "DELETE",
      });
      setTick((value) => value + 1);
    } catch (reason) {
      setActionError(reasonText(reason, "成绩没有删除"));
    }
  }

  const strengths = noteBlock(review.strengths, auto.strengths);
  const weaknesses = noteBlock(review.weaknesses, auto.weaknesses);
  const suggestions = noteBlock(review.suggestions, auto.suggestions);
  const room = student ? [student.grade, student.class_name].filter((item) => String(item || "").trim()).join(" ") : "";

  return (
    <div className="w-full lg:grid lg:grid-cols-[280px_1fr] min-h-screen overflow-x-hidden">
      <section aria-label="授权学生列表" className="hidden lg:flex min-h-screen bg-light-surface-container-low/50 border-r border-light-outline-variant p-gutter-md flex-col gap-gutter-md">
        <div className="flex items-center justify-between">
          <h2 className="font-title text-title-md">授权学生列表 ({students.length})</h2>
        </div>
        <div className="relative">
          <svg className="w-5 h-5 text-light-on-surface-variant absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M11 18a7 7 0 1 1 0-14 7 7 0 0 1 0 14zM16.5 16.5 21 21" fill="none" stroke="currentColor" strokeWidth="1.8" />
          </svg>
          <input type="search" aria-label="搜索授权学生" placeholder="搜学号或姓名..." className="w-full pl-9 pr-3 py-gutter-xs rounded bg-light-surface-container-lowest border border-light-outline-variant font-body text-body-md text-light-on-surface placeholder:text-light-on-surface-variant focus:border-light-primary focus:ring-0" value={query} onChange={(event) => setQuery(event.target.value)} />
        </div>
        <div className="flex flex-col gap-gutter-xs">
          {shown.map((row) => (
            <button type="button" key={row.student_id} className={row.student_id === studentId ? rowOn : rowOff} onClick={() => navigate("/reports/" + row.student_id)}>
              <span className="flex items-center justify-between gap-gutter-xs">
                <span className="min-w-0 font-title text-title-md text-light-on-surface truncate">{labelOf(row)}</span>
                <span className={"shrink-0 whitespace-nowrap px-gutter-xs py-0.5 rounded-full font-label text-label-sm tabular-nums " + pillClass(row.latest_score)}>{row.latest_score === null || row.latest_score === undefined ? "—" : scoreText(row.latest_score) + " 分"}</span>
              </span>
              <span className="font-label text-label-md text-light-on-surface-variant">{deltaText(row.delta)} · 老师评分 {row.teacher_rating === null || row.teacher_rating === undefined ? "未评分" : row.teacher_rating}</span>
            </button>
          ))}
        </div>
      </section>
      <main className="p-gutter-md lg:p-gutter-lg flex flex-col gap-gutter-md bg-light-surface min-w-0">
        <header className="lg:hidden sticky top-14 z-10 bg-light-surface border-b border-light-outline-variant -mx-gutter-md px-gutter-md pt-gutter-sm pb-gutter-sm flex items-center justify-between gap-gutter-sm">
          <div className="min-w-0">
            <p className="font-label text-label-md text-light-on-surface-variant truncate">{student ? labelOf(student) + (room ? " · " + room : "") : "选择学生"}</p>
            <h1 className="font-headline text-display-lg-mobile">阶段学习报告</h1>
          </div>
          {phase === "ready" && studentId ? (
            <button type="button" className="shrink-0 min-h-11 px-gutter-sm rounded bg-light-primary text-light-on-primary font-label text-label-md inline-flex items-center" onClick={() => setPdfOpen(true)}>导出 PDF</button>
          ) : null}
        </header>
        <div className="lg:hidden flex flex-col gap-gutter-xs min-w-0">
          <label className="font-label text-label-md text-light-on-surface-variant">
            当前学生
            <select aria-label="当前学生" className="mt-gutter-xs w-full min-h-12 px-gutter-sm rounded bg-light-surface-container-lowest border border-light-outline-variant font-body text-body-md" value={studentId || ""} onChange={(event) => { if (event.target.value) navigate("/reports/" + event.target.value); }}>
              <option value="">选择学生</option>
              {shown.map((row) => (
                <option key={row.student_id} value={row.student_id}>{labelOf(row)}</option>
              ))}
            </select>
          </label>
          <input type="search" aria-label="搜索授权学生" placeholder="搜学号或姓名查看报告..." className="w-full min-h-12 pl-3 pr-3 py-gutter-xs rounded bg-light-surface-container-lowest border border-light-outline-variant font-body text-body-md" value={query} onChange={(event) => setQuery(event.target.value)} />
          <div className="flex flex-nowrap items-center gap-gutter-xs overflow-x-auto no-scrollbar">
            {shown.map((row) => (
              <button type="button" key={row.student_id} className={row.student_id === studentId ? "px-gutter-sm py-1 rounded-full bg-light-primary text-light-on-primary font-label text-label-sm" : "px-gutter-sm py-1 rounded-full bg-light-surface-container-lowest border border-light-outline-variant text-light-on-surface-variant font-label text-label-sm"} onClick={() => navigate("/reports/" + row.student_id)}>
                {labelOf(row)}{row.latest_score === null || row.latest_score === undefined ? "" : " · " + scoreText(row.latest_score) + "分"}
              </button>
            ))}
          </div>
        </div>
        {phase === "failed" && error ? <p className="font-body text-body-md text-light-error" role="alert">{error}</p> : null}
        {actionError ? <p className="font-body text-body-md text-light-error" role="alert">{actionError}</p> : null}
        {phase === "empty" ? (
          <section className={card} aria-label="学科空态">
            <h2 className="font-title text-title-lg">当前学科暂无已授权学生或学习数据</h2>
            <p className="font-body text-body-md text-light-on-surface-variant">换一个学科，或等管理员授权后再查看报告。</p>
          </section>
        ) : null}
        {phase === "denied" ? (
          <section className={card} aria-label="学科权限提示">
            <h2 className="font-title text-title-lg">暂未开通该生此学科权限或暂无数据</h2>
            <p className="font-body text-body-md text-light-on-surface-variant">这份报告暂时不能打开。可以换学科，或请管理员开通该学科授权。</p>
          </section>
        ) : null}
        <header className="hidden lg:flex flex-wrap items-center justify-between gap-gutter-md">
          <div className="flex flex-col gap-gutter-xs min-w-0">
            <div className="flex flex-wrap items-center gap-gutter-sm">
              <h1 className="font-headline text-headline-lg">阶段性学习报告</h1>
              {student ? <span className="px-gutter-sm py-0.5 rounded-full bg-light-secondary-container text-light-on-secondary-container font-label text-label-md">{labelOf(student)}{room ? "（" + room + "）" : ""}</span> : null}
            </div>
            <p className="font-body text-body-md text-light-on-surface-variant">分学科追踪已确认成绩与老师评价。数据摘要只汇总已确认答题，供老师修改后保存。</p>
          </div>
          <div className="flex flex-wrap items-center gap-gutter-sm">
            {phase === "ready" ? <button type="button" className={btnOutline} onClick={() => setEntryOpen((open) => !open)}>录入阶段/学校成绩</button> : null}
            {phase === "ready" && studentId ? <button type="button" className={btnPrimary} onClick={() => setPdfOpen(true)}>导出 PDF 详细报告</button> : null}
          </div>
        </header>
        <nav aria-label="学科切换" className="flex flex-nowrap overflow-x-auto no-scrollbar lg:flex-wrap items-center gap-gutter-xs pb-gutter-xs border-b border-light-outline-variant max-w-full">
          {subjects.map((row) => (
            <button type="button" key={row.id} className={row.id === subject ? chipOn : chipOff} aria-pressed={row.id === subject} onClick={() => { setSubject(row.id); setEditing(false); setTermKey(""); setAiBanner(false); setEntryOpen(false); }}>{row.label}</button>
          ))}
        </nav>
        {phase === "ready" ? <GrowthPanel report={report} scope={scope} onScope={setScope} termKey={termKey} onTerm={setTermKey} /> : null}
        <PdfExportDialog open={pdfOpen} onClose={() => setPdfOpen(false)} onSave={(includeName) => downloadPdf(includeName)} />
        {entryOpen ? (
          <form className={card} onSubmit={submitScore}>
            <h2 className="font-title text-title-md">录入阶段/学校成绩</h2>
            <label className="font-label text-label-md">名称<input name="exam-title" className={field} value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} required /></label>
            <label className="font-label text-label-md">来源
              <select name="exam-source" aria-label="成绩来源" className={field} value={form.source} onChange={(event) => setForm({ ...form, source: event.target.value })}>
                <option value="institution">机构测试</option>
                <option value="school">学校统考录入</option>
              </select>
            </label>
            <label className="font-label text-label-md">分数<input name="exam-score" className={field} inputMode="decimal" value={form.score} onChange={(event) => setForm({ ...form, score: event.target.value })} required /></label>
            <label className="font-label text-label-md">满分<input name="exam-max" className={field} inputMode="decimal" value={form.max} onChange={(event) => setForm({ ...form, max: event.target.value })} /></label>
            <label className="font-label text-label-md">测试日期<input name="exam-date" type="date" className={field} value={form.date} onChange={(event) => setForm({ ...form, date: event.target.value })} required /></label>
            <div className="flex flex-wrap items-center gap-gutter-sm">
              <button type="submit" className={btnPrimary} disabled={saving}>保存成绩</button>
              <button type="button" className={btnOutline} onClick={() => setEntryOpen(false)}>取消</button>
            </div>
          </form>
        ) : null}
        {phase === "ready" ? <button type="button" className="lg:hidden min-h-11 w-full rounded bg-light-surface-container-lowest border border-light-outline-variant text-light-primary font-label text-label-lg" onClick={() => setEntryOpen((open) => !open)}>录入阶段/学校成绩</button> : null}
        {phase === "loading" ? <p className="font-body text-body-md">正在读取学习报告</p> : null}
        {phase === "ready" ? (
        <>
        <section className={card}>
          <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
            <div className="flex flex-col gap-gutter-xs">
              <h2 className="font-title text-title-lg">{subjectLabel} · 阶段测试成绩趋势折线图</h2>
              <span className="font-body text-body-md text-light-on-surface-variant">{deltaText(summary.delta)}</span>
              {summary.score_note ? <span className="font-label text-label-md text-light-on-surface-variant">{summary.score_note}</span> : null}
            </div>
            <div className="flex flex-wrap items-center gap-gutter-sm">
              <span className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-full bg-light-on-primary-container text-light-primary font-label text-label-md"><span className="inline-block w-2.5 h-2.5 rounded-full bg-light-primary" aria-hidden="true" />机构测试 / 纸卷</span>
              <span className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-full bg-success-container text-on-success-container font-label text-label-md"><span className="inline-block w-2.5 h-2.5 rounded-full bg-success" aria-hidden="true" />学校统考录入</span>
            </div>
          </div>
          <div className="w-full max-w-full overflow-hidden bg-light-surface-container-low rounded-md p-gutter-sm">
            <ScoreTrend points={trajectory} />
          </div>
          {trajectory.some((row) => row.source === "paper") ? null : <p className="font-body text-body-md text-light-on-surface-variant">暂无已批完纸卷成绩</p>}
          {(report.incomplete_papers || []).map((row) => (
            <p key={row.paper_id} className="font-body text-body-md text-light-on-surface-variant">
              {row.title || "纸卷"} 已批 {row.confirmed_items}/{row.total_items}{row.recheck_items > 0 ? "，待复核" : ""}
            </p>
          ))}
        </section>
        <section className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg px-gutter-md py-gutter-sm flex flex-col gap-gutter-sm xl:flex-row xl:items-center xl:justify-between xl:flex-nowrap">
          <div className="flex items-center gap-gutter-sm max-lg:flex-wrap max-lg:min-w-0 lg:shrink-0">
            <h2 className="font-title text-title-lg whitespace-nowrap">学情基础分析</h2>
            <span className="px-gutter-sm py-gutter-xs rounded-full bg-light-primary text-light-on-primary font-label text-label-md tabular-nums whitespace-nowrap">
              老师综合评分：{review.teacher_rating === null || review.teacher_rating === undefined ? "未评分" : review.teacher_rating + " / 100"}
            </span>
          </div>
          <div className="flex items-center gap-gutter-xs flex-nowrap max-lg:flex-wrap max-lg:min-w-0 lg:shrink-0">
            {studentId ? <button type="button" className={reportAction} onClick={openEditor}>编辑评价</button> : null}
            {studentId ? <AiDraftButton studentId={studentId} subjectId={subject} scope={scope} termKey={termKey} onDraft={applyAiDraft} className={reportAction} /> : null}
            {studentId ? <ShareDrawer studentId={studentId} subjectId={subject} scope={scope} termKey={termKey} className={reportAction} /> : null}
          </div>
        </section>
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-gutter-md">
          <section className={card}>
            <div className="flex items-center justify-between">
              <h2 className="font-title text-title-lg">学生综合能力六边形图</h2>
              <span className="px-gutter-sm py-0.5 rounded-full bg-light-secondary-container text-light-on-secondary-container font-label text-label-md">{subjectLabel} 6 维能力</span>
            </div>
            <div className="bg-light-surface-container-low rounded-md p-gutter-sm flex items-center justify-center max-w-full overflow-hidden">
              <AbilityRadar dimensions={dimensions} />
            </div>
          </section>
          <section className={card}>
            {editing && draft ? (
              <form className="flex flex-col gap-gutter-xs" onSubmit={saveReview}>
                {aiBanner ? <p role="status" className="p-gutter-sm rounded bg-light-primary-container/40 border border-light-outline-variant font-body text-body-md text-light-on-surface">以上为 AI 草稿，请老师审阅修改后点击保存才正式生效</p> : null}
                <label className="font-label text-label-md">老师综合评分<input name="review-rating" className={field} inputMode="numeric" value={draft.rating} onChange={(event) => setDraft({ ...draft, rating: event.target.value })} /></label>
                {ABILITY_KEYS.map((key) => (
                  <label key={key} className="font-label text-label-md">{(dimensions.find((row) => row.key === key) || {}).label || key}
                    <input name={"ability-" + key} className={field} inputMode="numeric" value={draft[key] ?? ""} onChange={(event) => setDraft({ ...draft, [key]: event.target.value })} />
                  </label>
                ))}
                <label className="font-label text-label-md">优势<input name="review-strengths" className={field} value={draft.strengths} onChange={(event) => setDraft({ ...draft, strengths: event.target.value })} /></label>
                <label className="font-label text-label-md">薄弱<input name="review-weaknesses" className={field} value={draft.weaknesses} onChange={(event) => setDraft({ ...draft, weaknesses: event.target.value })} /></label>
                <label className="font-label text-label-md">建议<input name="review-suggestions" className={field} value={draft.suggestions} onChange={(event) => setDraft({ ...draft, suggestions: event.target.value })} /></label>
                <div className="flex flex-wrap items-center gap-gutter-sm">
                  <button type="submit" className={btnPrimary} disabled={saving}>保存评价</button>
                  <button type="button" className={btnOutline} onClick={() => setDraft({ ...draft, strengths: auto.strengths || "", weaknesses: auto.weaknesses || "", suggestions: auto.suggestions || "" })}>一键填入数据摘要</button>
                  {draft.suggested && Object.keys(draft.suggested).length ? <button type="button" className={btnOutline} onClick={adoptSuggested}>采用参考六维分</button> : null}
                  <button type="button" className={btnOutline} onClick={() => setEditing(false)}>取消</button>
                </div>
              </form>
            ) : null}
            <Analysis text={strengths} title="优势亮点" tone="p-gutter-sm rounded bg-success-container/60 border border-light-outline-variant" labelClass="font-label text-label-md text-on-success-container" />
            <Analysis text={weaknesses} title="薄弱与学习习惯" tone="p-gutter-sm rounded bg-warning-container/60 border border-light-outline-variant" labelClass="font-label text-label-md text-on-warning-container" />
            <Analysis text={suggestions} title="改进建议" tone="p-gutter-sm rounded bg-light-surface-container-low border border-light-outline-variant" labelClass="font-label text-label-md text-light-primary" />
          </section>
        </div>
        {studentId ? <MasteryPanel studentId={studentId} subjectId={subject} call={call} /> : null}
        {studentId ? <ReportEditionsPanel studentId={studentId} subjectId={subject} call={call} /> : null}
        <section className={card}>
          <h2 className="font-title text-title-md">阶段测评与学校成绩记录</h2>
          {trajectory.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">还没有这条学科的成绩记录。</p> : (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-gutter-sm">
              {[...trajectory].reverse().map((row) => (
                <div key={row.id} className="p-gutter-sm rounded bg-light-surface-container-low flex items-center justify-between gap-gutter-sm">
                  <span className="min-w-0">
                    <span className="block font-body text-body-md">{row.title}</span>
                    <span className="block font-label text-label-sm text-light-on-surface-variant">{sourceLabel(row.source)} · {row.date || "—"}</span>
                  </span>
                  <span className="flex items-center gap-gutter-xs shrink-0">
                    <span className="font-mono text-mono-md tabular-nums">{scoreText(row.score)} / {scoreText(row.max_score)}</span>
                    {row.score_id ? <button type="button" className="font-label text-label-sm text-light-error" onClick={() => removeScore(row.score_id)}>{armedScore === row.score_id ? "再点一次删除" : "删除"}</button> : null}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
        </>
        ) : null}
        <p className="lg:hidden font-label text-label-sm text-light-on-surface-variant">
          <Link to="/students">返回学生个人视图</Link>
        </p>
      </main>
    </div>
  );
}

function Analysis({ text, title, tone, labelClass }) {
  return (
    <div className={tone}>
      <span className={labelClass}>{title} · {text.mark}</span>
      <p className="font-body text-body-md text-light-on-surface">{text.text}</p>
    </div>
  );
}
