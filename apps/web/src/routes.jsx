import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Navigate, Outlet, Route, Routes, useLocation, useNavigate, useOutletContext, useParams } from "react-router-dom";
import { bindUnauthenticated, call, lastAccountKey, loadSession, notePath } from "./auth.js";
import { AppShell } from "./app_shell.jsx";
import { FirstPasswordPage } from "./first_run.jsx";
import { LoginPage } from "./login_page.jsx";
import { ErrorNote, LoadingNote, NotFoundPage, PageBoundary } from "./page_states.jsx";
import { btnOutline } from "./ui_tone.js";

/** Each page is its own file, so a phone on the intake page does not download the admin desk. */
const pages = {
  AccountPage: () => import("./account_page.jsx"),
  AdminPage: () => import("./admin_page.jsx"),
  ClassAnalyticsPage: () => import("./class_analytics_page.jsx"),
  GradePage: () => import("./grade_page.jsx"),
  GradingHub: () => import("./grading_hub.jsx"),
  IntakePage: () => import("./intake_page.jsx"),
  KnowledgePage: () => import("./knowledge_page.jsx"),
  LearningReportPage: () => import("./learning_report_page.jsx"),
  MistakesPage: () => import("./mistakes_page.jsx"),
  ParentSharePage: () => import("./parent_share_page.jsx"),
  RosterPage: () => import("./roster_page.jsx"),
  SettingsPage: () => import("./settings_page.jsx"),
  StudentHistoryPage: () => import("./student_history_page.jsx"),
  StudentPortalPage: () => import("./student_portal_page.jsx"),
  TeacherPage: () => import("./teacher_page.jsx"),
  TeachingPage: () => import("./teaching_page.jsx"),
  TeachingPresentPage: () => import("./teaching_present_page.jsx"),
  TodayPage: () => import("./today_page.jsx"),
};

const AccountPage = page("AccountPage");
const AdminPage = page("AdminPage");
const ClassAnalyticsPage = page("ClassAnalyticsPage");
const GradePage = page("GradePage");
const GradingHub = page("GradingHub");
const IntakePage = page("IntakePage");
const KnowledgePage = page("KnowledgePage");
const LearningReportPage = page("LearningReportPage");
const MistakesPage = page("MistakesPage");
const ParentSharePage = page("ParentSharePage");
const RosterPage = page("RosterPage");
const SettingsPage = page("SettingsPage");
const StudentHistoryPage = page("StudentHistoryPage");
const StudentPortalPage = page("StudentPortalPage");
const TeacherPage = page("TeacherPage");
const TeachingPage = page("TeachingPage");
const TeachingPresentPage = page("TeachingPresentPage");
const TodayPage = page("TodayPage");

function page(name) {
  return lazy(() => pages[name]().then((module) => ({ default: module[name] })));
}

/** Tests resolve every page up front. The browser never calls this. */
export function preloadPages() {
  return Promise.all(Object.values(pages).map((load) => load()));
}

/** The login page sends the same person back to where the session ran out. */
function comeBack(location) {
  const user = lastAccountKey();
  return { expired: Boolean(user), from: location.pathname + location.search, user };
}

export function AppRoutes() {
  const navigate = useNavigate();
  const location = useLocation();
  notePath(location.pathname);
  useEffect(() => {
    bindUnauthenticated(() => {
      if (location.pathname !== "/login" && !location.pathname.startsWith("/share/")) {
        navigate("/login", { replace: true, state: comeBack(location) });
      }
    });
  }, [location, navigate]);

  return (
    <PageBoundary resetKey={location.pathname}>
    <Suspense fallback={<LoadingNote />}>
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/share/:token" element={<ParentSharePage />} />
      <Route path="/student" element={<StudentPortalPage />} />
      <Route element={<GuardLayout />}>
        <Route path="/today" element={<TodayPage />} />
        <Route path="/" element={<TeacherPage />} />
        <Route path="/knowledge" element={<KnowledgePage />} />
        <Route path="/teaching" element={<TeachingRoute />} />
        <Route path="/teaching/sessions/:sessionId/present" element={<PresentRoute />} />
        <Route path="/intake" element={<IntakePage />} />
        <Route path="/grading" element={<GradingHubRoute />} />
        <Route path="/papers/:paperId/grade" element={<GradeRoute />} />
        <Route path="/account" element={<AccountPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/analytics" element={<ClassAnalyticsPage />} />
        <Route path="/mistakes" element={<MistakesPage />} />
        <Route path="/students" element={<StudentHistoryPage />} />
        <Route path="/students/:studentId" element={<StudentHistoryPage />} />
        <Route path="/roster" element={<RosterPage />} />
        <Route path="/reports" element={<LearningReportPage />} />
        <Route path="/reports/:studentId" element={<LearningReportPage />} />
        <Route element={<AdminGate />}>
          <Route path="/admin" element={<AdminPage />} />
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
    </Suspense>
    </PageBoundary>
  );
}

function TeachingRoute() {
  const navigate = useNavigate();
  return <TeachingPage navigate={navigate} />;
}

function PresentRoute() {
  const { sessionId } = useParams();
  const navigate = useNavigate();
  return <TeachingPresentPage sessionId={sessionId || ""} navigate={navigate} />;
}

function GradeRoute() {
  const { paperId } = useParams();
  return <GradePage key={paperId} paperId={paperId} call={call} />;
}

function GradingHubRoute() {
  return <GradingHub call={call} />;
}

function GuardLayout() {
  const navigate = useNavigate();
  const navigateRef = useRef(navigate);
  navigateRef.current = navigate;
  const location = useLocation();
  const locationRef = useRef(location);
  locationRef.current = location;
  const [state, setState] = useState("loading");
  const [session, setSession] = useState(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let live = true;
    setState("loading");
    loadSession()
      .then((row) => {
        if (!live) return;
        if (!row) {
          navigateRef.current("/login", { replace: true, state: comeBack(locationRef.current) });
          return;
        }
        setSession(row);
        setState("ready");
      })
      .catch((reason) => {
        if (live) setState(reason);
      });
    return () => {
      live = false;
    };
  }, [tick]);

  if (state === "loading") return <LoadingNote text="正在确认会话" />;
  if (state !== "ready") {
    return (
      <main className="p-gutter-lg flex flex-col items-start gap-gutter-md">
        <ErrorNote error={state} />
        <button type="button" className={btnOutline} onClick={() => setTick((value) => value + 1)}>重试</button>
      </main>
    );
  }
  if (session.role === "student") return <Navigate to="/student" replace />;
  if (session.must_change_secret) {
    return <FirstPasswordPage name={session.display_name || ""} onChanged={() => setTick((value) => value + 1)} onLeave={() => navigate("/login", { replace: true })} />;
  }
  return (
    <AppShell>
      <Suspense fallback={<LoadingNote />}>
        <Outlet context={session} />
      </Suspense>
    </AppShell>
  );
}

function AdminGate() {
  const session = useOutletContext();
  if (!session || session.role !== "admin") {
    return (
      <main className="p-gutter-lg flex flex-col gap-gutter-sm">
        <h1 className="font-headline text-headline-lg">需要管理员账号</h1>
        <p className="font-body text-body-md text-light-on-surface-variant">这个页面只对机构管理员开放。需要调整时请联系管理员。</p>
      </main>
    );
  }
  return <Outlet />;
}
