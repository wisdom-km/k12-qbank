import { useEffect, useState, useSyncExternalStore } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { bindUnauthenticated, dropSession, getSession, loadSession, logout } from "./auth.js";
import { clearStudentDeviceMemory, forgetStudentSignedOut, readStudentSignedOut } from "./login_page.jsx";
import { getBranding, loadBranding, subscribeBranding } from "./branding.js";
import { PasswordForm } from "./account_page.jsx";
import { BrandMark, Icon } from "./icons.jsx";
import { StudentGrowthTab } from "./student_growth_tab.jsx";
import { StudentKnowledgeTab } from "./student_knowledge_tab.jsx";
import { StudentMistakesTab } from "./student_mistakes_tab.jsx";
import { STUDENT_ENTRIES, STUDENT_SUBJECTS } from "./student_portal_shared.js";
import { StudentTodayTab } from "./student_today_tab.jsx";
import { btnText, btnTextDanger, card, tabOff, tabOn } from "./ui_tone.js";
import { ErrorNote } from "./page_states.jsx";

export function StudentPortalPage() {
  const navigate = useNavigate();
  const brand = useSyncExternalStore(subscribeBranding, getBranding, getBranding);
  const [params, setParams] = useSearchParams();
  const [session, setSession] = useState(null);
  const [state, setState] = useState("loading");
  const [subjectId, setSubjectId] = useState("math");
  const [leaving, setLeaving] = useState(false);
  const entry = knownEntry(params.get("entry"));

  useEffect(() => {
    loadBranding();
  }, []);

  useEffect(() => {
    bindUnauthenticated(() => {
      setLeaving(true);
      setSession(null);
      clearStudentDeviceMemory();
      navigate("/login", { replace: true, state: { expired: true, studentSignedOut: true } });
    });
  }, [navigate]);

  useEffect(() => {
    const onShow = (event) => {
      if (!event.persisted) return;
      const current = getSession();
      if (!current || current.role !== "student") {
        setLeaving(true);
        setSession(null);
        clearStudentDeviceMemory();
        navigate("/login", { replace: true, state: { expired: true, studentSignedOut: true } });
      }
    };
    window.addEventListener("pageshow", onShow);
    return () => window.removeEventListener("pageshow", onShow);
  }, [navigate]);

  useEffect(() => {
    let live = true;
    loadSession()
      .then((row) => {
        if (!live) return;
        if (!row || row.role !== "student") {
          if (!row) {
            setLeaving(true);
            setSession(null);
            navigate("/login", { replace: true, state: { expired: true, studentSignedOut: readStudentSignedOut() } });
            return;
          }
          setSession(row);
          setState("ready");
          return;
        }
        forgetStudentSignedOut();
        setSession(row);
        setState("ready");
      })
      .catch(() => {
        if (!live) return;
        setLeaving(true);
        setSession(null);
        clearStudentDeviceMemory();
        navigate("/login", { replace: true, state: { expired: true, studentSignedOut: true } });
      });
    return () => {
      live = false;
    };
  }, [navigate]);

  function chooseEntry(next) {
    const copy = new URLSearchParams(params);
    if (next === "today") copy.delete("entry");
    else copy.set("entry", next);
    setParams(copy, { replace: true });
  }

  function chooseSubject(next) {
    setSubjectId(next);
  }

  async function onLogout() {
    setLeaving(true);
    setSession(null);
    clearStudentDeviceMemory();
    try {
      await logout();
    } catch {
      dropSession();
    }
    clearStudentDeviceMemory();
    navigate("/login", { replace: true, state: { expired: true, studentSignedOut: true } });
    navigate("/login", { state: { expired: true, studentSignedOut: true } });
  }

  if (leaving) return null;
  if (readStudentSignedOut() && (!session || session.role !== "student")) {
    return <Navigate to="/login" replace state={{ expired: true, studentSignedOut: true }} />;
  }
  if (state === "loading") return <p className="note">正在确认会话</p>;
  if (state !== "ready") {
    return (
      <ErrorNote error={state} />
    );
  }
  if (!session || session.role !== "student") {
    return <Navigate to={session && session.role === "admin" ? "/admin" : "/"} replace />;
  }

  const account = session.student_name || session.display_name || session.user_id || "";

  return (
    <main className="min-h-screen bg-light-surface text-light-on-surface font-body min-w-0 overflow-x-hidden max-lg:pb-24">
      <header className="sticky top-0 z-20 border-b border-light-outline-variant bg-light-surface-container-lowest">
        <div className="mx-auto max-w-3xl flex items-center gap-gutter-sm px-gutter-md py-gutter-sm min-w-0">
          <BrandMark src={brand.has_logo ? brand.logo_url : ""} />
          <p className="font-title text-title-md truncate min-w-0 flex-1">{brand.org_name || "番茄教育"}</p>
          <select id="student-subject" aria-label="学科" className="!w-24 shrink-0 min-h-11 rounded border border-light-outline-variant bg-light-surface-container-lowest px-gutter-sm font-label text-label-lg" value={subjectId} onChange={(event) => chooseSubject(event.target.value)}>
            {STUDENT_SUBJECTS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </select>
          <button type="button" className={btnText + " shrink-0"} aria-current={entry === "me" ? "page" : undefined} onClick={() => chooseEntry("me")}><Icon name="user" />我</button>
          <button type="button" className={btnText + " shrink-0 max-lg:hidden"} onClick={onLogout}>退出登录</button>
        </div>
      </header>
      <nav className="fixed bottom-0 inset-x-0 z-20 border-t border-light-outline-variant bg-light-surface-container-lowest lg:static lg:border-0 lg:bg-transparent" aria-label="学生学习">
        <div className="mx-auto max-w-3xl grid grid-cols-4 lg:flex lg:gap-gutter-xs lg:px-gutter-md lg:pt-gutter-md">
          {STUDENT_ENTRIES.map(([id, label, icon]) => (
            <button key={id} type="button" className={(id === entry ? tabOn : tabOff) + " lg:flex-row lg:min-h-11 lg:px-gutter-md lg:rounded"} aria-current={id === entry ? "page" : undefined} onClick={() => chooseEntry(id)}>
              <Icon name={icon} /><span>{label}</span>
            </button>
          ))}
        </div>
      </nav>
      <div className="mx-auto max-w-3xl px-gutter-md py-gutter-lg min-w-0">
        {entry === "me" ? <StudentMe account={account} username={session.display_name || ""} onLogout={onLogout} /> : <StudentEntry entry={entry} subjectId={subjectId} name={account} onOpen={chooseEntry} />}
      </div>
    </main>
  );
}

function StudentEntry({ entry, subjectId, name, onOpen }) {
  if (entry === "knowledge") return <StudentKnowledgeTab key={subjectId} subjectId={subjectId} />;
  if (entry === "mistakes") return <StudentMistakesTab key={subjectId} subjectId={subjectId} />;
  if (entry === "growth") return <StudentGrowthTab key={subjectId} subjectId={subjectId} />;
  return <StudentTodayTab key={subjectId} subjectId={subjectId} name={name} onOpen={onOpen} />;
}

function StudentMe({ account, username, onLogout }) {
  return (
    <section className="flex flex-col gap-gutter-lg min-w-0" aria-label="我">
      <div>
        <h1 className="font-headline text-headline-lg">{account}</h1>
        <p className="font-body text-body-md text-light-on-surface-variant">登录账号 {username}</p>
      </div>
      <div className={card}>
        <h2 className="font-title text-title-md">修改密码</h2>
        <PasswordForm />
      </div>
      <div className={card}>
        <h2 className="font-title text-title-md">用完公用电脑，记得退出</h2>
        <button type="button" className={btnTextDanger + " self-start"} onClick={onLogout}><Icon name="logout" />退出登录</button>
      </div>
    </section>
  );
}

function knownEntry(value) {
  return value === "me" || STUDENT_ENTRIES.some(([id]) => id === value) ? value : "today";
}
