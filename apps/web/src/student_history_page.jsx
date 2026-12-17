import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AnalyticsSegments, AnalyticsTabs } from "./analytics_switch.jsx";
import { call, getSession } from "./auth.js";
import { formatMathText } from "./math_text.js";
import { formatBeijingTime } from "./time_format.js";
import { focusTeacherView } from "./nav_state.js";
import { studentLabel } from "./student_label.js";
import { StudentPortalControls } from "./student_portal_controls.jsx";
import { isAbortError, trackRequest } from "./stale_request.js";
import { btnOutline, btnPrimary, btnSoft, field } from "./ui_tone.js";

const REVIEW_VERSION_ID = "rev-1";
const VERDICT_LABEL = { incorrect: "错", partial: "部分对", blank: "空白" };

const rowOn = "p-gutter-sm rounded-md bg-light-primary text-light-on-primary flex items-center justify-between text-left";
const rowOff = "p-gutter-sm rounded-md hover:bg-light-surface-container-low flex items-center justify-between text-left";
const kpi = "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-xs";
const section = "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-md";
const weakCard = "p-gutter-md rounded bg-light-surface-container-low border border-light-outline-variant flex flex-col gap-gutter-xs";
const wrongCard = "p-gutter-md rounded bg-light-surface-container-low border border-light-outline-variant flex flex-col gap-gutter-sm";
const chipHot = "px-gutter-sm py-gutter-xs rounded-full bg-light-error-container text-light-on-error-container font-label text-label-md";
const chipWarm = "px-gutter-sm py-gutter-xs rounded-full bg-warning-container text-on-warning-container font-label text-label-md";
const chipNeutral = "px-gutter-sm py-gutter-xs rounded-full bg-light-surface-container-high text-light-on-surface-variant font-label text-label-md";
const archiveOn = "shrink-0 px-3 py-1 rounded-full bg-light-primary text-light-on-primary font-label text-label-sm whitespace-nowrap";
const archiveOff = "shrink-0 px-3 py-1 rounded-full bg-light-surface-container-lowest text-light-on-surface border border-light-outline-variant font-label text-label-sm whitespace-nowrap";

function ArchiveSwitch({ pressed, onClick }) {
  return (
    <button type="button" className={pressed ? archiveOn : archiveOff} aria-pressed={pressed} onClick={onClick}>含已归档</button>
  );
}

export function StudentHistoryPage() {
  const { studentId = "" } = useParams();
  const navigate = useNavigate();
  const [students, setStudents] = useState(null);
  const [query, setQuery] = useState("");
  const [history, setHistory] = useState(null);
  const [picked, setPicked] = useState([]);
  const [notice, setNotice] = useState("");
  const [issued, setIssued] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [pane, setPane] = useState("overview");
  const [includeArchived, setIncludeArchived] = useState(false);
  const rosterReads = useRef({});
  const historyReads = useRef({});

  useEffect(() => {
    const tracked = trackRequest(rosterReads.current);
    const options = tracked.signal ? { signal: tracked.signal } : undefined;
    call("/api/practice/students/summary", options)
      .then((body) => {
        if (!tracked.current()) return;
        const rows = Array.isArray(body.students) ? body.students : [];
        setStudents(rows);
        if (!studentId && rows[0]) navigate("/students/" + rows[0].student_id, { replace: true });
      })
      .catch((reason) => {
        if (!tracked.current() || isAbortError(reason)) return;
        setError(reason && reason.message ? reason.message : "学生列表暂时不可用");
      });
    return () => {
      if (rosterReads.current.controller) rosterReads.current.controller.abort();
    };
  }, [navigate, studentId]);

  useEffect(() => {
    if (!studentId) {
      setHistory(null);
      return undefined;
    }
    const tracked = trackRequest(historyReads.current);
    const options = tracked.signal ? { signal: tracked.signal } : undefined;
    setHistory(null);
    setPicked([]);
    setIssued(null);
    setNotice("");
    call("/api/practice/students/" + studentId + "/history", options)
      .then((body) => {
        if (tracked.current()) setHistory(body);
      })
      .catch((reason) => {
        if (!tracked.current() || isAbortError(reason)) return;
        setError(reason && reason.message ? reason.message : "学情暂时不可用");
      });
    return () => {
      if (historyReads.current.controller) historyReads.current.controller.abort();
    };
  }, [studentId]);

  const roster = (students || []).filter((row) => includeArchived || row.status !== "archived");
  const shown = roster.filter((row) => {
    const needle = query.trim();
    if (!needle) return true;
    return String(row.external_id || "").includes(needle) || String(row.name || "").includes(needle);
  });
  const current = (students || []).find((row) => row.student_id === studentId) || null;

  function toggleWrong(row) {
    if (!row.can_retry) return;
    const key = wrongKey(row);
    setPicked((currentRows) => {
      if (currentRows.some((item) => item.key === key)) return currentRows.filter((item) => item.key !== key);
      return currentRows.concat({ key, question_version_id: row.question_version_id });
    });
  }

  function takeLesson(group) {
    const ids = new Set(group.wrong_question_version_ids || []);
    const rows = (history.wrong_questions || []).filter((row) => row.can_retry && ids.has(row.question_version_id));
    setPicked((currentRows) => mergePicked(currentRows, rows.map(wrongPick)));
    setNotice(rows.length ? "已勾选本课时 " + rows.length + " 道可再练错题" : "本课时没有可再练的错题");
  }

  function takeSimilar(group) {
    const ids = group.similar_question_version_ids || [];
    const have = new Set(picked.map((item) => item.question_version_id));
    const add = ids.filter((id) => !have.has(id)).slice(0, 3);
    if (!add.length) {
      setNotice("没有可再加入的同类题");
      return;
    }
    setPicked((currentRows) => currentRows.concat(add.map((id) => ({ key: "similar:" + id, question_version_id: id }))));
    setNotice("已加入 " + add.length + " 道同类巩固题");
  }

  async function issueVersions(versions) {
    if (!history || !versions.length || busy) return;
    setBusy(true);
    setError("");
    try {
      const paper = await call("/api/practice/papers", {
        method: "POST",
        body: JSON.stringify({
          student_id: history.student.student_id,
          subject_id: history.student.subject_id,
          review_version_id: REVIEW_VERSION_ID,
          question_version_id: versions[0],
          items: versions.map((id) => ({ question_version_id: id })),
        }),
      });
      setIssued({ ...paper, item_count: versions.length });
      setNotice("");
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "出卷失败");
    } finally {
      setBusy(false);
    }
  }

  async function handout() {
    if (!issued || busy) return;
    setBusy(true);
    setError("");
    try {
      const paper = await call("/api/practice/papers/" + issued.paper_id + "/handout", { method: "POST", body: "{}" });
      setIssued((currentPaper) => ({ ...currentPaper, ...paper }));
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "发放失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="w-full lg:grid lg:grid-cols-[300px_1fr] min-h-screen overflow-x-hidden">
      <aside aria-label="授权学生列表" className="hidden lg:flex flex-col bg-light-surface-container-lowest border-r border-light-outline-variant p-gutter-md gap-gutter-md">
        <div className="flex items-center justify-between gap-gutter-sm min-w-0">
          <h2 className="font-title text-title-md min-w-0">授权学生列表 ({roster.length})</h2>
          <ArchiveSwitch pressed={includeArchived} onClick={() => setIncludeArchived((value) => !value)} />
        </div>
        <input className={field} placeholder="搜学号或姓名" aria-label="搜学号或姓名" value={query} onChange={(event) => setQuery(event.target.value)} />
        <div className="flex flex-col gap-gutter-xs">
          {shown.map((row) => (
            <button type="button" key={row.student_id} className={row.student_id === studentId ? rowOn : rowOff} onClick={() => navigate("/students/" + row.student_id)}>
              <span className="min-w-0">
                <span className="block font-title text-title-md truncate">{labelOf(row)}</span>
                <span className="block font-label text-label-md">{subline(row)}</span>
              </span>
              <span className="font-mono text-mono-sm tabular-nums shrink-0">{row.wrong_items} 题</span>
            </button>
          ))}
        </div>
      </aside>
      <div className="p-gutter-lg flex flex-col gap-gutter-lg bg-light-surface min-w-0">
        <header className="flex flex-wrap items-center justify-between gap-gutter-sm border-b border-light-outline-variant pb-gutter-sm">
          <div className="hidden lg:flex items-center min-w-0">
            <AnalyticsTabs current={pane === "knowledge" ? "knowledge" : "student"} onStudent={() => setPane("overview")} onKnowledge={() => setPane("knowledge")} />
          </div>
          <h1 className="lg:hidden font-headline text-display-lg-mobile">学生学情</h1>
        </header>
        <div className="lg:hidden flex flex-col gap-gutter-sm min-w-0">
          <div className="flex items-center gap-gutter-sm min-w-0">
            <select className="min-w-0 flex-1 min-h-12 px-gutter-sm py-gutter-xs pr-8 rounded bg-light-surface-container-low border border-light-outline-variant font-label text-label-md" aria-label="切换学生" value={studentId} onChange={(event) => navigate("/students/" + event.target.value)}>
              <option value="">选择学生</option>
              {roster.map((row) => (
                <option key={row.student_id} value={row.student_id}>{labelOf(row)}</option>
              ))}
            </select>
            <ArchiveSwitch pressed={includeArchived} onClick={() => setIncludeArchived((value) => !value)} />
          </div>
          <AnalyticsSegments current="student" />
        </div>
        {error ? <p className="font-body text-body-md text-light-error" role="alert">{error}</p> : null}
        {students && students.length === 0 ? <EmptyState /> : null}
        {studentId && history ? (
          <>
            <header className="flex flex-col gap-gutter-md md:flex-row md:items-start md:justify-between">
              <div className="flex flex-col gap-gutter-xs min-w-0">
                <h1 className="font-headline text-headline-lg">{labelOf(history.student)}</h1>
                <p className="inline-flex w-fit px-gutter-sm py-gutter-xs rounded-full bg-light-secondary-container text-light-on-secondary-container font-label text-label-md">{history.student.grade || "未填年级"} · {history.student.subject_id || "未填学科"}</p>
                <p className="font-body text-body-md text-light-on-surface-variant">汇总已确认答题记录与薄弱课时，支持勾选跨卷错题一键生成再练纸卷。</p>
              </div>
              <div className="flex flex-wrap items-center gap-gutter-sm">
                <Link to={"/reports/" + studentId} className="px-gutter-md py-gutter-sm rounded bg-light-surface-container-lowest border border-light-outline-variant text-light-on-surface font-label text-label-lg inline-flex items-center gap-gutter-xs whitespace-nowrap">查看学习报告</Link>
                <button type="button" className={btnPrimary} disabled={picked.length < 1 || busy} onClick={() => issueVersions(picked.map((item) => item.question_version_id))}>
                  生成错题再练卷 (已选 {picked.length} 题)
                </button>
              </div>
            </header>
            <StudentPortalControls studentId={studentId} initialSubjectId={history.student.subject_id || "math"} />
            {notice ? <p className="font-body text-body-md" role="status">{notice}</p> : null}
            {issued ? <IssuedCard paper={issued} busy={busy} onHandout={handout} /> : null}
            {pane === "knowledge" ? (
              <KnowledgePane history={history} picked={picked} onToggle={toggleWrong} onLesson={takeLesson} onSimilar={takeSimilar} />
            ) : (
            <>
            <section className="grid grid-cols-2 md:grid-cols-4 gap-gutter-sm" aria-label="学情摘要">
              <Kpi label="历史累计答题" value={history.summary.confirmed_items + " 题"} />
              <Kpi label="累计错题率" value={percent(history.summary.error_rate)} />
              <Kpi label="全部批完纸卷" value={history.summary.confirmed_papers + " / " + history.summary.total_papers + " 份"} note={gradingNote(history)} />
              <Kpi label="薄弱课时定位" value={history.summary.top_weak_lesson || "暂无薄弱课时"} />
            </section>
            {history.summary && history.summary.score_note ? <p className="font-label text-label-md text-light-on-surface-variant">{history.summary.score_note}</p> : null}
            {history.summary && Object.prototype.hasOwnProperty.call(history.summary, "full_correct_rate") ? <p className="font-label text-label-md text-light-on-surface-variant">完全正确率 {pointsPercent(history.summary.full_correct_rate)} · 需改进率 {pointsPercent(history.summary.needs_improvement_rate)}</p> : null}
            <section className={section}>
              <h2 className="font-title text-title-lg">薄弱课时分析与同类题抽选</h2>
              {history.weak_groups.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">暂无已确认错题，还不能定位薄弱课时。</p> : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
                  {history.weak_groups.map((group) => (
                    <article key={group.group_key} className={weakCard}>
                      <div className="flex items-center justify-between gap-gutter-sm">
                        <h3 className="font-title text-title-md">{group.lesson_title}</h3>
                        <span className={Number(group.error_rate) >= 0.5 ? chipHot : chipWarm}>错 {group.wrong_count} / 共 {group.total_confirmed}</span>
                      </div>
                      <div className="flex flex-wrap gap-gutter-sm">
                        <button type="button" className={btnOutline} onClick={() => takeLesson(group)}>勾选本课时错题</button>
                        {group.similar_question_version_ids.length > 0 ? (
                          <button type="button" className={btnOutline} onClick={() => takeSimilar(group)}>抽同类巩固题（{group.similar_question_version_ids.length} 道可选）</button>
                        ) : null}
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>
            <section className={section}>
              <div className="flex items-center justify-between gap-gutter-sm">
                <h2 className="font-title text-title-lg">跨卷错题本与原题重做</h2>
                <span className="font-label text-label-md text-light-on-surface-variant">{history.wrong_questions.length} 题</span>
              </div>
              <div className="flex gap-gutter-sm">
                <button type="button" className={btnOutline} onClick={() => setPicked((history.wrong_questions || []).filter((row) => row.can_retry).map(wrongPick))}>全选可再练</button>
                <button type="button" className={btnOutline} onClick={() => setPicked([])}>清空</button>
              </div>
              {history.wrong_questions.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">错题本是空的。未确认的建议不会出现在这里。</p> : history.wrong_questions.map((row) => (
                <article key={row.paper_id + "-" + row.order_no} className={wrongCard}>
                  <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
                    <label className="inline-flex items-center gap-gutter-sm font-label text-label-md shrink-0">
                      <input type="checkbox" aria-label={"加入再练 " + row.paper_short_code + " 第 " + row.order_no + " 题"} disabled={!row.can_retry} checked={picked.some((item) => item.key === wrongKey(row))} onChange={() => toggleWrong(row)} />
                      {row.retired || !row.can_retry ? <span>已停用不可再练</span> : <span>加入再练</span>}
                    </label>
                    <span className="font-mono text-mono-sm text-light-on-surface-variant min-w-0">来自 #{row.paper_short_code} · 第 {row.order_no} 题 · {row.lesson_title}</span>
                    <span className={(row.verdict === "incorrect" ? chipHot : chipWarm) + " shrink-0"}>{VERDICT_LABEL[row.verdict] || row.verdict}</span>
                  </div>
                  <p className="font-body text-body-md">{formatMathText(row.stem)}</p>
                  <p className="font-body text-body-md text-light-on-surface-variant">参考答案 {formatMathText(row.standard_answer)}</p>
                  {row.corrected_transcription ? <p className="font-body text-body-md">修正转写 {formatMathText(row.corrected_transcription)}</p> : null}
                  {row.comment ? <p className="font-body text-body-md">老师评语 {row.comment}</p> : null}
                  <div className="flex flex-wrap gap-gutter-sm">
                    <button type="button" className={btnOutline} disabled={!row.can_retry || busy} onClick={() => issueVersions([row.question_version_id])}>原题重做</button>
                    <Link className={btnSoft} to={"/papers/" + row.paper_id + "/grade"}>回看原卷批改</Link>
                  </div>
                </article>
              ))}
            </section>
            <section className={section}>
              <h2 className="font-title text-title-lg">历史纸卷档案（已冻结当时快照）</h2>
              {history.papers.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">还没有历史纸卷。</p> : history.papers.map((paper) => (
                <div key={paper.paper_id} className="flex flex-col gap-gutter-sm md:flex-row md:items-center md:justify-between py-gutter-sm border-b border-light-outline-variant">
                  <div className="min-w-0">
                    <p className="font-mono text-mono-sm">#{paper.short_code} · {formatBeijingTime(paper.issued_on) || "未标日期"}</p>
                    <p className="font-body text-body-md">{paper.item_count} 题 · 已确认 {paper.confirmed_count} · 做对 {paper.correct_count}</p>
                  </div>
                  <div className="flex flex-wrap items-center gap-gutter-sm">
                    <span className={chipNeutral}>{paper.status}</span>
                    {paper.file_id ? <a className={btnSoft} href={"/api/practice/files/" + paper.file_id} target="_blank" rel="noreferrer">打开 PDF</a> : null}
                    <Link className={btnOutline} to={"/papers/" + paper.paper_id + "/grade"}>回看原卷</Link>
                  </div>
                </div>
              ))}
            </section>
            </>
            )}
          </>
        ) : null}
        {students && students.length > 0 && !history && !error ? <p className="font-body text-body-md">正在读取学情</p> : null}
      </div>
    </div>
  );
}

function Kpi({ label, value, note = "" }) {
  return (
    <article className={kpi}>
      <p className="font-label text-label-md text-light-on-surface-variant">{label}</p>
      <p className="font-headline text-headline-lg tabular-nums">{value}</p>
      {note ? <p className="font-label text-label-sm text-light-on-surface-variant">{note}</p> : null}
    </article>
  );
}

function gradingNote(history) {
  const papers = history && Array.isArray(history.papers) ? history.papers : [];
  const partial = papers.filter((paper) => {
    const confirmed = Number(paper.confirmed_count) || 0;
    const total = Number(paper.item_count) || 0;
    return confirmed > 0 && total > 0 && confirmed < total && paper.done !== true;
  }).length;
  return partial > 0 ? "另有 " + partial + " 份批改中" : "";
}

function masteryPct(row) {
  if (row && row.mastery !== undefined && row.mastery !== null && row.mastery !== "") {
    const direct = Number(row.mastery);
    if (!Number.isNaN(direct)) return Math.max(0, Math.min(100, direct));
  }
  const total = Number(row && row.total_confirmed) || 0;
  const wrong = Number(row && row.wrong_count) || 0;
  if (!total) return 0;
  return Math.max(0, Math.min(100, Math.round((1 - wrong / total) * 1000) / 10));
}

function pointRows(history) {
  const rows = history && Array.isArray(history.knowledge_points) ? history.knowledge_points : [];
  return rows.filter((row) => row && (row.name || row.point_name));
}

function KnowledgePane({ history, picked, onToggle, onLesson, onSimilar }) {
  const points = pointRows(history);
  const lessons = history.weak_groups || [];
  const wrongs = history.wrong_questions || [];
  return (
    <section className={section} aria-label="知识点掌握">
      <h2 className="font-title text-title-lg">知识点与课时掌握度</h2>
      {points.length > 0 ? (
        <div className="flex flex-col gap-gutter-sm">
          {points.map((row) => (
            <MasteryBar key={row.point_id || row.name || row.point_name} label={row.name || row.point_name} rate={masteryPct(row)} />
          ))}
        </div>
      ) : (
        <>
          <p className="font-body text-body-md text-light-on-surface-variant">暂无知识点打标数据。下面按已确认课时展示掌握度。</p>
          {lessons.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">还没有已确认的课时掌握记录。</p> : (
            <div className="flex flex-col gap-gutter-sm">
              {lessons.map((group) => (
                <MasteryBar key={group.group_key} label={group.lesson_title} rate={masteryPct(group)} />
              ))}
            </div>
          )}
        </>
      )}
      <h3 className="font-title text-title-md">薄弱项与失分题</h3>
      {lessons.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">暂无已确认错题，还不能定位薄弱课时。</p> : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
          {lessons.map((group) => (
            <article key={group.group_key} className={weakCard}>
              <h4 className="font-title text-title-md">{group.lesson_title}</h4>
              <p className="font-label text-label-md text-light-on-surface-variant">失分 {group.wrong_count} / 共 {group.total_confirmed}</p>
              <div className="flex flex-wrap gap-gutter-sm">
                <button type="button" className={btnOutline} onClick={() => onLesson(group)}>勾选本课时错题</button>
                {group.similar_question_version_ids && group.similar_question_version_ids.length > 0 ? (
                  <button type="button" className={btnOutline} onClick={() => onSimilar(group)}>抽同类巩固题（{group.similar_question_version_ids.length} 道可选）</button>
                ) : null}
              </div>
            </article>
          ))}
        </div>
      )}
      {wrongs.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">错题本是空的。未确认的建议不会出现在这里。</p> : wrongs.map((row) => (
        <article key={row.paper_id + "-" + row.order_no} className={wrongCard}>
          <label className="inline-flex items-center gap-gutter-sm font-label text-label-md">
            <input type="checkbox" aria-label={"加入再练 " + row.paper_short_code + " 第 " + row.order_no + " 题"} disabled={!row.can_retry} checked={picked.some((item) => item.key === wrongKey(row))} onChange={() => onToggle(row)} />
            <span>{row.lesson_title} · 第 {row.order_no} 题</span>
          </label>
          <p className="font-body text-body-md">{formatMathText(row.stem)}</p>
        </article>
      ))}
    </section>
  );
}

function MasteryBar({ label, rate }) {
  const width = Math.max(0, Math.min(100, Number(rate) || 0));
  return (
    <div className="grid grid-cols-[120px_1fr_48px] items-center gap-gutter-sm">
      <span className="font-body text-body-md truncate">{label}</span>
      <div className="h-2.5 rounded-full bg-light-surface-container overflow-hidden">
        <div className="h-full rounded-full bg-light-primary" style={{ width: width + "%" }} />
      </div>
      <span className="font-mono text-mono-sm text-right tabular-nums">{width.toFixed(1)}%</span>
    </div>
  );
}

export function IssuedCard({ paper, busy, onHandout }) {
  const handed = paper.status === "已发放";
  return (
    <section className={section} aria-label="新卷">
      <p className="font-title text-title-md">新卷 #{String(paper.paper_id || "").slice(0, 8)}</p>
      <p className="font-body text-body-md">{paper.item_count} 题</p>
      <span className={chipNeutral}>{paper.status}</span>
      <div className="flex flex-wrap gap-gutter-sm">
        {paper.file_id ? <a className={btnSoft} href={"/api/practice/files/" + paper.file_id} target="_blank" rel="noreferrer">打开 PDF</a> : null}
        <button type="button" className={btnPrimary} disabled={busy || handed} onClick={onHandout}>正式发放</button>
        <Link className={btnOutline} to={"/papers/" + paper.paper_id + "/grade"}>去批改</Link>
      </div>
    </section>
  );
}

function canOpenRoster() {
  const session = getSession();
  if (!session) return false;
  if (session.role === "admin") return true;
  const scope = session.student_roster_scope;
  return scope === "own" || scope === "school";
}

function EmptyState() {
  return (
    <section className={section}>
      <h1 className="font-headline text-headline-lg">还没有可查看的学生</h1>
      <p className="font-body text-body-md text-light-on-surface-variant">授权学生出现后，这里汇总已确认的答题记录。未确认的建议不会计入。</p>
      <div className="flex flex-wrap gap-gutter-sm">
        {canOpenRoster() ? <Link className={btnOutline} to="/roster">去学生名册</Link> : null}
        <Link className={btnPrimary} to="/" onClick={() => focusTeacherView("compose")}>去题库与组卷</Link>
      </div>
    </section>
  );
}

function labelOf(row) {
  return studentLabel(row.student_id, [row]);
}

function subline(row) {
  const grade = row.grade || "未填年级";
  if (row.confirmed_items > 0) return grade + " · 错题率 " + percent(row.error_rate);
  return grade + " · 暂无已确认记录";
}

function percent(rate) {
  if (rate === null || rate === undefined || rate === "") return "暂无有效数据";
  return (Number(rate) * 100).toFixed(1) + "%";
}

function pointsPercent(rate) {
  if (rate === null || rate === undefined || rate === "") return "暂无有效数据";
  return Number(rate).toFixed(1) + "%";
}

function wrongKey(row) {
  return row.paper_id + ":" + row.order_no;
}

function wrongPick(row) {
  return { key: wrongKey(row), question_version_id: row.question_version_id };
}

function mergePicked(currentRows, extra) {
  const keys = new Set(currentRows.map((item) => item.key));
  return currentRows.concat(extra.filter((item) => !keys.has(item.key)));
}
