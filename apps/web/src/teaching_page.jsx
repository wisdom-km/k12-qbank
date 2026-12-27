import { useEffect, useState } from "react";
import { ALL_SUBJECTS, isoToday, loadEnabledSubjects } from "./academic_subjects.js";
import { call as apiCall } from "./auth.js";
import { formatMathText } from "./math_text.js";
import { studentLabel } from "./student_label.js";
import { TeachingBoardRecovery } from "./teaching_board_recovery.jsx";
import { btnOutline, btnPrimary, field } from "./ui_tone.js";

const VIEWS = [
  ["plans", "教案模板"],
  ["courses", "课程小班"],
  ["sessions", "课次与课堂练习"],
];
const card = "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md min-w-0 flex flex-col gap-gutter-sm";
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
  ["planned", "计划"],
  ["present", "实到"],
  ["absent", "缺席"],
  ["late", "迟到"],
];

export function TeachingPage({ call = apiCall, navigate = null }) {
  const [opened] = useState(openedFromLink);
  const [view, setView] = useState(opened.sessionId ? "sessions" : "plans");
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
    Promise.all([
      call("/api/practice/teaching/plans?subject_id=" + subject),
      call("/api/practice/teaching/courses?subject_id=" + subject),
      call("/api/students"),
      call("/api/catalog?subject_id=" + subject),
    ])
      .then(([planBody, courseBody, roster, catalog]) => {
        if (!live) return;
        setPlans(planBody.plans || []);
        setCourses(courseBody.courses || []);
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
    call("/api/practice/teaching/sessions?course_id=" + courseId + "&subject_id=" + subject)
      .then((body) => {
        if (!live) return;
        const rows = body.sessions || [];
        setSessions(rows);
        if (opened.sessionId && rows.some((item) => item.session_id === opened.sessionId)) {
          pickSession(opened.sessionId, rows);
          opened.sessionId = "";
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
      setNotice("已保存课程小班。临时小班不改变行政班");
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
      setNotice("已创建课次。调整本节课不影响原模板");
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

  return (
    <main className="p-gutter-md md:p-gutter-lg flex flex-col gap-gutter-md max-w-3xl min-w-0 overflow-x-hidden">
      <header className="min-w-0">
        <h1 className="font-title text-title-lg text-light-on-surface">备课与课次</h1>
        <p className="font-body text-body-md text-light-on-surface-variant">教案、临时小班和课次分开保存。课堂练习不是考试成绩。</p>
      </header>
      <div className="flex flex-wrap gap-gutter-xs">
        {VIEWS.map(([id, text]) => (
          <button key={id} type="button" className={view === id ? btnPrimary : btnOutline} onClick={() => setView(id)}>
            {text}
          </button>
        ))}
      </div>
      <label className={label}>
        学科
        <select id="teaching-subject" className={field} value={subject} onChange={(event) => changeSubject(event.target.value)}>
          {subjects.map((row) => <option key={row.id} value={row.id}>{row.label}</option>)}
        </select>
      </label>
      {error ? <p role="alert" className="font-body text-body-md text-light-error">{error}</p> : null}
      {notice ? <p className="font-body text-body-md text-light-on-surface">{notice}</p> : null}
      {view === "plans" ? (
        <section className={card}>
          <h2 className="font-title text-title-md">教案模板</h2>
          <form className="flex flex-col gap-gutter-sm" onSubmit={savePlan}>
            <label className={label}>标题<input id="plan-title" className={field} value={planForm.title} onChange={(event) => setPlanForm({ ...planForm, title: event.target.value })} /></label>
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
            {planForm.steps.map((step, index) => {
              const tail = index ? "-" + index : "";
              return (
                <fieldset key={index} className="border border-light-outline-variant rounded-md p-gutter-sm flex flex-col gap-gutter-sm min-w-0">
                  <legend className={label}>第 {index + 1} 步 · {STEP_TYPES[step.step_type] || step.step_type}</legend>
                  <label className={label}>步骤标题<input id={"plan-step" + tail} className={field} value={step.title} onChange={(event) => patchStep(index, { title: event.target.value })} /></label>
                  <label className={label}>公开展示<textarea id={"plan-public" + tail} className={field} value={step.public_body} onChange={(event) => patchStep(index, { public_body: event.target.value })} /></label>
                  <label className={label}>教师私评<textarea id={"plan-note" + tail} className={field} value={step.teacher_note} onChange={(event) => patchStep(index, { teacher_note: event.target.value })} /></label>
                  {planForm.steps.length > 1 ? (
                    <div className="flex flex-wrap gap-gutter-xs">
                      <button type="button" className={btnOutline} disabled={index === 0} onClick={() => moveStep(index, -1)}>上移</button>
                      <button type="button" className={btnOutline} disabled={index === planForm.steps.length - 1} onClick={() => moveStep(index, 1)}>下移</button>
                      <button type="button" className={btnOutline} onClick={() => setPlanForm((current) => ({ ...current, steps: current.steps.filter((_, at) => at !== index) }))}>删除这一步</button>
                    </div>
                  ) : null}
                </fieldset>
              );
            })}
            <button type="button" className={btnOutline} disabled={planForm.steps.length >= 30} onClick={() => setPlanForm((current) => ({ ...current, steps: [...current.steps, emptyStep()] }))}>添加一步</button>
            <button type="submit" className={btnPrimary}>保存教案</button>
            {planForm.planId ? <button type="button" className={btnOutline} onClick={() => setPlanForm(emptyPlan())}>放弃修改，新建教案</button> : null}
          </form>
          <ul className="flex flex-col gap-gutter-xs">
            {plans.map((plan) => (
              <li key={plan.plan_id} className="min-w-0">
                <button
                  type="button"
                  className={btnOutline}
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
                  {plan.scope === "org_standard" ? "机构共享模板" : "个人备课"} · {plan.title}
                </button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {view === "courses" ? (
        <section className={card}>
          <h2 className="font-title text-title-md">课程小班</h2>
          <p className="font-body text-body-md">临时小班不改变行政班</p>
          <form className="flex flex-col gap-gutter-sm" onSubmit={saveCourse}>
            <label className={label}>课程标题<input id="course-title" className={field} value={courseTitle} onChange={(event) => setCourseTitle(event.target.value)} /></label>
            <fieldset className="flex flex-col gap-gutter-xs min-w-0">
              <legend className={label}>有权学生</legend>
              {students.map((student) => (
                <label key={student.student_id} className="font-body text-body-md min-w-0">
                  <input
                    type="checkbox"
                    name="course-student"
                    value={student.student_id}
                    checked={picked.includes(student.student_id)}
                    onChange={() => setPicked((current) => current.includes(student.student_id)
                      ? current.filter((id) => id !== student.student_id)
                      : [...current, student.student_id])}
                  />
                  {" "}{student.name} · 行政班 {student.class_name || "未填"}
                </label>
              ))}
            </fieldset>
            <button type="submit" className={btnPrimary}>保存小班</button>
          </form>
          <ul className="flex flex-col gap-gutter-xs">
            {courses.map((item) => (
              <li key={item.course_id}>
                <button type="button" className={item.course_id === courseId ? btnPrimary : btnOutline} onClick={() => { setCourseId(item.course_id); pickSession("", []); }}>
                  {item.title}
                </button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {view === "sessions" ? (
        <section className="flex flex-col gap-gutter-md min-w-0">
          <form className={card} onSubmit={createSession}>
            <h2 className="font-title text-title-md">从教案创建课次</h2>
            <p className="font-body text-body-md">调整本节课不影响原模板</p>
            <label className={label}>
              小班
              <select id="session-course" className={field} value={courseId} onChange={(event) => { setCourseId(event.target.value); pickSession("", []); }}>
                <option value="">选择小班</option>
                {courses.map((item) => <option key={item.course_id} value={item.course_id}>{item.title}</option>)}
              </select>
            </label>
            <label className={label}>
              教案
              <select id="session-plan" className={field} value={sourcePlan} onChange={(event) => setSourcePlan(event.target.value)}>
                <option value="">不从教案复制</option>
                {plans.map((plan) => (
                  <option key={plan.plan_id} value={plan.plan_id}>
                    {(plan.scope === "org_standard" ? "机构共享模板" : "个人备课") + " · " + plan.title}
                  </option>
                ))}
              </select>
            </label>
            <label className={label}>课次标题<input id="session-title" className={field} value={sessionTitle} onChange={(event) => setSessionTitle(event.target.value)} /></label>
            <label className={label}>日期<input id="session-date" type="date" className={field} value={sessionDate} onChange={(event) => setSessionDate(event.target.value)} /></label>
            <button type="submit" className={btnPrimary}>从教案创建课次</button>
          </form>
          {sessions.length ? (
            <label className={label}>
              已有课次
              <select id="session-pick" className={field} value={sessionId} onChange={(event) => pickSession(event.target.value, sessions)}>
                <option value="">选择课次</option>
                {sessions.map((item) => <option key={item.session_id} value={item.session_id}>{[item.scheduled_on, item.title].filter(Boolean).join(" · ")}</option>)}
              </select>
            </label>
          ) : null}
          {session ? (
            <>
              <form className={card} onSubmit={saveSession}>
                <h2 className="font-title text-title-md">本节课步骤</h2>
                <p className="font-body text-body-md">调整本节课不影响原模板</p>
                <label className={label}>步骤标题<input id="session-step" className={field} value={stepTitle} onChange={(event) => setStepTitle(event.target.value)} /></label>
                {(session.planned_steps || []).map((step) => (
                  <label key={step.step_id} className="font-body text-body-md">
                    <input
                      type="checkbox"
                      checked={taught.includes(step.step_id)}
                      onChange={() => setTaught((current) => current.includes(step.step_id)
                        ? current.filter((id) => id !== step.step_id)
                        : [...current, step.step_id])}
                    />
                    {" "}已讲 {step.title}
                  </label>
                ))}
                <label className={label}>课后总结<textarea id="session-summary" className={field} value={summary} onChange={(event) => setSummary(event.target.value)} /></label>
                <button type="submit" className={btnPrimary}>保存本节课</button>
                <button type="button" className={btnOutline} onClick={loadPreview}>备课私有预览</button>
                <button type="button" id="start-present" className={btnOutline} onClick={startPresent}>开始课堂演示</button>
              </form>
              <TeachingBoardRecovery sessionId={session.session_id} call={call} />
              {preview ? (
                <div id="preview-panel" className={card}>
                  <h2 className="font-title text-title-md">备课私有预览</h2>
                  <p id="preview-notice">{preview.notice || "只读预览，不记录为实际上课"}</p>
                  <p>只读预览，不记录为实际上课</p>
                  <p>待核 {preview.pending_recheck_count || 0}</p>
                  <ul>
                    {(preview.common_mistakes || []).map((item) => (
                      <li key={item.question_version_id}>共性薄弱 {item.question_version_id} · {item.student_count} 人</li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {course ? (
                <form className={card} onSubmit={saveAttendance}>
                  <h2 className="font-title text-title-md">出勤</h2>
                  {course.student_ids.map((id) => (
                    <label key={id} className={label}>
                      {nameOf(id)}
                      <select id={"attend-" + id} className={field} disabled={attendanceReady !== sessionId} value={(attendance[id] && attendance[id].status) || "planned"} onChange={(event) => setAttendance({ ...attendance, [id]: { note: "", ...attendance[id], status: event.target.value } })}>
                        {ATTEND.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
                      </select>
                    </label>
                  ))}
                  <button type="submit" className={btnPrimary} disabled={attendanceReady !== sessionId}>保存出勤</button>
                </form>
              ) : null}
              <form className={card} onSubmit={startActivity}>
                <h2 className="font-title text-title-md">课堂练习</h2>
                <label className={label}>标题<input id="activity-title" className={field} value={activityTitle} onChange={(event) => setActivityTitle(event.target.value)} /></label>
                <label className={label}>
                  模式
                  <select id="activity-mode" className={field} value={delivery} onChange={(event) => setDelivery(event.target.value)}>
                    {MODES.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
                  </select>
                </label>
                <label className={label}>
                  已核准题目
                  <select id="activity-question" className={field} value={questionId} onChange={(event) => setQuestionId(event.target.value)}>
                    {questions.map((item) => <option key={item.question_version_id} value={item.question_version_id}>{formatMathText(item.stem)}</option>)}
                  </select>
                </label>
                <button type="submit" className={btnPrimary}>发起课堂练习</button>
              </form>
              {activity ? (
                <form className={card} onSubmit={saveResponse}>
                  <h2 className="font-title text-title-md">登记参与</h2>
                  <label className={label}>
                    学生
                    <select id="response-student" className={field} value={studentId} onChange={(event) => setStudentId(event.target.value)}>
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
                  <label className={label}>作答照片<input id="evidence-file" type="file" accept="image/png,image/jpeg" onChange={onFile} /></label>
                  <button type="submit" className={btnPrimary}>保存课堂记录</button>
                </form>
              ) : null}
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
  return { sessionId: query.get("session") || "", courseId: query.get("course") || "", subject: query.get("subject") || "" };
}
