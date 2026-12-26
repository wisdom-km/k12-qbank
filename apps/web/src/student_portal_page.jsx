import { useEffect, useState, useSyncExternalStore } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { bindUnauthenticated, dropSession, getSession, loadSession, logout } from "./auth.js";
import { clearStudentDeviceMemory, forgetStudentSignedOut, readStudentSignedOut } from "./login_page.jsx";
import { getBranding, loadBranding, subscribeBranding } from "./branding.js";
import { BrandMark } from "./icons.jsx";
import { StudentGrowthTab } from "./student_growth_tab.jsx";
import { StudentKnowledgeTab } from "./student_knowledge_tab.jsx";
import { StudentMistakesTab } from "./student_mistakes_tab.jsx";
import { StudentPracticeTab } from "./student_practice_tab.jsx";
import { STUDENT_ENTRIES, STUDENT_SUBJECTS } from "./student_portal_shared.js";
import { StudentTodayTab } from "./student_today_tab.jsx";
import { btnOutline, chipOn, navOff } from "./ui_tone.js";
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

  const account = session.display_name || session.user_id || "";

  return (
    <main className="min-h-screen bg-light-surface text-light-on-surface font-body min-w-0 overflow-x-hidden">
      <header className="flex flex-wrap items-center gap-gutter-sm px-gutter-md py-gutter-sm border-b border-light-outline-variant bg-light-surface-container-lowest">
        <BrandMark src={brand.has_logo ? brand.logo_url : ""} />
        <p className="font-title text-title-md truncate">{brand.org_name || "番茄教育"}</p>
        <p className="font-body text-body-md truncate">当前账号 {account}</p>
        <label className="font-label text-label-md" htmlFor="student-subject">
          学科
          <select id="student-subject" className="ml-2 min-h-11 rounded border border-light-outline-variant bg-light-surface-container-lowest px-2" value={subjectId} onChange={(event) => chooseSubject(event.target.value)}>
            {STUDENT_SUBJECTS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </select>
        </label>
        <button type="button" className={btnOutline + " ml-auto"} onClick={onLogout}>退出登录</button>
      </header>
      <nav className="flex flex-wrap gap-gutter-xs px-gutter-md py-gutter-sm" aria-label="学生学习">
        {STUDENT_ENTRIES.map(([id, label]) => (
          <button key={id} type="button" className={id === entry ? chipOn : navOff} aria-current={id === entry ? "page" : undefined} onClick={() => chooseEntry(id)}>{label}</button>
        ))}
      </nav>
      <div className="px-gutter-md py-gutter-md min-w-0 max-w-full">
        <StudentEntry entry={entry} subjectId={subjectId} onOpen={chooseEntry} />
      </div>
    </main>
  );
}

function StudentEntry({ entry, subjectId, onOpen }) {
  if (entry === "knowledge") return <StudentKnowledgeTab key={subjectId} subjectId={subjectId} />;
  if (entry === "practice") return <StudentPracticeTab key={subjectId} subjectId={subjectId} onOpen={onOpen} />;
  if (entry === "mistakes") return <StudentMistakesTab key={subjectId} subjectId={subjectId} />;
  if (entry === "growth") return <StudentGrowthTab key={subjectId} subjectId={subjectId} />;
  return <StudentTodayTab key={subjectId} subjectId={subjectId} />;
}

function knownEntry(value) {
  return STUDENT_ENTRIES.some(([id]) => id === value) ? value : "today";
}
