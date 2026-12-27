import { useEffect, useState } from "react";
import { ALL_SUBJECTS, isoToday, loadEnabledSubjects } from "./academic_subjects.js";
import { call as apiCall } from "./auth.js";
import { LessonBuilder } from "./lesson_builder.jsx";
import { SOLO } from "./lesson_builder_state.js";
import { formatMathText } from "./math_text.js";
import { studentLabel } from "./student_label.js";
import { TeachingBoardRecovery } from "./teaching_board_recovery.jsx";
import { btnOutline, btnPrimary, btnText, btnTextDanger, chipOff, chipOn, field, segOff, segOn } from "./ui_tone.js";

const VIEWS = [
  ["prep", "备课"],
  ["sessions", "上课"],
  ["plans", "教案"],
  ["courses", "小班"],
];
const card = "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md min-w-0 flex flex-col gap-gutter-sm";
const cardBox = "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md min-w-0";
const label = "font-label text-label-sm text-light-on-surface-variant";
const SCOPES = [
  ["teacher_private", "个人备课"],
  ["org_standard", "机构共享模板"],
];
const PATHS = [
  ["textbook", "教材路径"],
  ["logic", "逻辑路径"],
  ["custom", "自定义路径"],
];
const MODES = [
  ["common", "共同"],
  ["group", "按组"],
  ["individual", "个人"],
  ["personalized", "个性化"],
];
const STEP_TYPES = { note: "讲解", card: "知识卡", question: "例题", interactive: "互动" };
const KINDS = [
  ["answered", "本人实作"],
  ["observed_oral", "口头观察"],
  ["watched", "围观听讲"],
];
const VERDICTS = [
  ["", "暂不结论"],
  ["correct", "正确"],
  ["partial", "部分对"],
  ["incorrect", "不正确"],
  ["blank", "未作答"],
];
const ATTEND = [
  ["present", "到课"],
  ["late", "迟到"],
  ["absent", "缺席"],
];

export function TeachingPage({ call = apiCall, navigate = null }) {
  const [opened] = useState(openedFromLink);
  const [view, setView] = useState(opened.view);
  const [subject, setSubject] = useState(opened.subject || "math");
  const [subjects, setSubjects] = useState(ALL_SUBJECTS);
  const [plans, setPlans] = useState([]);
  const [courses, setCourses] = useState([]);
  const [students, setStudents] = useState([]);
  const [questions, setQuestions] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [courseId, setCourseId] = useState(opened.courseId);
  const [sessionId, setSessionId] = useState(opened.sessionId);
  const [preview, setPreview] = useState(null);
  const [activity, setActivity] = useState(null);
  const [fileId, setFileId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [planForm, setPlanForm] = useState(emptyPlan);
  const [planOpen, setPlanOpen] = useState(false);
  const [courseOpen, setCourseOpen] = useState(false);
  const [lessonOpen, setLessonOpen] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [lessonsOf, setLessonsOf] = useState("");
  const [courseTitle, setCourseTitle] = useState("");
  const [picked, setPicked] = useState([]);
  const [sessionTitle, setSessionTitle] = useState("");
  const [sessionDate, setSessionDate] = useState(isoToday);
  const [sourcePlan, setSourcePlan] = useState("");
  const [stepTitle, setStepTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [taught, setTaught] = useState([]);
  const [attendance, setAttendance] = useState({});
  const [attendanceReady, setAttendanceReady] = useState("");
  const [activityTitle, setActivityTitle] = useState("课堂练习");
  const [delivery, setDelivery] = useState("common");
  const [questionId, setQuestionId] = useState("");
  const [kind, setKind] = useState("answered");
  const [verdict, setVerdict] = useState("");
  const [studentId, setStudentId] = useState("");

  useEffect(() => {
    let live = true;
    loadEnabledSubjects().then((rows) => {
      if (live && rows.length) setSubjects(rows);
    });
    return () => {
      live = false;
    };
  }, []);

  /** A link that names only the lesson, for example on the way back from the classroom screen. */
  useEffect(() => {
    if (!opened.sessionId || opened.courseId) return undefined;
    let live = true;
    call("/api/practice/teaching/sessions/" + opened.sessionId)
      .then((body) => {
        if (!live) return;
        if (body.subject_id) setSubject(body.subject_id);
        setCourseId(body.course_id || SOLO);
      })
      .catch((reason) => {
        if (live) setError(reason.message || "没有找到这节课");
      });
    return () => {
      live = false;
    };
  }, [call, opened]);

  /** Attendance is per lesson. Saved rows come back first, so an untouched student keeps the saved status. */
  useEffect(() => {
    setAttendance({});
    setAttendanceReady("");
    if (!sessionId) return undefined;
    let live = true;
    call("/api/practice/teaching/sessions/" + sessionId)
      .then((body) => {
        if (!live) return;
        const rows = body && Array.isArray(body.attendance) ? body.attendance : [];
        setAttendance(Object.fromEntries(rows.map((row) => [row.student_id, { status: row.attendance_status, note: row.observation_note || "" }])));
        setAttendanceReady(sessionId);
      })
      .catch((reason) => {
        if (live) setError(reason.message || "出勤记录没有载入，请重新选择这节课");
      });
    return () => {
      live = false;
    };
  }, [call, sessionId]);

  useEffect(() => {
    let live = true;
    setError("");
    setLoaded(false);
    Promise.all([
      call("/api/practice/teaching/plans?subject_id=" + subject),
      call("/api/practice/teaching/courses?subject_id=" + subject),
      call("/api/students"),
      call("/api/catalog?subject_id=" + subject),
    ])
      .then(([planBody, courseBody, roster, catalog]) => {
        if (!live) return;
        setPlans(planBody.plans || []);
        const groups = courseBody.courses || [];
        setCourses(groups);
        setCourseId((current) => current || (groups.length === 1 ? groups[0].course_id : ""));
        setLoaded(true);
        const rows = (roster.students || []).filter((item) => !item.subject_id || item.subject_id === subject);
        setStudents(rows);
        const approved = (catalog.items || []).filter(
          (item) => item.subject_id === subject && item.question_approved && item.answer_approved && !item.retired,
        );
        setQuestions(approved);
        setQuestionId(approved[0] ? approved[0].question_version_id : "");
      })
      .catch((reason) => {
        if (live) setError(reason.message || "请求被拒绝");
      });
    return () => {
      live = false;
    };
  }, [call, subject]);

  useEffect(() => {
    if (!courseId) {
      setSessions([]);
      return undefined;
    }
    let live = true;
    call("/api/practice/teaching/sessions?course_id=" + (courseId === SOLO ? "" : courseId) + "&subject_id=" + subject)
      .then((body) => {
        if (!live) return;
        const rows = body.sessions || [];
        setSessions(rows);
        setLessonsOf(courseId);
        const today = rows.find((item) => item.scheduled_on === isoToday());
        if (opened.sessionId && rows.some((item) => item.session_id === opened.sessionId)) {
          pickSession(opened.sessionId, rows);
          opened.sessionId = "";
        } else if (today) {
          pickSession(today.session_id, rows);
        }
      })
      .catch((reason) => {
        if (live) setError(reason.message || "请求被拒绝");
      });
    return () => {
      live = false;
    };
  }, [call, courseId, subject]);

  function changeSubject(next) {
    setSubject(next);
    setCourseId("");
    setPicked([]);
    setSourcePlan("");
    setPlanForm(emptyPlan());
    setPlanOpen(false);
    setCourseOpen(false);
    setLessonOpen(false);
    pickSession("", []);
    setNotice("");
  }

  function pickSession(id, rows) {
    const next = rows.find((item) => item.session_id === id);
    setSessionId(id);
    setStepTitle((next && next.planned_steps[0] && next.planned_steps[0].title) || "");
    setSummary((next && next.summary) || "");
    setTaught((next && next.taught_step_ids) || []);
    setPreview(null);
    setActivity(null);
    setFileId("");
  }

  function patchStep(index, fields) {
    setPlanForm((current) => ({ ...current, steps: current.steps.map((step, at) => (at === index ? { ...step, ...fields } : step)) }));
  }

  function moveStep(index, by) {
    setPlanForm((current) => {
      const steps = current.steps.slice();
      const [taken] = steps.splice(index, 1);
      steps.splice(index + by, 0, taken);
      return { ...current, steps };
    });
  }

  const nameOf = (id) => studentLabel(id, students);
  const session = sessions.find((item) => item.session_id === sessionId) || null;
  const course = courses.find((item) => item.course_id === courseId) || null;

  async function savePlan(event) {
    event.preventDefault();
    setError("");
    const steps = planForm.steps.map((step, index) => ({ ...step, title: step.title.trim() || planForm.title + (index ? " " + (index + 1) : "") }));
    const payload = {
      subject_id: subject,
      title: planForm.title,
      plan_kind: planForm.source ? planForm.source.plan_kind : "template",
      textbook_node_ids: (planForm.source && planForm.source.textbook_node_ids) || [],
      point_ids: (planForm.source && planForm.source.point_ids) || [],
      method_ids: (planForm.source && planForm.source.method_ids) || [],
      scope: planForm.scope,
      path_mode: planForm.pathMode,
      steps,
      status: (planForm.source && planForm.source.status) || "active",
    };
    try {
      const path = planForm.planId
        ? "/api/practice/teaching/plans/" + planForm.planId
        : "/api/practice/teaching/plans";
      const saved = await call(path, { method: planForm.planId ? "PUT" : "POST", body: JSON.stringify(payload) });
      setPlans((current) => [saved, ...current.filter((item) => item.plan_id !== saved.plan_id)]);
      setPlanForm(emptyPlan());
      setPlanOpen(false);
      setNotice(saved.scope === "org_standard" ? "已保存机构共享模板" : "已保存个人备课");
    } catch (reason) {
      setError(reason.message || "请求被拒绝");
    }
  }

  async function saveCourse(event) {
    event.preventDefault();
    setError("");
    try {
      const saved = await call("/api/practice/teaching/courses", {
        method: "POST",
        body: JSON.stringify({ subject_id: subject, title: courseTitle, student_ids: picked, status: "active" }),
      });
      setCourses((current) => [saved, ...current]);
      setCourseId(saved.course_id);
      setCourseTitle("");
      setPicked([]);
      setCourseOpen(false);
      setNotice("已保存小班。学生的行政班不变");
    } catch (reason) {
      setError(reason.message || "请求被拒绝");
    }
  }

  async function createSession(event) {
    event.preventDefault();
    setError("");
    try {
      const saved = await call("/api/practice/teaching/sessions", {
        method: "POST",
        body: JSON.stringify({
          course_id: courseId,
          source_plan_id: sourcePlan,
          title: sessionTitle,
          scheduled_on: sessionDate,
          duration_minutes: 60,
        }),
      });
      setSessions((current) => [saved, ...current.filter((item) => item.session_id !== saved.session_id)]);
      pickSession(saved.session_id, [saved]);
      setLessonOpen(false);
      setSessionTitle("");
      setNotice("已新建这节课。改这节课不影响原教案");
    } catch (reason) {
      setError(reason.message || "请求被拒绝");
    }
  }

  async function saveSession(event) {
    event.preventDefault();
    if (!session) return;
    setError("");
    const steps = (session.planned_steps || []).map((step, index) =>
      index === 0 ? { ...step, title: stepTitle || step.title } : step,
    );
    try {
      const saved = await call("/api/practice/teaching/sessions/" + session.session_id, {
        method: "PUT",
        body: JSON.stringify({
          title: session.title,
          scheduled_on: session.scheduled_on,
          duration_minutes: session.duration_minutes,
          status: session.status,
          planned_steps: steps,
          taught_step_ids: taught,
          summary,
        }),
      });
      setSessions((current) => current.map((item) => (item.session_id === saved.session_id ? saved : item)));
      setNotice("已保存本节课。原教案模板未改");
    } catch (reason) {
      setError(reason.message || "请求被拒绝");
    }
  }

  async function loadPreview() {
    if (!session) return;
    setError("");
    try {
      const body = await call("/api/practice/teaching/sessions/" + session.session_id + "/prep-preview");
      setPreview(body);
      setNotice(body.notice || "只读预览，不记录为实际上课");
    } catch (reason) {
      setError(reason.message || "请求被拒绝");
    }
  }

  async function startPresent() {
    if (!session) return;
    setError("");
    try {
      await call("/api/practice/teaching/sessions/" + session.session_id + "/presentation/start", {
        method: "POST",
        body: "{}",
      });
      if (navigate) navigate("/teaching/sessions/" + session.session_id + "/present");
    } catch (reason) {
      setError(reason.message || "请求被拒绝");
    }
  }

  async function saveAttendance(event) {
    event.preventDefault();
    if (!session || !course) return;
    setError("");
    if (attendanceReady !== session.session_id) return;
    const items = course.student_ids.map((id) => ({
      student_id: id,
      attendance_status: (attendance[id] && attendance[id].status) || "planned",
      observation_note: (attendance[id] && attendance[id].note) || "",
    }));
    try {
      await call("/api/practice/teaching/sessions/" + session.session_id + "/attendance", {
        method: "PUT",
        body: JSON.stringify({ items }),
      });
      setNotice("已登记出勤。缺席只记缺席，不记零分");
    } catch (reason) {
      setError(reason.message || "请求被拒绝");
    }
  }

  async function startActivity(event) {
    event.preventDefault();
    if (!session) return;
    setError("");
    try {
      const saved = await call("/api/practice/teaching/sessions/" + session.session_id + "/activities", {
        method: "POST",
        body: JSON.stringify({
          title: activityTitle,
          delivery_mode: delivery,
          question_version_id: questionId,
          target_student_ids: [],
        }),
      });
      setActivity(saved);
      setStudentId((saved.target_student_ids && saved.target_student_ids[0]) || "");
      setFileId("");
      setNotice("已发起课堂练习。结果只记课堂练习，不是考试成绩");
    } catch (reason) {
      setError(reason.message || "请求被拒绝");
    }
  }

  async function saveResponse(event) {
    event.preventDefault();
    if (!activity || !studentId) return;
    if ((kind === "watched" || kind === "observed_oral") && verdict) {
      setError("围观属于听讲、口头观察暂作观察，不能充当评分证据");
      return;
    }
    if (kind === "answered" && verdict && !fileId) {
      setError("本人实作需要作答照片后才能确认结论");
      return;
    }
    setError("");
    try {
      const saved = await call(
        "/api/practice/teaching/activities/" + activity.activity_id + "/responses/" + studentId,
        {
          method: "PUT",
          body: JSON.stringify({
            participation_kind: kind,
            verdict,
            teacher_note: "",
            evidence_file_id: fileId,
          }),
        },
      );
      setNotice(saved.source === "classroom_practice" ? "已保存课堂练习记录" : "已保存");
    } catch (reason) {
      setError(reason.message || "请求被拒绝");
    }
  }

  async function onFile(event) {
    const file = event.target.files && event.target.files[0];
    if (!file || !activity) return;
    setError("");
    try {
      const bytes = await file.arrayBuffer();
      const type = file.type === "image/jpeg" ? "image/jpeg" : "image/png";
      const saved = await call("/api/practice/teaching/activities/" + activity.activity_id + "/evidence-image", {
        method: "POST",
        body: bytes,
        headers: { "Content-Type": type },
      });
      setFileId(saved.file_id || "");
      setNotice("已上传作答照片");
    } catch (reason) {
      setError(reason.message || "请求被拒绝");
    }
  }

  function markAll() {
    if (!course) return;
    setAttendance((current) => {
      const next = { ...current };
      for (const id of course.student_ids) {
        if (!next[id] || !next[id].status || next[id].status === "planned") next[id] = { note: "", ...next[id], status: "present" };
      }
      return next;
    });
  }

  function mark(id, status) {
    setAttendance((current) => {
      const now = current[id] || { note: "" };
      return { ...current, [id]: { ...now, status: now.status === status ? "planned" : status } };
    });
  }

  const showPlanForm = planOpen || Boolean(planForm.planId) || (loaded && plans.length === 0);
  const showCourseForm = courseOpen || (loaded && courses.length === 0);
  const solo = courseId === SOLO;
  const showLessonForm = Boolean(courseId) && !solo && (lessonOpen || (lessonsOf === courseId && sessions.length === 0));

  /** The builder saved something. Show it where it now lives. */
  function planKept(saved) {
    setPlans((current) => [saved, ...current.filter((item) => item.plan_id !== saved.plan_id)]);
    setView("plans");
    setNotice("已存成教案，下次上课可以直接用");
  }

  function sessionKept(saved) {
    const nextCourse = saved.course_id || SOLO;
    opened.sessionId = saved.session_id;
    if (nextCourse === courseId) {
      setSessions((current) => [saved, ...current]);
      pickSession(saved.session_id, [saved]);
      opened.sessionId = "";
    } else setCourseId(nextCourse);
    setView("sessions");
    setNotice("已排到 " + saved.scheduled_on);
  }

  const stemOf = (id) => {
    const found = questions.find((item) => item.question_version_id === id);
    return (found && formatMathText(found.stem)) || id;
  };
  const planLabel = (plan) => plan.title + (plan.scope === "org_standard" ? "（机构共享）" : "");

  return (
    <main className={"p-gutter-md lg:p-gutter-lg flex flex-col gap-gutter-md min-w-0 " + (view === "prep" ? "" : "max-w-4xl overflow-x-hidden")}>
      <header className="flex flex-wrap items-end justify-between gap-gutter-sm min-w-0">
        <div className="min-w-0">
          <h1 className="font-headline text-headline-lg">备课与课次</h1>
          <p className="font-body text-body-md text-light-on-surface-variant">选好讲什么，就能上课。课堂练习不计入考试成绩。</p>
        </div>
        {subjects.length > 1 ? (
          <select id="teaching-subject" aria-label="学科" className={field + " !w-28"} value={subject} onChange={(event) => changeSubject(event.target.value)}>
            {subjects.map((row) => <option key={row.id} value={row.id}>{row.label}</option>)}
          </select>
        ) : null}
      </header>
      <div className="flex w-full lg:w-fit p-1 rounded-lg bg-light-surface-container" role="group" aria-label="备课视图">
        {VIEWS.map(([id, text]) => (
          <button key={id} type="button" className={(view === id ? segOn : segOff) + " max-lg:flex-1"} aria-pressed={view === id} onClick={() => setView(id)}>{text}</button>
        ))}
      </div>
      {error ? <p role="alert" className="font-body text-body-md text-light-error">{error}</p> : null}
      {notice ? <p role="status" className="font-body text-body-md text-light-on-surface">{notice}</p> : null}

      {view === "prep" ? (
        <LessonBuilder key={subject} call={call} subject={subject} courses={courses} students={students} questions={questions} navigate={navigate} onPlan={planKept} onSession={sessionKept} />
      ) : null}

      {view === "plans" ? (
        <>
          {plans.length ? (
            <section className={card} aria-label="教案列表">
              <div className="flex items-center justify-between gap-gutter-sm">
                <h2 className="font-title text-title-md">教案（{plans.length}）</h2>
                <button type="button" className={btnText} onClick={() => { setPlanForm(emptyPlan()); setPlanOpen(true); }}>新建教案</button>
              </div>
              <ul className="list-none m-0 p-0 flex flex-col divide-y divide-light-outline-variant">
                {plans.map((plan) => (
                  <li key={plan.plan_id} className="min-w-0">
                    <button
                      type="button"
                      className={"w-full min-h-12 flex items-center justify-between gap-gutter-sm text-left " + (planForm.planId === plan.plan_id ? "text-light-primary" : "hover:text-light-primary")}
                      onClick={() => {
                        setPlanForm({
                          planId: plan.plan_id,
                          title: plan.title,
                          scope: plan.scope,
                          pathMode: plan.path_mode,
                          source: plan,
                          steps: plan.steps && plan.steps.length ? plan.steps.map((step) => ({ ...step })) : [emptyStep()],
                        });
                      }}
                    >
                      <span className="min-w-0 truncate">{plan.title}</span>
                      <span className={label + " shrink-0"}>{plan.scope === "org_standard" ? "机构共享" : "个人备课"} · {(plan.steps || []).length} 步</span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
          {showPlanForm ? (
            <form className={card} onSubmit={savePlan} aria-label="编辑教案">
              <h2 className="font-title text-title-md">{planForm.planId ? "修改教案" : "新建教案"}</h2>
              <label className={label}>标题<input id="plan-title" className={field} placeholder="例如：有理数的加减法 第一课时" value={planForm.title} onChange={(event) => setPlanForm({ ...planForm, title: event.target.value })} /></label>
              {planForm.steps.map((step, index) => {
                const tail = index ? "-" + index : "";
                return (
                  <fieldset key={index} className="border-t border-light-outline-variant pt-gutter-sm flex flex-col gap-gutter-sm min-w-0">
                    <legend className="sr-only">第 {index + 1} 步</legend>
                    <div className="flex flex-wrap items-center justify-between gap-gutter-xs">
                      <span className={label}>第 {index + 1} 步 · {STEP_TYPES[step.step_type] || step.step_type}</span>
                      {planForm.steps.length > 1 ? (
                        <span className="flex flex-wrap">
                          <button type="button" className={btnText} disabled={index === 0} onClick={() => moveStep(index, -1)}>上移</button>
                          <button type="button" className={btnText} disabled={index === planForm.steps.length - 1} onClick={() => moveStep(index, 1)}>下移</button>
                          <button type="button" className={btnTextDanger} onClick={() => setPlanForm((current) => ({ ...current, steps: current.steps.filter((_, at) => at !== index) }))}>删除这一步</button>
                        </span>
                      ) : null}
                    </div>
                    <input id={"plan-step" + tail} aria-label={"第 " + (index + 1) + " 步标题"} placeholder="这一步讲什么" className={field} value={step.title} onChange={(event) => patchStep(index, { title: event.target.value })} />
                    <label className={label}>投到大屏上的内容<textarea id={"plan-public" + tail} className={field} value={step.public_body} onChange={(event) => patchStep(index, { public_body: event.target.value })} /></label>
                    <label className={label}>只有老师能看到的备注<textarea id={"plan-note" + tail} className={field} value={step.teacher_note} onChange={(event) => patchStep(index, { teacher_note: event.target.value })} /></label>
                  </fieldset>
                );
              })}
              <button type="button" className={btnText + " self-start"} disabled={planForm.steps.length >= 30} onClick={() => setPlanForm((current) => ({ ...current, steps: [...current.steps, emptyStep()] }))}>添加一步</button>
              <details>
                <summary className="cursor-pointer font-label text-label-lg text-light-primary">谁能用、按什么顺序讲</summary>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm pt-gutter-sm">
                  <label className={label}>
                    范围
                    <select id="plan-scope" className={field} value={planForm.scope} onChange={(event) => setPlanForm({ ...planForm, scope: event.target.value })}>
                      {SCOPES.map(([id, text]) => <option key={id} value={id}>{text}</option>)}
                    </select>
                  </label>
                  <label className={label}>
                    路径
                    <select id="plan-path" className={field} value={planForm.pathMode} onChange={(event) => setPlanForm({ ...planForm, pathMode: event.target.value })}>
                      {PATHS.map(([id, text]) => <option key={id} value={id}>{text}</option>)}
                    </select>
                  </label>
                </div>
              </details>
              <div className="flex flex-wrap gap-gutter-sm">
                <button type="submit" className={btnPrimary}>保存教案</button>
                {plans.length ? <button type="button" className={btnOutline} onClick={() => { setPlanForm(emptyPlan()); setPlanOpen(false); }}>{planForm.planId ? "放弃修改" : "取消"}</button> : null}
              </div>
            </form>
          ) : null}
        </>
      ) : null}

      {view === "courses" ? (
        <>
          {courses.length ? (
            <section className={card} aria-label="小班列表">
              <div className="flex items-center justify-between gap-gutter-sm">
                <h2 className="font-title text-title-md">小班（{courses.length}）</h2>
                <button type="button" className={btnText} onClick={() => setCourseOpen((open) => !open)}>{courseOpen ? "收起" : "新建小班"}</button>
              </div>
              <ul className="list-none m-0 p-0 flex flex-col divide-y divide-light-outline-variant">
                {courses.map((item) => (
                  <li key={item.course_id} className="flex items-center justify-between gap-gutter-sm py-gutter-xs min-w-0">
                    <span className="min-w-0">
                      <span className="block truncate font-title text-title-md">{item.title}</span>
                      <span className={"block truncate " + label}>{(item.student_ids || []).length} 人{(item.student_ids || []).length ? "：" + item.student_ids.map(nameOf).join("、") : ""}</span>
                    </span>
                    <button type="button" className={btnText + " shrink-0"} onClick={() => { setCourseId(item.course_id); pickSession("", []); setView("sessions"); }}>去上课</button>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
          {showCourseForm ? (
            <form className={card} onSubmit={saveCourse} aria-label="新建小班">
              <h2 className="font-title text-title-md">新建小班</h2>
              <p className="font-body text-body-md text-light-on-surface-variant">小班是一起上课的一组学生，不改变行政班。</p>
              <label className={label}>名称<input id="course-title" className={field} placeholder="例如：周三晚班" value={courseTitle} onChange={(event) => setCourseTitle(event.target.value)} /></label>
              <fieldset className="flex flex-col min-w-0 rounded border border-light-outline-variant divide-y divide-light-outline-variant max-h-72 overflow-y-auto">
                <legend className="sr-only">学生</legend>
                {students.map((student) => (
                  <label key={student.student_id} className="flex items-center gap-gutter-sm min-h-11 px-gutter-sm font-body text-body-md min-w-0">
                    <input
                      type="checkbox"
                      name="course-student"
                      value={student.student_id}
                      checked={picked.includes(student.student_id)}
                      onChange={() => setPicked((current) => current.includes(student.student_id)
                        ? current.filter((id) => id !== student.student_id)
                        : [...current, student.student_id])}
                    />
                    <span className="min-w-0 truncate">{student.name}</span>
                    <span className={label}>{student.class_name || "未填行政班"}</span>
                  </label>
                ))}
                {students.length ? null : <p className="note p-gutter-sm">这个学科还没有授权给您的学生。</p>}
              </fieldset>
              <button type="submit" className={btnPrimary + " self-start"} disabled={!courseTitle.trim() || picked.length === 0}>保存小班{picked.length ? "（" + picked.length + " 人）" : ""}</button>
            </form>
          ) : null}
        </>
      ) : null}

      {view === "sessions" ? (
        <section className="flex flex-col gap-gutter-md min-w-0">
          {loaded && courses.length === 0 ? (
            <div className={card + " items-start"}>
              <h2 className="font-title text-title-md">先建一个小班</h2>
              <p className="font-body text-body-md text-light-on-surface-variant">点名、课堂练习和看薄弱点要用到小班。只想讲课，可以在「备课」里选好内容直接开讲。</p>
              <button type="button" className={btnPrimary} onClick={() => setView("courses")}>新建小班</button>
            </div>
          ) : null}
          {loaded ? (
            <div className="grid grid-cols-1 md:grid-cols-[1fr_1fr_auto] gap-gutter-sm items-end min-w-0">
              <label className={label + " min-w-0"}>
                小班
                <select id="session-course" className={field} value={courseId} onChange={(event) => { setCourseId(event.target.value); pickSession("", []); setLessonOpen(false); }}>
                  <option value="">选择小班</option>
                  <option value={SOLO}>不带小班的课</option>
                  {courses.map((item) => <option key={item.course_id} value={item.course_id}>{item.title}</option>)}
                </select>
              </label>
              {sessions.length ? (
                <label className={label + " min-w-0"}>
                  这节课
                  <select id="session-pick" className={field} value={sessionId} onChange={(event) => { pickSession(event.target.value, sessions); setLessonOpen(false); }}>
                    <option value="">选择课次</option>
                    {sessions.map((item) => <option key={item.session_id} value={item.session_id}>{[item.scheduled_on, item.title].filter(Boolean).join(" · ")}</option>)}
                  </select>
                </label>
              ) : null}
              {sessions.length && !solo ? <button type="button" className={btnText} onClick={() => setLessonOpen((open) => !open)}>{lessonOpen ? "收起" : "新建课次"}</button> : null}
            </div>
          ) : null}
          {showLessonForm ? (
            <form className={card} onSubmit={createSession} aria-label="新建课次">
              <h2 className="font-title text-title-md">新建课次</h2>
              <label className={label}>标题<input id="session-title" className={field} placeholder="例如：第 3 节 绝对值" value={sessionTitle} onChange={(event) => setSessionTitle(event.target.value)} /></label>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
                <label className={label}>日期<input id="session-date" type="date" className={field} value={sessionDate} onChange={(event) => setSessionDate(event.target.value)} /></label>
                <label className={label}>
                  用哪份教案
                  <select id="session-plan" className={field} value={sourcePlan} onChange={(event) => setSourcePlan(event.target.value)}>
                    <option value="">不用教案</option>
                    {plans.map((plan) => <option key={plan.plan_id} value={plan.plan_id}>{planLabel(plan)}</option>)}
                  </select>
                </label>
              </div>
              <button type="submit" className={btnPrimary + " self-start"}>新建课次</button>
            </form>
          ) : null}
          {session ? (
            <>
              <div className={card}>
                <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
                  <div className="min-w-0">
                    <h2 className="font-title text-title-lg break-words">{session.title || "未命名课次"}</h2>
                    <p className={label}>{[session.scheduled_on, course && course.title, course && course.student_ids.length + " 人"].filter(Boolean).join(" · ")}</p>
                  </div>
                  <div className="flex flex-wrap items-center gap-gutter-xs">
                    {solo ? null : <button type="button" className={btnText} onClick={loadPreview}>看学生薄弱点</button>}
                    <button type="button" id="start-present" className={btnPrimary} onClick={startPresent}>开始课堂演示</button>
                  </div>
                </div>
                {preview ? (
                  <div id="preview-panel" className="rounded bg-light-surface-container-low p-gutter-md flex flex-col gap-gutter-xs">
                    <p id="preview-notice" className={label}>{preview.notice || "只读预览，不记录为实际上课"}</p>
                    {preview.pending_recheck_count ? <p>还有 {preview.pending_recheck_count} 道题待复核</p> : null}
                    {(preview.common_mistakes || []).length ? (
                      <ul className="list-none m-0 p-0">
                        {preview.common_mistakes.map((item) => <li key={item.question_version_id}>{item.student_count} 人错过：{stemOf(item.question_version_id)}</li>)}
                      </ul>
                    ) : <p>这个小班还没有共同的错题。</p>}
                  </div>
                ) : null}
              </div>
              {course && course.student_ids.length ? (
                <form className={card} onSubmit={saveAttendance} aria-label="出勤">
                  <div className="flex items-center justify-between gap-gutter-sm">
                    <h2 className="font-title text-title-md">出勤</h2>
                    <button type="button" className={btnText} disabled={attendanceReady !== sessionId} onClick={markAll}>全部到课</button>
                  </div>
                  <ul className="list-none m-0 p-0 flex flex-col divide-y divide-light-outline-variant">
                    {course.student_ids.map((id) => {
                      const now = (attendance[id] && attendance[id].status) || "planned";
                      return (
                        <li key={id} className="flex items-center justify-between gap-gutter-sm py-gutter-xs min-w-0">
                          <span className="min-w-0 truncate">{nameOf(id)}</span>
                          <span className="flex gap-1 shrink-0" role="group" aria-label={nameOf(id) + " 出勤"} data-attend={id} data-status={now}>
                            {ATTEND.map(([value, text]) => (
                              <button key={value} type="button" data-value={value} aria-pressed={now === value} disabled={attendanceReady !== sessionId} className={(now === value ? chipOn : chipOff) + " max-lg:!px-gutter-sm"} onClick={() => mark(id, value)}>{text}</button>
                            ))}
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                  <button type="submit" className={btnOutline + " self-start"} disabled={attendanceReady !== sessionId}>保存出勤</button>
                </form>
              ) : null}
              {solo ? null : <details className={cardBox} open={Boolean(activity) || undefined}>
                <summary className="cursor-pointer font-title text-title-md">课堂练习</summary>
                <form className="flex flex-col gap-gutter-sm pt-gutter-sm" onSubmit={startActivity}>
                  {questions.length ? (
                    <label className={label}>
                      练哪道题
                      <select id="activity-question" className={field} value={questionId} onChange={(event) => setQuestionId(event.target.value)}>
                        {questions.map((item) => <option key={item.question_version_id} value={item.question_version_id}>{formatMathText(item.stem)}</option>)}
                      </select>
                    </label>
                  ) : <p className="note">题库里还没有核准的题。先去题库核验几道。</p>}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
                    <label className={label}>标题<input id="activity-title" className={field} value={activityTitle} onChange={(event) => setActivityTitle(event.target.value)} /></label>
                    <label className={label}>
                      怎么练
                      <select id="activity-mode" className={field} value={delivery} onChange={(event) => setDelivery(event.target.value)}>
                        {MODES.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
                      </select>
                    </label>
                  </div>
                  <button type="submit" className={btnOutline + " self-start"} disabled={!questionId}>发起课堂练习</button>
                </form>
                {activity ? (
                  <form className="flex flex-col gap-gutter-sm pt-gutter-md" onSubmit={saveResponse}>
                    <h3 className="font-title text-title-md">登记每名学生的表现</h3>
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-gutter-sm">
                      <label className={label}>
                        学生
                        <select id="response-student" className={field} value={studentId} onChange={(event) => { setStudentId(event.target.value); setFileId(""); setVerdict(""); }}>
                          {activity.target_student_ids.map((id) => <option key={id} value={id}>{nameOf(id)}</option>)}
                        </select>
                      </label>
                      <label className={label}>
                        参与方式
                        <select id="response-kind" className={field} value={kind} onChange={(event) => setKind(event.target.value)}>
                          {KINDS.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
                        </select>
                      </label>
                      <label className={label}>
                        结论
                        <select id="response-verdict" className={field} value={verdict} onChange={(event) => setVerdict(event.target.value)}>
                          {VERDICTS.map(([value, text]) => <option key={value || "none"} value={value}>{text}</option>)}
                        </select>
                      </label>
                    </div>
                    <label className={label}>作答照片{fileId ? "（已上传）" : ""}<input id="evidence-file" className="block" type="file" accept="image/png,image/jpeg" onChange={onFile} /></label>
                    <button type="submit" className={btnOutline + " self-start"}>保存课堂记录</button>
                  </form>
                ) : null}
              </details>}
              <details className={cardBox}>
                <summary className="cursor-pointer font-title text-title-md">课后记录</summary>
                <form className="flex flex-col gap-gutter-sm pt-gutter-sm" onSubmit={saveSession}>
                  {(session.planned_steps || []).length ? (
                    <>
                      <label className={label}>第一步标题（只改这节课，不改教案）<input id="session-step" className={field} value={stepTitle} onChange={(event) => setStepTitle(event.target.value)} /></label>
                      <p className={label}>勾选讲完的步骤</p>
                      {session.planned_steps.map((step) => (
                        <label key={step.step_id} className="inline-flex items-center gap-gutter-sm min-h-11 font-body text-body-md">
                          <input
                            type="checkbox"
                            checked={taught.includes(step.step_id)}
                            onChange={() => setTaught((current) => current.includes(step.step_id)
                              ? current.filter((id) => id !== step.step_id)
                              : [...current, step.step_id])}
                          />
                          {step.title}
                        </label>
                      ))}
                    </>
                  ) : null}
                  <label className={label}>课后总结<textarea id="session-summary" className={field} value={summary} onChange={(event) => setSummary(event.target.value)} /></label>
                  <button type="submit" className={btnOutline + " self-start"}>保存课后记录</button>
                </form>
              </details>
              <TeachingBoardRecovery sessionId={session.session_id} call={call} />
            </>
          ) : null}
        </section>
      ) : null}
    </main>
  );
}

function emptyPlan() {
  return { planId: "", title: "", scope: "teacher_private", pathMode: "textbook", source: null, steps: [emptyStep()] };
}

function emptyStep() {
  return { step_id: "", step_type: "note", title: "", public_body: "", teacher_note: "", reveal_answer: false };
}

/** The today page links straight to one lesson. */
function openedFromLink() {
  const query = new URLSearchParams(typeof window === "undefined" ? "" : window.location.search);
  const sessionId = query.get("session") || "";
  const view = VIEWS.some(([id]) => id === query.get("view")) ? query.get("view") : "";
  return { sessionId, courseId: query.get("course") || "", subject: query.get("subject") || "", view: view || (sessionId ? "sessions" : "prep") };
}
