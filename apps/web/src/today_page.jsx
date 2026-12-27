/** What the teacher still has to do today. Every number comes from an existing list. Nothing is stored here. */

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { isoToday, subjectLabel } from "./academic_subjects.js";
import { call as apiCall, getSession } from "./auth.js";
import { reasonText } from "./error_text.js";
import { TeacherFirstRun } from "./first_run.jsx";
import { Icon } from "./icons.jsx";
import { LoadingNote } from "./page_states.jsx";
import { studentLabel } from "./student_label.js";
import { btnOutline, btnPrimary, card } from "./ui_tone.js";

const SHOWN = 5;

const SOURCES = {
  grade: "/api/practice/papers?limit=" + SHOWN + "&intake_filter=to_grade",
  missing: "/api/practice/papers?limit=" + SHOWN + "&intake_filter=missing",
  mistakes: "/api/practice/mistakes?limit=1",
  students: "/api/students",
};

const LESSON_STATUS = { planned: "待上课", in_progress: "上课中", completed: "已结束", cancelled: "已取消" };

export function TodayPage({ call = apiCall, today = isoToday() }) {
  const [parts, setParts] = useState({});
  const [tick, setTick] = useState(0);
  const [guided, setGuided] = useState(false);

  useEffect(() => {
    let live = true;
    setParts({});
    const paths = { ...SOURCES, lessons: "/api/practice/teaching/agenda?from=" + today + "&to=" + today };
    for (const [key, path] of Object.entries(paths)) {
      call(path).then(
        (body) => live && setParts((current) => ({ ...current, [key]: { body: body || {} } })),
        (reason) => live && setParts((current) => ({ ...current, [key]: { error: reasonText(reason) } })),
      );
    }
    return () => {
      live = false;
    };
  }, [call, today, tick]);

  const students = rowsOf(parts.students, "students");
  const badges = (parts.grade && parts.grade.body && parts.grade.body.nav_badges) || (parts.missing && parts.missing.body && parts.missing.body.nav_badges) || null;
  const summary = (parts.mistakes && parts.mistakes.body && parts.mistakes.body.summary) || null;
  const follow = summary ? ["pending_correction", "pending_verification", "reopened"].reduce((sum, key) => sum + (Number(summary[key]) || 0), 0) : null;
  const session = getSession();
  const failed = ["grade", "missing", "mistakes", "lessons"].some((key) => parts[key] && parts[key].error);

  return (
    <main className="p-gutter-md lg:p-gutter-lg flex flex-col gap-gutter-lg min-w-0 max-w-6xl">
      <header className="flex flex-wrap items-end justify-between gap-gutter-sm">
        <div>
          <h1 className="font-headline text-headline-lg">今日待办</h1>
          <p className="font-body text-body-md text-light-on-surface-variant">
            {today}{session && session.display_name ? " · " + session.display_name : ""}
          </p>
        </div>
        <Link className={guided ? btnOutline : btnPrimary} to="/"><Icon name="plus" />组一份新卷</Link>
      </header>
      <TeacherFirstRun call={call} version={tick} onStep={setGuided} admin={Boolean(session && session.role === "admin")} />
      {failed ? <button type="button" className={btnOutline + " self-start"} onClick={() => setTick((value) => value + 1)}><Icon name="refresh" />重新载入</button> : null}
      <ul className="grid grid-cols-2 lg:grid-cols-4 gap-gutter-sm list-none p-0 m-0" aria-label="待办数量">
        <Tile to="/grading" icon="grade" title="待批改" value={badges ? badges.grading_ready_papers : null} hint="已收到照片，还有题没确认" />
        <Tile to="/intake" icon="inbox" title="待收卷" value={badges ? badges.intake_missing_papers : null} hint="已发放，照片还没收齐" />
        <Tile to="/grading" icon="alert" title="待复核" value={badges ? badges.recheck_papers : null} hint="换过照片，原结论要再看" />
        <Tile to="/mistakes" icon="restore" title="错题跟进" value={follow} hint="等订正、验证或复评" />
      </ul>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-gutter-md">
        <Section title="先批这些" more="/grading" part={parts.grade} rows={rowsOf(parts.grade, "papers")} empty="没有等着批改的卷。">
          {(paper) => (
            <Row
              key={paper.paper_id}
              to={"/papers/" + paper.paper_id + "/grade"}
              title={studentLabel(paper.student_id, students, paper.printed_external_id)}
              detail={(paper.paper_title || "纸卷") + " · 已确认 " + (paper.confirmed_items || 0) + " / " + (paper.total_items || 0) + " 题"}
              action="去批改"
            />
          )}
        </Section>
        <Section title="还差照片" more="/intake" part={parts.missing} rows={rowsOf(parts.missing, "papers")} empty="已发放的卷都收齐了。">
          {(paper) => (
            <Row
              key={paper.paper_id}
              to="/intake"
              title={studentLabel(paper.student_id, students, paper.printed_external_id)}
              detail={(paper.paper_title || "纸卷") + " · 缺第 " + (paper.missing_page_nos || []).join("、") + " 页"}
              action="去收卷"
            />
          )}
        </Section>
        <Section title="今天的课" more="/teaching" part={parts.lessons} rows={rowsOf(parts.lessons, "sessions")} empty="今天没有排课次。">
          {(lesson) => (
            <Row
              key={lesson.session_id}
              to={"/teaching?session=" + lesson.session_id + "&course=" + lesson.course_id + "&subject=" + lesson.subject_id}
              title={lesson.title}
              detail={[lesson.course_title, subjectLabel(lesson.subject_id), lesson.student_count + " 人", LESSON_STATUS[lesson.status]].filter(Boolean).join(" · ")}
              action="打开课次"
            />
          )}
        </Section>
        <section className={card}>
          <h2 className="font-title text-title-lg">一份卷的流程</h2>
          <ol className="flex flex-col gap-gutter-sm list-none p-0 m-0 font-body text-body-md">
            <Step to="/" text="组卷并打印" note="勾选已核验的题，按学生生成纸卷" />
            <Step to="/intake" text="拍照收卷" note="扫二维码自动归到学生和页" />
            <Step to="/grading" text="确认批改" note="AI 只给建议，老师确认后才算数" />
            <Step to="/mistakes" text="跟进错题" note="发订正卷，再用新题验证" />
            <Step to="/reports" text="看学习报告" note="汇总已确认的成绩" />
          </ol>
        </section>
      </div>
    </main>
  );
}

function rowsOf(part, key) {
  return part && part.body && Array.isArray(part.body[key]) ? part.body[key] : [];
}

function Tile({ to, icon, title, value, hint }) {
  const known = typeof value === "number";
  return (
    <li>
      <Link to={to} className="h-full bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-xs hover:bg-light-surface-container">
        <span className="inline-flex items-center gap-gutter-xs font-label text-label-lg text-light-on-surface-variant"><Icon name={icon} />{title}</span>
        <strong className={"font-headline text-headline-lg tabular-nums " + (known && value > 0 ? "text-light-primary" : "text-light-on-surface")}>{known ? value : "—"}</strong>
        <span className="font-body text-body-sm text-light-on-surface-variant">{hint}</span>
      </Link>
    </li>
  );
}

function Section({ title, more, part, rows, empty, children }) {
  return (
    <section className={card}>
      <div className="flex items-center justify-between gap-gutter-sm">
        <h2 className="font-title text-title-lg">{title}</h2>
        <Link className="inline-flex items-center min-h-11 font-label text-label-md text-light-primary" to={more}>查看全部</Link>
      </div>
      {!part ? <LoadingNote /> : null}
      {part && part.error ? <p role="alert" className="font-body text-body-md text-light-error">{part.error}</p> : null}
      {part && part.body && !rows.length ? <p className="font-body text-body-md text-light-on-surface-variant">{empty}</p> : null}
      {rows.length ? <ul className="flex flex-col divide-y divide-light-outline-variant list-none p-0 m-0">{rows.map(children)}</ul> : null}
    </section>
  );
}

function Row({ to, title, detail, action }) {
  return (
    <li>
      <Link to={to} className="flex items-center justify-between gap-gutter-sm min-h-14 py-gutter-xs">
        <span className="min-w-0">
          <span className="block font-title text-title-md truncate">{title}</span>
          <span className="block font-body text-body-sm text-light-on-surface-variant truncate">{detail}</span>
        </span>
        <span className="shrink-0 font-label text-label-md text-light-primary">{action}</span>
      </Link>
    </li>
  );
}

function Step({ to, text, note }) {
  return (
    <li className="flex flex-wrap items-baseline gap-x-gutter-sm">
      <Link className="font-title text-title-md text-light-primary" to={to}>{text}</Link>
      <span className="text-light-on-surface-variant">{note}</span>
    </li>
  );
}
