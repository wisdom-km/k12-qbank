import { useEffect, useState, useSyncExternalStore } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { getSession, subscribe } from "./auth.js";
import { getBranding, loadBranding, subscribeBranding } from "./branding.js";
import { BrandMark, Icon } from "./icons.jsx";
import { applyPreferences } from "./preferences.js";
import { focusTeacherView, getIntakeBadge, getTeacherView, subscribeIntakeBadge, subscribeTeacherView } from "./nav_state.js";
import { SessionBar } from "./session_bar.jsx";
import { navOff, navOn, navSoft, sideClosed, sideOpen, tabOff, tabOn } from "./ui_tone.js";

export function AppShell({ children }) {
  const navigate = useNavigate();
  const location = useLocation();
  const session = useSyncExternalStore(subscribe, getSession, getSession);
  const brand = useSyncExternalStore(subscribeBranding, getBranding, getBranding);
  useEffect(() => {
    applyPreferences();
    loadBranding();
  }, []);
  const teacherView = useSyncExternalStore(subscribeTeacherView, getTeacherView, getTeacherView);
  const intakeBadge = useSyncExternalStore(subscribeIntakeBadge, getIntakeBadge, getIntakeBadge);
  const [open, setOpen] = useState(false);
  const admin = Boolean(session && session.role === "admin");
  const onAdmin = location.pathname === "/admin";
  const onStudents = location.pathname === "/analytics" || location.pathname === "/students" || location.pathname.startsWith("/students/");
  const onReports = location.pathname === "/reports" || location.pathname.startsWith("/reports/");

  function goTeacher(view) {
    setOpen(false);
    focusTeacherView(view);
    if (location.pathname !== "/") navigate("/");
  }

  return (
    <div className="min-h-screen bg-light-surface text-light-on-surface font-body">
      <header className="lg:hidden sticky top-0 z-30 flex items-center gap-gutter-sm px-gutter-md min-h-12 bg-light-surface-container-lowest border-b border-light-outline-variant">
        <button type="button" className="inline-flex items-center justify-center gap-gutter-xs min-h-12 min-w-12 rounded-full border border-light-outline-variant bg-light-surface-container-lowest" aria-label="打开菜单" onClick={() => setOpen(true)}>
          <Icon name="menu" />菜单
        </button>
        <p className="font-title text-title-md">{brand.org_name}</p>
      </header>
      {open ? <button type="button" className="lg:hidden fixed inset-0 z-30 bg-light-scrim/40" aria-label="关闭菜单" onClick={() => setOpen(false)} /> : null}
      <aside className={open ? sideOpen : sideClosed}>
        <div className="flex flex-col gap-gutter-md min-h-0">
          <div className="flex items-center gap-gutter-sm">
            <BrandMark src={brand.has_logo ? brand.logo_url : ""} />
            <div className="min-w-0">
              <p className="font-title text-title-md text-light-on-surface">{brand.org_name}</p>
              <p className="font-label text-label-sm text-light-on-surface-variant">{brand.org_slogan}</p>
            </div>
          </div>
          <p className="font-label text-label-sm text-light-on-surface-variant">教学闭环</p>
          <nav className="flex flex-col gap-gutter-xs" aria-label="主导航">
            <button type="button" className={location.pathname === "/" && teacherView === "overview" ? navOn : navOff} aria-pressed={location.pathname === "/" && teacherView === "overview"} onClick={() => goTeacher("overview")}>
              <span className="inline-flex items-center gap-gutter-sm"><Icon name="home" />工作台总览</span>
            </button>
            <button type="button" className={location.pathname === "/" && teacherView === "compose" ? navOn : navOff} aria-pressed={location.pathname === "/" && teacherView === "compose"} onClick={() => goTeacher("compose")}>
              <span className="inline-flex items-center gap-gutter-sm"><Icon name="book" />题库与组卷</span>
            </button>
            <button type="button" className={location.pathname === "/" && teacherView === "intake" ? navOn : navOff} aria-pressed={location.pathname === "/" && teacherView === "intake"} onClick={() => goTeacher("intake")}>
              <span className="inline-flex items-center gap-gutter-sm"><Icon name="inbox" />收卷与缺页</span>
              {intakeBadge > 0 ? <span className="min-w-5 px-gutter-xs rounded-full bg-light-error text-light-on-error font-label text-label-sm tabular-nums text-center">{intakeBadge}</span> : null}
            </button>
            <Link to="/analytics" className={onStudents ? navOn : navOff} aria-current={onStudents ? "page" : undefined} onClick={() => setOpen(false)}>
              <span className="inline-flex items-center gap-gutter-sm"><Icon name="students" />学生学情</span>
            </Link>
            <Link to="/reports" className={onReports ? navOn : navOff} aria-current={onReports ? "page" : undefined} onClick={() => setOpen(false)}>
              <span className="inline-flex items-center gap-gutter-sm"><Icon name="report" />学习报告</span>
            </Link>
            {admin ? (
              <Link to="/admin" className={onAdmin ? navSoft : navOff} aria-current={onAdmin ? "page" : undefined} onClick={() => setOpen(false)}>
                <span className="inline-flex items-center gap-gutter-sm"><Icon name="shield" />管理与排版</span>
              </Link>
            ) : null}
          </nav>
          {onAdmin ? <p className="font-label text-label-sm text-light-on-surface-variant">机构配置与治理</p> : null}
          <div id="shell-nav-slot" className="flex flex-col gap-gutter-xs" onClick={() => setOpen(false)} />
        </div>
        <div className="flex flex-col gap-gutter-sm">
          <SessionBar onAdmin={onAdmin} onNavigate={() => { setOpen(false); goTeacher("overview"); }} />
          <p className="font-label text-label-sm text-light-on-surface-variant">软件出品公司：光束科技有限公司</p>
        </div>
      </aside>
      <div className="lg:pl-[240px] min-h-screen pb-16 lg:pb-0">{children}</div>
      <nav className="lg:hidden fixed bottom-0 inset-x-0 z-20 flex bg-light-surface-container-lowest border-t border-light-outline-variant" aria-label="快捷导航">
        <Link to="/" className={location.pathname === "/" && teacherView === "overview" ? tabOn : tabOff} aria-current={location.pathname === "/" && teacherView === "overview" ? "page" : undefined} onClick={() => goTeacher("overview")}>总览</Link>
        <Link to="/" className={location.pathname === "/" && teacherView === "compose" ? tabOn : tabOff} aria-current={location.pathname === "/" && teacherView === "compose" ? "page" : undefined} onClick={() => goTeacher("compose")}>题库</Link>
        <Link to="/" className={location.pathname === "/" && teacherView === "intake" ? tabOn : tabOff} aria-current={location.pathname === "/" && teacherView === "intake" ? "page" : undefined} onClick={() => goTeacher("intake")}>收卷</Link>
        <Link to="/analytics" className={onStudents ? tabOn : tabOff} aria-current={onStudents ? "page" : undefined}>学情</Link>
        <Link to="/reports" className={onReports ? tabOn : tabOff} aria-current={onReports ? "page" : undefined}>报告</Link>
        {admin ? <Link to="/admin" className={onAdmin ? tabOn : tabOff} aria-current={onAdmin ? "page" : undefined}>管理</Link> : null}
      </nav>
    </div>
  );
}
