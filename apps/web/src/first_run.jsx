/** The way from an empty system to the first printed paper. A finished step disappears, and so does the card. */

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { PasswordForm } from "./account_page.jsx";
import { call as apiCall, logout } from "./auth.js";
import { Icon } from "./icons.jsx";
import { focusAdminView } from "./nav_state.js";
import { btnPrimary, btnText, card } from "./ui_tone.js";

/** Until the first password is replaced, the server refuses every other page. */
export function FirstPasswordPage({ name, onChanged, onLeave }) {
  return (
    <main className="min-h-screen bg-light-surface flex items-start justify-center p-gutter-lg">
      <section className="w-full max-w-md bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-lg flex flex-col gap-gutter-md">
        <div>
          <h1 className="font-headline text-headline-lg">先设一个自己的密码</h1>
          <p className="font-body text-body-md text-light-on-surface-variant">{name ? name + "，" : ""}安装时的初始密码别人也可能知道。改好后就能开始使用。</p>
        </div>
        <PasswordForm onSaved={onChanged} />
        <button type="button" className={btnText + " self-start"} onClick={() => logout().then(onLeave, onLeave)}>退出登录</button>
      </section>
    </main>
  );
}

export function adminSteps(setup) {
  const steps = [];
  if (!setup.teachers) steps.push({ id: "teachers", title: "建老师账号", note: "给每位老师一个账号和初始密码。密码至少 10 位，要有字母和数字。", action: "去建老师", view: "people", tab: "teachers" });
  if (!setup.students) steps.push({ id: "roster", title: "导入学生名册", note: "用 Excel 模板。填上「任课老师账号」一列，会同时分好谁教谁。", action: "去导入名册", view: "people", tab: "import" });
  else if (!setup.students_with_teacher) steps.push({ id: "grants", title: "把学生分给老师", note: "老师只能看到分给自己的学生。", action: "去分配", view: "people", tab: "grants" });
  if (!setup.questions) steps.push({ id: "questions", title: "导入教材题目", note: "把整书文件夹拖进来，先预演再写入。", action: "去导入题目", view: "import" });
  if (!setup.has_paper) steps.push({ id: "paper", title: "核验题目并出第一份卷", note: "题目核验后才能出卷。这一步通常由老师来做。", action: "去组卷", to: "/" });
  return steps;
}

export function teacherStep(setup, admin) {
  if (!setup.students) return { title: "还没有分给你的学生", note: "请管理员在「教师与学生授权」里把学生分给你。" };
  if (!setup.questions) return { title: "题库还是空的", note: "请管理员导入教材题目。", ...(admin ? { action: "去导入题目", to: "/admin", view: "import" } : {}) };
  if (!setup.ready_questions) return { title: "先核验几道题", note: "对照原书看一眼题目和答案，核验过的题才能出卷。", action: "去核验", to: "/" };
  if (!setup.has_paper) return { title: "可以出第一份卷了", note: "选题，选学生，出卷，然后打印。", action: "去组卷", to: "/" };
  return null;
}

function useSetup(call, version) {
  const [setup, setSetup] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    call("/api/setup").then(
      (body) => {
        if (!live) return;
        setFailed(false);
        setSetup(body && typeof body.has_paper === "boolean" ? body : null);
      },
      () => live && setFailed(true),
    );
    return () => {
      live = false;
    };
  }, [call, version]);
  return [setup, failed];
}

/** On the page of the step itself the button goes away, so that page keeps its one main action. */
export function AdminFirstRun({ call = apiCall, version = 0, view = "", tab = "", onGo }) {
  const [setup, failed] = useSetup(call, version);
  if (failed) return <p className="note" role="status">开始使用的步骤暂时读不到，刷新页面再试。</p>;
  const steps = setup && !setup.has_paper ? adminSteps(setup) : [];
  if (!steps.length) return null;
  const [next, ...later] = steps;
  const here = next.view === view && (!next.tab || next.tab === tab);
  return (
    <section className={card} aria-label="开始使用">
      <div className="flex flex-wrap items-center justify-between gap-gutter-md">
        <div className="min-w-0">
          <p className="font-label text-label-md text-light-on-surface-variant m-0">开始使用 · {later.length ? "还有 " + steps.length + " 步" : "最后一步"}</p>
          <h2 className="font-headline text-headline-md">{next.title}</h2>
          <p className="font-body text-body-md text-light-on-surface-variant m-0">{next.note}</p>
        </div>
        {next.to ? <Link className={btnPrimary} to={next.to}>{next.action}</Link> : here ? null : <button type="button" className={btnPrimary} data-first-run={next.id} onClick={() => onGo(next.view, next.tab)}>{next.action}</button>}
      </div>
      {later.length ? <p className="font-body text-body-sm text-light-on-surface-variant m-0">接下来：{later.map((step) => step.title).join(" → ")}</p> : null}
    </section>
  );
}

export function TeacherFirstRun({ call = apiCall, version = 0, admin = false, onStep }) {
  const [setup, failed] = useSetup(call, version);
  const step = !failed && setup ? teacherStep(setup, admin) : null;
  const shown = Boolean(step);
  useEffect(() => {
    if (onStep) onStep(shown);
  }, [onStep, shown]);
  if (!step) return null;
  return (
    <section className={card} aria-label="开始使用">
      <div className="flex flex-wrap items-center justify-between gap-gutter-md">
        <div className="min-w-0">
          <h2 className="font-headline text-headline-md">{step.title}</h2>
          <p className="font-body text-body-md text-light-on-surface-variant m-0">{step.note}</p>
        </div>
        {step.to ? <Link className={btnPrimary} to={step.to} onClick={() => step.view && focusAdminView(step.view)}><Icon name="check" />{step.action}</Link> : null}
      </div>
    </section>
  );
}
