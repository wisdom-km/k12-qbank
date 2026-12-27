import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AnalyticsTabs } from "./analytics_switch.jsx";
import { subjectLabel } from "./academic_subjects.js";
import { call, getSession } from "./auth.js";
import { formatMathText } from "./math_text.js";
import { formatBeijingTime } from "./time_format.js";
import { focusTeacherView } from "./nav_state.js";
import { studentLabel } from "./student_label.js";
import { StudentPortalControls } from "./student_portal_controls.jsx";
import { isAbortError, trackRequest } from "./stale_request.js";
import { btnOutline, btnPrimary, btnSoft, btnText, field } from "./ui_tone.js";

const REVIEW_VERSION_ID = "rev-1";
const VERDICT_LABEL = { incorrect: "错", partial: "部分对", blank: "空白" };

const rowOn = "p-gutter-sm rounded-md bg-light-primary/10 text-light-primary flex items-center justify-between text-left";
const rowOff = "p-gutter-sm rounded-md hover:bg-light-surface-container-low flex items-center justify-between text-left";
const section = "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-md";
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
      <div className="p-gutter-md lg:p-gutter-lg flex flex-col gap-gutter-md bg-light-surface min-w-0">
        <AnalyticsTabs current={pane === "knowledge" ? "knowledge" : "student"} onStudent={() => setPane("overview")} onKnowledge={() => setPane("knowledge")} />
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
        </div>
        {error ? <p className="font-body text-body-md text-light-error" role="alert">{error}</p> : null}
        {students && students.length === 0 ? <EmptyState /> : null}
        {studentId && history ? (
          <>
            <header className="flex flex-wrap items-end justify-between gap-gutter-sm">
              <div className="min-w-0">
                <h1 className="font-headline text-headline-lg">{labelOf(history.student)}</h1>
                <p className="font-body text-body-md text-light-on-surface-variant">{[history.student.grade || "未填年级", history.student.subject_id ? subjectLabel(history.student.subject_id) : "未填学科"].join(" · ")}</p>
              </div>
              <Link to={"/mistakes?view=points&student=" + encodeURIComponent(studentId)} className={btnText}>出巩固单</Link>
              <Link to={"/reports/" + studentId} className={btnText}>查看学习报告</Link>
            </header>
            {notice ? <p className="font-body text-body-md" role="status">{notice}</p> : null}
            {issued ? <IssuedCard paper={issued} busy={busy} onHandout={handout} /> : null}
            {pane === "knowledge" ? (
              <KnowledgePane history={history} onLesson={(group) => { takeLesson(group); setPane("overview"); }} />
            ) : (
            <>
            <section className={section} aria-label="学情摘要">
              <dl className="grid grid-cols-2 md:grid-cols-4 gap-gutter-md m-0">
                <Fact label="已确认答题" value={history.summary.confirmed_items + " 题"} />
                <Fact label="累计错题率" value={percent(history.summary.error_rate)} />
                <Fact label="全部批完纸卷" value={history.summary.confirmed_papers + " / " + history.summary.total_papers + " 份"} note={gradingNote(history)} />
                <Fact label="最薄弱课时" value={history.summary.top_weak_lesson || "暂无"} />
              </dl>
              {history.summary.score_note || history.summary.full_correct_rate !== undefined ? (
                <p className="font-label text-label-sm text-light-on-surface-variant">
                  {history.summary.full_correct_rate !== undefined ? "完全正确率 " + pointsPercent(history.summary.full_correct_rate) + " · 需改进率 " + pointsPercent(history.summary.needs_improvement_rate) + "。" : ""}{history.summary.score_note || ""}
                </p>
              ) : null}
            </section>
            <section className={section} aria-label="错题再练">
              <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
                <div className="min-w-0">
                  <h2 className="font-title text-title-lg">错题再练</h2>
                  <p className="font-body text-body-md text-light-on-surface-variant">勾选错题，生成一张新卷。共 {history.wrong_questions.length} 道错题。</p>
                </div>
                <button type="button" className={btnPrimary} disabled={picked.length < 1 || busy} onClick={() => issueVersions(picked.map((item) => item.question_version_id))}>
                  生成错题再练卷 (已选 {picked.length} 题)
                </button>
              </div>
              {history.weak_groups.length ? (
                <div className="flex flex-col divide-y divide-light-outline-variant" aria-label="薄弱课时">
                  {history.weak_groups.map((group) => (
                    <div key={group.group_key} className="flex flex-wrap items-center justify-between gap-x-gutter-sm">
                      <p className="min-w-0 font-body text-body-md">{group.lesson_title} <span className="font-label text-label-md text-light-on-surface-variant">错 {group.wrong_count} / 共 {group.total_confirmed}</span></p>
                      <span className="flex flex-wrap">
                        <button type="button" className={btnText} onClick={() => takeLesson(group)}>勾选本课时错题</button>
                        {group.similar_question_version_ids.length > 0 ? (
                          <button type="button" className={btnText} onClick={() => takeSimilar(group)}>加几道同类题</button>
                        ) : null}
                      </span>
                    </div>
                  ))}
                </div>
              ) : null}
              {history.wrong_questions.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">暂无已确认错题。批改时没确认的建议不会出现在这里。</p> : (
                <>
                  <div className="flex">
                    <button type="button" className={btnText} onClick={() => setPicked((history.wrong_questions || []).filter((row) => row.can_retry).map(wrongPick))}>全选可再练</button>
                    {picked.length ? <button type="button" className={btnText} onClick={() => setPicked([])}>清空</button> : null}
                  </div>
                  <ul className="list-none m-0 p-0 flex flex-col divide-y divide-light-outline-variant">
                    {history.wrong_questions.map((row) => (
                      <li key={row.paper_id + "-" + row.order_no} className="flex items-start gap-gutter-sm py-gutter-sm min-w-0">
                        <input type="checkbox" className="mt-1.5 w-5 h-5 shrink-0" aria-label={"加入再练 " + row.paper_short_code + " 第 " + row.order_no + " 题"} disabled={!row.can_retry} checked={picked.some((item) => item.key === wrongKey(row))} onChange={() => toggleWrong(row)} />
                        <details className="min-w-0 flex-1">
                          <summary className="cursor-pointer list-none">
                            <span className="block font-body text-body-md break-words">{formatMathText(row.stem)}</span>
                            <span className="block font-label text-label-md text-light-on-surface-variant">{VERDICT_LABEL[row.verdict] || row.verdict} · {row.lesson_title} · 卷 #{row.paper_short_code} 第 {row.order_no} 题{row.retired || !row.can_retry ? " · 已停用不可再练" : ""}</span>
                          </summary>
                          <div className="flex flex-col gap-gutter-xs pt-gutter-xs">
                            <p className="font-body text-body-md text-light-on-surface-variant">参考答案 {formatMathText(row.standard_answer)}</p>
                            {row.corrected_transcription ? <p className="font-body text-body-md">修正转写 {formatMathText(row.corrected_transcription)}</p> : null}
                            {row.comment ? <p className="font-body text-body-md">老师评语 {row.comment}</p> : null}
                            <div className="flex flex-wrap">
                              <button type="button" className={btnText} disabled={!row.can_retry || busy} onClick={() => issueVersions([row.question_version_id])}>只重做这道题</button>
                              <Link className={btnText} to={"/papers/" + row.paper_id + "/grade"}>回看原卷批改</Link>
                            </div>
                          </div>
                        </details>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </section>
            <details className={section}>
              <summary className="cursor-pointer font-title text-title-lg">历史纸卷档案（{history.papers.length}）</summary>
              {history.papers.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant pt-gutter-sm">还没有历史纸卷。</p> : history.papers.map((paper) => (
                <div key={paper.paper_id} className="flex flex-wrap items-center justify-between gap-gutter-sm py-gutter-sm border-b border-light-outline-variant">
                  <div className="min-w-0">
                    <p className="font-body text-body-md">{formatBeijingTime(paper.issued_on) || "未标日期"} · {paper.item_count} 题</p>
                    <p className="font-label text-label-md text-light-on-surface-variant">#{paper.short_code} · {paper.status} · 已确认 {paper.confirmed_count} · 做对 {paper.correct_count}</p>
                  </div>
                  <div className="flex flex-wrap items-center">
                    {paper.file_id ? <a className={btnText} href={"/api/practice/files/" + paper.file_id} target="_blank" rel="noreferrer">打开 PDF</a> : null}
                    <Link className={btnText} to={"/papers/" + paper.paper_id + "/grade"}>回看原卷</Link>
                  </div>
                </div>
              ))}
            </details>
            <StudentPortalControls studentId={studentId} initialSubjectId={history.student.subject_id || "math"} />
            </>
            )}
          </>
        ) : null}
        {students && students.length > 0 && !history && !error ? <p className="font-body text-body-md">正在读取学情</p> : null}
      </div>
    </div>
  );
}

function Fact({ label, value, note = "" }) {
  return (
    <div className="min-w-0">
      <dt className="font-label text-label-md text-light-on-surface-variant">{label}</dt>
      <dd className="m-0 font-title text-title-lg tabular-nums break-words">{value}</dd>
      {note ? <dd className="m-0 font-label text-label-sm text-light-on-surface-variant">{note}</dd> : null}
    </div>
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

function KnowledgePane({ history, onLesson }) {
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
      {lessons.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">暂无已确认错题，还不能定位薄弱课时。</p> : (
        <>
          <h3 className="font-title text-title-md">失分的课时</h3>
          <ul className="list-none m-0 p-0 flex flex-col divide-y divide-light-outline-variant">
            {lessons.map((group) => {
              const ids = new Set(group.wrong_question_version_ids || []);
              return (
                <li key={group.group_key} className="py-gutter-sm min-w-0">
                  <div className="flex flex-wrap items-center justify-between gap-x-gutter-sm">
                    <p className="font-body text-body-md">{group.lesson_title} <span className="font-label text-label-md text-light-on-surface-variant">失分 {group.wrong_count} / 共 {group.total_confirmed}</span></p>
                    <button type="button" className={btnText} onClick={() => onLesson(group)}>去再练这些题</button>
                  </div>
                  {wrongs.filter((row) => ids.has(row.question_version_id)).map((row) => (
                    <p key={row.paper_id + "-" + row.order_no} className="font-body text-body-md text-light-on-surface-variant break-words">{formatMathText(row.stem)}</p>
                  ))}
                </li>
              );
            })}
          </ul>
        </>
      )}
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
