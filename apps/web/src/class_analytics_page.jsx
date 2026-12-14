import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { call } from "./auth.js";
import { isAbortError, trackRequest } from "./stale_request.js";
import { AnalyticsSegments, AnalyticsTabs } from "./analytics_switch.jsx";
import { focusTeacherView } from "./nav_state.js";
import { studentLabel } from "./student_label.js";

const BINS = ["<60", "60-70", "70-80", "80-90", "90-95", "≥95"];
const BAR = {
  "<60": "w-full max-w-10 rounded-t bg-light-primary/60",
  "60-70": "w-full max-w-10 rounded-t bg-light-primary/70",
  "70-80": "w-full max-w-10 rounded-t bg-light-primary/80",
  "80-90": "w-full max-w-10 rounded-t bg-light-primary/90",
  "90-95": "w-full max-w-10 rounded-t bg-light-primary",
  "≥95": "w-full max-w-10 rounded-t bg-light-primary/75",
};
const RING = 2 * Math.PI * 46;
const selectClass = "px-gutter-sm py-gutter-xs pr-8 rounded bg-light-surface-container-lowest border border-light-outline-variant font-label text-label-md text-light-on-surface min-w-[132px] max-w-full";
const selectMobile = "w-full min-w-0 max-w-full px-gutter-sm py-gutter-xs pr-8 rounded bg-light-surface-container-low border border-light-outline-variant font-label text-label-md text-light-on-surface";

export function ClassAnalyticsPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const knowledgeFocus = location.hash === "#knowledge-mastery";
  const [group, setGroup] = useState("全部");
  const [issuedOn, setIssuedOn] = useState("");
  const [batchId, setBatchId] = useState("");
  const [view, setView] = useState("current");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const classReads = useRef({});

  useEffect(() => {
    const params = new URLSearchParams();
    if (group && group !== "全部") params.set("group", group);
    if (issuedOn) params.set("issued_on", issuedOn);
    if (batchId) params.set("batch_id", batchId);
    if (view) params.set("view", view);
    const query = params.toString();
    const tracked = trackRequest(classReads.current);
    const options = tracked.signal ? { signal: tracked.signal } : undefined;
    call("/api/practice/analytics/class" + (query ? "?" + query : ""), options)
      .then((body) => {
        if (!tracked.current()) return;
        setData(body);
        setError("");
      })
      .catch((reason) => {
        if (!tracked.current() || isAbortError(reason)) return;
        setError(reason && reason.message ? reason.message : "读取失败");
      });
    return () => {
      if (classReads.current.controller) classReads.current.controller.abort();
    };
  }, [group, issuedOn, batchId, view]);

  useEffect(() => {
    if (!knowledgeFocus) return undefined;
    const node = document.getElementById("knowledge-mastery");
    if (node && typeof node.scrollIntoView === "function") node.scrollIntoView();
    return undefined;
  }, [knowledgeFocus, data]);

  const summary = (data && data.summary) || {};
  const overview = (data && data.mastery_overview) || {};
  const distribution = binsOf(data);
  const lessons = ((data && data.lessons) || []).slice(0, 6);
  const focus = (data && data.focus_students) || [];
  const groups = (data && data.filters && data.filters.groups) || [];
  const dates = (data && data.filters && data.filters.dates) || [];
  const batches = batchOptions((data && data.filters && data.filters.batches) || [], batchId);
  const dateOptions = issuedOn && !dates.includes(issuedOn) ? [issuedOn].concat(dates) : dates;
  const empty = data && Number(summary.active_students) === 0;
  const maxCount = distribution.reduce((max, row) => Math.max(max, row.count), 0);

  function compose() {
    focusTeacherView("compose");
    navigate("/");
  }

  return (
    <main className="w-full min-h-screen p-gutter-md lg:p-gutter-lg flex flex-col gap-gutter-md lg:gap-gutter-lg bg-light-surface min-w-0">
      <header className="hidden lg:flex flex-wrap items-center justify-between gap-gutter-md border-b border-light-outline-variant pb-gutter-sm">
        <AnalyticsTabs current={knowledgeFocus ? "knowledge" : "class"} />
        <Filters group={group} groups={groups} issuedOn={issuedOn} dates={dateOptions} batchId={batchId} batches={batches} view={view} onGroup={setGroup} onDate={setIssuedOn} onBatch={setBatchId} onView={setView} />
      </header>
      <header className="lg:hidden sticky top-0 z-10 bg-light-surface border-b border-light-outline-variant px-gutter-md pt-gutter-md pb-gutter-sm flex flex-col gap-gutter-sm">
        <div className="flex items-center justify-between gap-gutter-sm">
          <h1 className="font-headline text-display-lg-mobile text-light-on-surface truncate">班级学情</h1>
          <select aria-label="选择年级班级" className={selectMobile + " shrink max-w-[46%]"} value={group} onChange={(event) => setGroup(event.target.value)}>
            {groups.map((row) => (
              <option key={row.key} value={row.key}>{row.label} ({row.student_count}人)</option>
            ))}
          </select>
        </div>
        <AnalyticsSegments current="class" />
        <select aria-label="选择发放日期" className={selectMobile} value={issuedOn} onChange={(event) => setIssuedOn(event.target.value)}>
          <option value="">全部批次</option>
          {dateOptions.map((date) => <option key={date} value={date}>{date}</option>)}
        </select>
        <select aria-label="按测验批次筛选" className={selectMobile} value={batchId} onChange={(event) => setBatchId(event.target.value)}>
          <option value="">全部测验</option>
          {batches.map((row) => <option key={row.batch_id} value={row.batch_id}>{batchLabel(row)}</option>)}
        </select>
        <ViewSelect view={view} onView={setView} className={selectMobile} />
      </header>
      {error ? <p className="font-body text-body-md text-light-error" role="alert">{error}</p> : null}
      {!data && !error ? <p className="font-body text-body-md">正在读取班级学情</p> : null}
      {data ? (
        <>
          {knowledgeFocus ? null : (
          <>
          <section className="grid grid-cols-2 lg:grid-cols-4 gap-gutter-md" aria-label="班级指标">
            <div className="rounded-xl bg-light-primary text-light-on-primary p-gutter-md flex flex-col gap-gutter-xs min-w-0">
              <span className="font-label text-label-md opacity-90">班级平均完全正确率</span>
              <span className="font-headline text-headline-lg lg:text-display-lg tabular-nums">{scoreText(classAverage(summary))}</span>
              {summary.score_note ? <span className="font-label text-label-sm opacity-90">{summary.score_note}</span> : null}
              <span className="font-label text-label-sm opacity-90 tabular-nums">已确认 {summary.confirmed_items || 0} 题 · {summary.active_students || 0} 名学生</span>
            </div>
            <WhiteKpi label="总体作答完全正确率" value={scoreText(namedRate(summary, "overall_correct_rate"))} />
            <WhiteKpi label="最高正确率" value={scoreText(summary.max_score)} />
            <WhiteKpi label="最低正确率" value={scoreText(summary.min_score)} />
            <WhiteKpi label="达标率 (≥60%)" value={scoreText(summary.pass_rate)} />
            <WhiteKpi label="批改完成率" value={scoreText(namedRate(summary, "grading_completion_rate"))} />
            <WhiteKpi label="收卷进度" value={scoreText(namedRate(summary, "received_rate"))} />
            <WhiteKpi label="未参加人数" value={countText(summary.unparticipated_students)} />
            <WhiteKpi label="需改进率" value={scoreText(namedRate(summary, "needs_improvement_rate"))} />
            <WhiteKpi label="部分对率" value={scoreText(namedRate(summary, "partial_rate"))} />
            <WhiteKpi label="错题率" value={scoreText(namedRate(summary, "incorrect_rate"))} />
            <WhiteKpi label="空白率" value={scoreText(namedRate(summary, "blank_rate"))} />
          </section>
          <section className="grid grid-cols-1 lg:grid-cols-2 gap-gutter-md">
            <article className="bg-light-surface-container-lowest border border-light-outline-variant rounded-xl p-gutter-md flex flex-col gap-gutter-md min-w-0">
              <div className="flex items-center justify-between gap-gutter-sm">
                <h2 className="font-title text-title-lg text-light-on-surface">正确率分布（人数）</h2>
                <span className="font-label text-label-sm text-light-on-surface-variant">共 {summary.active_students || 0} 名学生</span>
              </div>
              {empty ? <EmptyHint onCompose={compose} /> : (
                <>
                  <div className="grid grid-cols-6 gap-gutter-sm items-end pt-gutter-md h-44 border-b border-light-outline-variant pb-gutter-xs">
                    {distribution.map((row) => (
                      <div key={row.label} className="flex flex-col items-center justify-end gap-1 h-full min-w-0">
                        <span className="font-mono text-mono-sm text-light-on-surface tabular-nums">{row.count}</span>
                        <div className="w-full flex-1 flex items-end">
                          <div className={BAR[row.label] || BAR["<60"]} style={{ height: barHeight(row.count, maxCount) }} />
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="grid grid-cols-6 gap-gutter-sm text-center font-mono text-mono-sm text-light-on-surface-variant">
                    {distribution.map((row) => <span key={row.label}>{row.label}</span>)}
                  </div>
                </>
              )}
            </article>
            <article className="bg-light-surface-container-lowest border border-light-outline-variant rounded-xl p-gutter-md flex flex-col gap-gutter-md min-w-0">
              <h2 className="font-title text-title-lg text-light-on-surface">课时掌握情况</h2>
              {empty ? <EmptyHint onCompose={compose} /> : <Donut overview={overview} />}
            </article>
          </section>
          </>
          )}
          <section id="knowledge-mastery" className="grid grid-cols-1 lg:grid-cols-2 gap-gutter-md">
            <article className="bg-light-surface-container-lowest border border-light-outline-variant rounded-xl p-gutter-md flex flex-col gap-gutter-md min-w-0">
              <div className="flex items-center justify-between gap-gutter-sm">
                <h2 className="font-title text-title-lg text-light-on-surface">{knowledgeFocus ? "班级课时与知识点掌握" : "课时掌握度（前6项）"}</h2>
                <button type="button" className="px-gutter-sm py-gutter-xs rounded bg-light-primary text-light-on-primary font-label text-label-md whitespace-nowrap" onClick={compose}>针对薄弱项组卷</button>
              </div>
              {lessons.length === 0 ? <EmptyHint onCompose={compose} /> : (
                <div className="flex flex-col gap-gutter-sm">
                  {lessons.map((row) => <LessonBar key={row.group_key} row={row} />)}
                </div>
              )}
            </article>
            <article className="bg-light-surface-container-lowest border border-light-outline-variant rounded-xl p-gutter-md flex flex-col gap-gutter-md min-w-0">
              <div className="flex items-center justify-between gap-gutter-sm">
                <h2 className="font-title text-title-lg text-light-on-surface">学生个人视图入口（重点关注）</h2>
                <Link to="/students" className="font-label text-label-md text-light-primary whitespace-nowrap">查看全部学生 →</Link>
              </div>
              {focus.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">还没有已确认作答的学生。确认几份卷之后，薄弱的学生会出现在这里。</p> : (
                <ul className="flex flex-col divide-y divide-light-outline-variant">
                  {focus.map((row) => (
                    <li key={row.student_id} className="py-gutter-sm flex items-center justify-between gap-gutter-sm">
                      <div className="flex flex-col min-w-0">
                        <span className="font-title text-title-md text-light-on-surface truncate">{studentLabel(row.student_id, [row])}</span>
                        <span className="font-label text-label-sm text-light-tertiary">薄弱：{row.top_weak_lesson || "未归类"} ({scoreText(row.top_weak_rate)}) · 当前正确率 {scoreText(row.score)}</span>
                      </div>
                      <Link to={"/students/" + row.student_id} className="px-gutter-sm py-gutter-xs rounded bg-light-surface-container text-light-primary font-label text-label-md whitespace-nowrap">个人详情</Link>
                    </li>
                  ))}
                </ul>
              )}
            </article>
          </section>
        </>
      ) : null}
    </main>
  );
}

function Filters({ group, groups, issuedOn, dates, batchId, batches, view, onGroup, onDate, onBatch, onView }) {
  return (
    <div className="flex flex-wrap items-center gap-gutter-sm min-w-0">
      <label className="flex items-center gap-gutter-xs">
        <span className="font-label text-label-md text-light-on-surface-variant whitespace-nowrap">年级班级</span>
        <select aria-label="选择年级班级" className={selectClass} value={group} onChange={(event) => onGroup(event.target.value)}>
          {groups.map((row) => (
            <option key={row.key} value={row.key}>{row.label} ({row.student_count}人)</option>
          ))}
        </select>
      </label>
      <label className="flex items-center gap-gutter-xs">
        <span className="font-label text-label-md text-light-on-surface-variant whitespace-nowrap">发放日期/批次</span>
        <select aria-label="选择发放日期" className={selectClass} value={issuedOn} onChange={(event) => onDate(event.target.value)}>
          <option value="">全部批次</option>
          {dates.map((date) => <option key={date} value={date}>{date}</option>)}
        </select>
      </label>
      <label className="flex items-center gap-gutter-xs min-w-0">
        <span className="font-label text-label-md text-light-on-surface-variant whitespace-nowrap">测验批次</span>
        <select aria-label="按测验批次筛选" className={selectClass} value={batchId} onChange={(event) => onBatch(event.target.value)}>
          <option value="">全部测验</option>
          {batches.map((row) => <option key={row.batch_id} value={row.batch_id}>{batchLabel(row)}</option>)}
        </select>
      </label>
      <ViewSelect view={view} onView={onView} className={selectClass} />
    </div>
  );
}

function ViewSelect({ view, onView, className }) {
  return (
    <label className="flex items-center gap-gutter-xs min-w-0">
      <span className="font-label text-label-md text-light-on-surface-variant whitespace-nowrap">统计视角</span>
      <select aria-label="统计视角" className={className} value={view} onChange={(event) => onView(event.target.value)}>
        <option value="snapshot">历史当时班级</option>
        <option value="current">当前班级</option>
      </select>
    </label>
  );
}

function batchOptions(rows, batchId) {
  if (batchId && !rows.some((row) => row.batch_id === batchId)) {
    return [{ batch_id: batchId, paper_title: batchId, issued_on: "", student_count: "" }].concat(rows);
  }
  return rows;
}

function batchLabel(row) {
  return [row.paper_title, row.issued_on, row.student_count].filter((part) => part !== undefined && part !== null && part !== "").join(" ");
}

function WhiteKpi({ label, value }) {
  return (
    <div className="rounded-xl bg-light-surface-container-lowest border border-light-outline-variant p-gutter-md flex flex-col gap-gutter-xs min-w-0">
      <span className="font-label text-label-md text-light-on-surface-variant">{label}</span>
      <span className="font-headline text-headline-lg text-light-on-surface tabular-nums">{value}</span>
    </div>
  );
}

function Donut({ overview }) {
  const mastered = ring(overview.mastered_pct, 0);
  const basic = ring(overview.basic_pct, overview.mastered_pct);
  return (
    <div className="flex flex-wrap items-center justify-around gap-gutter-md py-gutter-xs">
      <div className="relative w-28 h-28 lg:w-36 lg:h-36 flex items-center justify-center shrink-0">
        <svg viewBox="0 0 120 120" className="w-full h-full -rotate-90" aria-label={"平均掌握度 " + scoreText(overview.avg_mastery)}>
          <circle cx="60" cy="60" r="46" fill="none" strokeWidth="14" className="stroke-light-surface-container-high" />
          <circle cx="60" cy="60" r="46" fill="none" strokeWidth="14" strokeDasharray={mastered.strokeDasharray} strokeDashoffset={mastered.strokeDashoffset} className="stroke-light-primary" />
          <circle cx="60" cy="60" r="46" fill="none" strokeWidth="14" strokeDasharray={basic.strokeDasharray} strokeDashoffset={basic.strokeDashoffset} className="stroke-light-secondary" />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="font-headline text-headline-md text-light-on-surface tabular-nums">{scoreText(overview.avg_mastery)}</span>
          <span className="font-label text-label-sm text-light-on-surface-variant">平均掌握度</span>
        </div>
      </div>
      <div className="flex flex-col gap-gutter-sm min-w-0">
        <Legend swatch="w-3 h-3 rounded-sm bg-light-primary shrink-0" label="已掌握 (≥85%)" value={overview.mastered_pct} hot={false} />
        <Legend swatch="w-3 h-3 rounded-sm bg-light-secondary shrink-0" label="基本掌握 (70%-85%)" value={overview.basic_pct} hot={false} />
        <Legend swatch="w-3 h-3 rounded-sm bg-light-surface-container-high shrink-0" label="待巩固 (<70%)" value={overview.weak_pct} hot />
      </div>
    </div>
  );
}

function Legend({ swatch, label, value, hot }) {
  return (
    <div className="flex items-center justify-between gap-gutter-md">
      <span className="flex items-center gap-gutter-xs font-body text-body-md text-light-on-surface">
        <span className={swatch} />
        <span>{label}</span>
      </span>
      <span className={hot ? "font-mono text-mono-md text-light-tertiary tabular-nums" : "font-mono text-mono-md text-light-on-surface tabular-nums"}>{scoreText(value)}</span>
    </div>
  );
}

function LessonBar({ row }) {
  const rate = Number(row.mastery_rate);
  const weak = row.mastery_rate !== null && row.mastery_rate !== undefined && row.mastery_rate !== "" && !Number.isNaN(rate) && rate < 70;
  const nameClass = weak ? "font-body text-body-md text-light-tertiary truncate" : "font-body text-body-md text-light-on-surface truncate";
  const fillClass = weak ? "h-full rounded-full bg-warning" : "h-full rounded-full bg-light-primary";
  const rateClass = weak ? "font-mono text-mono-sm text-right text-light-tertiary tabular-nums" : "font-mono text-mono-sm text-right tabular-nums";
  return (
    <div className="grid grid-cols-[100px_1fr_36px] lg:grid-cols-[120px_1fr_44px] items-center gap-gutter-xs lg:gap-gutter-sm">
      <span className={nameClass}>{row.lesson_title}{row.source_label ? " " + row.source_label : ""}</span>
      <div className="h-2.5 rounded-full bg-light-surface-container overflow-hidden">
        <div className={fillClass} style={{ width: Math.max(0, Math.min(100, Number(row.mastery_rate) || 0)) + "%" }} />
      </div>
      <span className={rateClass}>{scoreText(row.mastery_rate)}</span>
    </div>
  );
}

function EmptyHint({ onCompose }) {
  return (
    <div className="flex flex-col gap-gutter-sm">
      <p className="font-body text-body-md text-light-on-surface-variant">这个范围还没有已确认的作答。未确认的建议不会计入班级正确率。</p>
      <button type="button" className="self-start px-gutter-sm py-gutter-xs rounded bg-light-primary text-light-on-primary font-label text-label-md" onClick={onCompose}>去题库与组卷</button>
    </div>
  );
}

function binsOf(data) {
  const rows = (data && data.distribution) || [];
  return BINS.map((label) => {
    const found = rows.find((row) => row.label === label);
    return { label, count: found ? Number(found.count) || 0 : 0 };
  });
}

function barHeight(count, max) {
  if (!max || !count) return "0%";
  return Math.round((count / max) * 100) + "%";
}

function ring(pct, offsetPct) {
  const length = RING * (Number(pct) || 0) / 100;
  const offset = -(RING * (Number(offsetPct) || 0) / 100);
  return { strokeDasharray: length + " " + RING, strokeDashoffset: String(offset) };
}

function classAverage(summary) {
  if (Object.prototype.hasOwnProperty.call(summary, "class_avg_correct_rate")) return summary.class_avg_correct_rate;
  return summary.avg_score;
}

function namedRate(summary, key) {
  if (!Object.prototype.hasOwnProperty.call(summary, key)) return null;
  return summary[key];
}

function countText(value) {
  if (value === null || value === undefined || value === "") return "暂无有效数据";
  return String(value);
}

function scoreText(value) {
  if (value === null || value === undefined || value === "") return "暂无有效数据";
  const number = Number(value);
  if (Number.isNaN(number)) return "暂无有效数据";
  return number.toFixed(1) + "%";
}


