import { useEffect, useRef, useState } from "react";
import { Navigate, Outlet, Route, Routes, useLocation, useNavigate, useOutletContext, useParams } from "react-router-dom";
import { bindUnauthenticated, call, loadSession, notePath } from "./auth.js";
import { AccountPage } from "./account_page.jsx";
import { AdminPage } from "./admin_page.jsx";
import { AppShell } from "./app_shell.jsx";
import { LoginPage } from "./login_page.jsx";
import { GradePage } from "./grade_page.jsx";
import { GradingHub } from "./grading_hub.jsx";
import { IntakePage } from "./intake_page.jsx";
import { KnowledgePage } from "./knowledge_page.jsx";
import { SettingsPage } from "./settings_page.jsx";
import { ClassAnalyticsPage } from "./class_analytics_page.jsx";
import { LearningReportPage } from "./learning_report_page.jsx";
import { ParentSharePage } from "./parent_share_page.jsx";
import { RosterPage } from "./roster_page.jsx";
import { MistakesPage } from "./mistakes_page.jsx";
import { StudentHistoryPage } from "./student_history_page.jsx";
import { TeacherPage } from "./teacher_page.jsx";
import { StudentPortalPage } from "./student_portal_page.jsx";
import { TeachingPage } from "./teaching_page.jsx";
import { TeachingPresentPage } from "./teaching_present_page.jsx";

export function AppRoutes() {
  const navigate = useNavigate();
  const location = useLocation();
  notePath(location.pathname);
  useEffect(() => {
    bindUnauthenticated(() => {
      if (location.pathname !== "/login" && !location.pathname.startsWith("/share/")) {
        navigate("/login", { replace: true, state: { expired: true } });
      }
    });
  }, [location.pathname, navigate]);

  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/share/:token" element={<ParentSharePage />} />
      <Route path="/student" element={<StudentPortalPage />} />
      <Route element={<GuardLayout />}>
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
      </Route>
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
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
  const [state, setState] = useState("loading");
  const [session, setSession] = useState(null);

  useEffect(() => {
    let live = true;
    loadSession()
      .then((row) => {
        if (!live) return;
        if (!row) {
          navigateRef.current("/login", { replace: true, state: { expired: true } });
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
  }, []);

  if (state === "loading") return <p className="note">正在确认会话</p>;
  if (state !== "ready") {
    return (
      <p className="error">
        {state.code}：{state.message}
      </p>
    );
  }
  if (session.role === "student") return <Navigate to="/student" replace />;
  return (
    <AppShell>
      <Outlet context={session} />
    </AppShell>
  );
}

function AdminGate() {
  const session = useOutletContext();
  if (!session || session.role !== "admin") {
    return <p className="error">permission_denied：需要管理员</p>;
  }
  return <Outlet />;
}
