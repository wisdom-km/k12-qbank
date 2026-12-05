import { useEffect, useState } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate, useParams } from "react-router-dom";
import { bindUnauthenticated, call, loadSession, notePath } from "./auth.js";
import { AccountPage } from "./account_page.jsx";
import { AdminPage } from "./admin_page.jsx";
import { AppShell } from "./app_shell.jsx";
import { LoginPage } from "./login_page.jsx";
import { GradePage } from "./grade_page.jsx";
import { GradingHub } from "./grading_hub.jsx";
import { IntakePage } from "./intake_page.jsx";
import { SettingsPage } from "./settings_page.jsx";
import { ClassAnalyticsPage } from "./class_analytics_page.jsx";
import { LearningReportPage } from "./learning_report_page.jsx";
import { ParentSharePage } from "./parent_share_page.jsx";
import { StudentHistoryPage } from "./student_history_page.jsx";
import { TeacherPage } from "./teacher_page.jsx";

export function AppRoutes() {
  const navigate = useNavigate();
  const location = useLocation();
  notePath(location.pathname);
  useEffect(() => {
    bindUnauthenticated(() => {
      if (location.pathname !== "/login" && !location.pathname.startsWith("/share/")) {
        navigate("/login", { replace: true });
      }
    });
  }, [location.pathname, navigate]);

  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={<Guard><TeacherPage /></Guard>} />
      <Route path="/intake" element={<Guard><IntakePage /></Guard>} />
      <Route path="/grading" element={<Guard><GradingHubRoute /></Guard>} />
      <Route path="/papers/:paperId/grade" element={<Guard><GradeRoute /></Guard>} />
      <Route path="/admin" element={<Guard admin><AdminPage /></Guard>} />
      <Route path="/account" element={<Guard><AccountPage /></Guard>} />
      <Route path="/settings" element={<Guard><SettingsPage /></Guard>} />
      <Route path="/analytics" element={<Guard><ClassAnalyticsPage /></Guard>} />
      <Route path="/students" element={<Guard><StudentHistoryPage /></Guard>} />
      <Route path="/students/:studentId" element={<Guard><StudentHistoryPage /></Guard>} />
      <Route path="/reports" element={<Guard><LearningReportPage /></Guard>} />
      <Route path="/reports/:studentId" element={<Guard><LearningReportPage /></Guard>} />
      <Route path="/share/:token" element={<ParentSharePage />} />
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  );
}

function GradeRoute() {
  const { paperId } = useParams();
  return <GradePage paperId={paperId} call={call} />;
}

function GradingHubRoute() {
  return <GradingHub call={call} />;
}

function Guard({ children, admin = false }) {
  const navigate = useNavigate();
  const [state, setState] = useState("loading");

  useEffect(() => {
    let live = true;
    loadSession()
      .then((row) => {
        if (!live) return;
        if (!row) {
          navigate("/login", { replace: true });
          return;
        }
        if (admin && row.role !== "admin") {
          setState("forbidden");
          return;
        }
        setState("ready");
      })
      .catch((reason) => {
        if (live) setState(reason);
      });
    return () => {
      live = false;
    };
  }, [admin, navigate]);

  if (state === "loading") return <p className="note">正在确认会话</p>;
  if (state === "forbidden") {
    return (
      <AppShell>
        <p className="error">permission_denied：需要管理员</p>
      </AppShell>
    );
  }
  if (state !== "ready") {
    return (
      <p className="error">
        {state.code}：{state.message}
      </p>
    );
  }
  return <AppShell>{children}</AppShell>;
}
