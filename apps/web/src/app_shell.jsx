import { useEffect, useState, useSyncExternalStore } from "react";
import { Link, useLocation } from "react-router-dom";
import { loadAcademic } from "./academic_subjects.js";
import { call, getSession, subscribe } from "./auth.js";
import { getBranding, loadBranding, subscribeBranding } from "./branding.js";
import { BrandMark, Icon } from "./icons.jsx";
import { applyPreferences } from "./preferences.js";
import { getGradingBadge, getIntakeBadge, setGradingBadge, setIntakeBadge, subscribeBadgeRefresh, subscribeGradingBadge, subscribeIntakeBadge, subscribeShellClose } from "./nav_state.js";
import { PageBoundary } from "./page_states.jsx";
import { SessionBar } from "./session_bar.jsx";
import { navOff, navOn, sideClosed, sideOpen, tabOff, tabOn } from "./ui_tone.js";

export function AppShell({ children }) {
  const location = useLocation();
  const session = useSyncExternalStore(subscribe, getSession, getSession);
  const brand = useSyncExternalStore(subscribeBranding, getBranding, getBranding);
  useEffect(() => {
    applyPreferences();
    loadBranding();
  }, []);
  const intakeBadge = useSyncExternalStore(subscribeIntakeBadge, getIntakeBadge, getIntakeBadge);
  const gradingBadge = useSyncExternalStore(subscribeGradingBadge, getGradingBadge, getGradingBadge);
  const [open, setOpen] = useState(false);
  const [rosterScope, setRosterScope] = useState("");
  useEffect(() => subscribeShellClose(() => setOpen(false)), []);
  const admin = Boolean(session && session.role === "admin");
  useEffect(() => {
    if (!session) {
      setRosterScope("");
      return undefined;
    }
    const known = session.student_roster_scope;
    if (session.role === "admin" || known === "own" || known === "school" || known === "none") {
      setRosterScope(known || (session.role === "admin" ? "school" : ""));
      return undefined;
    }
    let live = true;
    loadAcademic()
      .then((body) => {
        if (live) setRosterScope((body && body.student_roster_scope) || "none");
      })
      .catch(() => {
        if (live) setRosterScope("none");
      });
    return () => {
      live = false;
    };
  }, [session]);
  const showRoster = admin || rosterScope === "own" || rosterScope === "school";
  const path = location.pathname;
  const onAdmin = path === "/admin";
  const onToday = path === "/today";
  const onCompose = path === "/";
  const onKnowledge = path === "/knowledge" || path.startsWith("/knowledge/");
  const onTeaching = path === "/teaching" || path.startsWith("/teaching/");
  const onIntake = path === "/intake";
  const onGrade = path === "/grading" || path.startsWith("/papers/");
  const onStudents = path === "/analytics" || path.startsWith("/students");
  const onMistakes = path === "/mistakes" || path.startsWith("/mistakes/");
  const onReports = path.startsWith("/reports");
  const onRoster = path === "/roster" || path.startsWith("/roster/");
  const onSettings = path === "/settings";

  const sessionUser = session ? session.user_id || session.username || "" : "";
  useEffect(() => {
    if (!session) {
      setGradingBadge(0);
      setIntakeBadge(0);
      return undefined;
    }
    let live = true;
    let timer = 0;
    setGradingBadge(0);
    setIntakeBadge(0);
    function read() {
      call("/api/practice/papers?limit=1")
        .then((body) => {
          if (!live) return;
          const badges = body && body.nav_badges ? body.nav_badges : null;
          setGradingBadge(badges ? Number(badges.grading_ready_papers) || 0 : 0);
          setIntakeBadge(badges ? Number(badges.intake_missing_papers) || 0 : 0);
        })
        .catch(() => {
          if (!live) return;
          setGradingBadge(0);
          setIntakeBadge(0);
        });
    }
    read();
    const unsubscribe = subscribeBadgeRefresh(() => {
      window.clearTimeout(timer);
      timer = window.setTimeout(read, 800);
    });
    return () => {
      live = false;
      window.clearTimeout(timer);
      unsubscribe();
    };
  }, [session, sessionUser]);

  function close() {
    setOpen(false);
  }

  return (
    <div className="min-h-screen bg-light-surface text-light-on-surface font-body">
      <header className="lg:hidden sticky top-0 z-30 flex items-center justify-between gap-gutter-sm px-gutter-md h-14 bg-light-surface-container-lowest border-b border-light-outline-variant">
        <div className="flex items-center gap-gutter-sm min-w-0">
          <BrandMark src={brand.has_logo ? brand.logo_url : ""} />
          <p className="font-title text-title-md truncate">{brand.org_name}</p>
        </div>
        <button type="button" className="inline-flex items-center justify-center gap-gutter-xs min-h-12 min-w-12 px-gutter-sm rounded-full border border-light-outline-variant bg-light-surface-container-lowest shrink-0" aria-label="打开菜单" onClick={() => setOpen(true)}>
          <Icon name="menu" />菜单
        </button>
      </header>
      {open ? <button type="button" className="lg:hidden fixed inset-0 z-30 bg-light-scrim/40" aria-label="关闭菜单" onClick={close} /> : null}
      <aside className={open ? sideOpen : sideClosed}>
        <div className="flex flex-col gap-gutter-md min-h-0">
          <div className="flex items-center gap-gutter-sm">
            <BrandMark src={brand.has_logo ? brand.logo_url : ""} />
            <div className="min-w-0 flex-1">
              <p className="font-title text-title-md text-light-on-surface truncate">{brand.org_name}</p>
              <p className="font-label text-label-sm text-light-on-surface-variant truncate">{onAdmin ? "机构管理中心" : brand.org_slogan}</p>
            </div>
            <button type="button" className="lg:hidden inline-flex items-center justify-center min-h-12 min-w-12 rounded-full shrink-0" aria-label="收起菜单" onClick={close}>
              <Icon name="close" />
            </button>
          </div>
          {onAdmin ? (
            <>
              <p className="font-label text-label-sm text-light-on-surface-variant">机构配置与治理</p>
              <div id="shell-nav-slot" className="flex flex-col gap-gutter-xs" onClick={close} />
              <Link to="/" className={navOff} onClick={close}>
                <span className="inline-flex items-center gap-gutter-sm"><Icon name="book" />返回老师工作台</span>
              </Link>
            </>
          ) : (
            <>
              <nav className="flex flex-col gap-0.5" aria-label="主导航">
                <NavLink to="/today" on={onToday} icon="home" label="今日待办" onClick={close} />
                <NavGroup text="备课" />
                <NavLink to="/" on={onCompose} icon="book" label="题库与组卷" onClick={close} />
                <NavLink to="/teaching" on={onTeaching} icon="timeline" label="备课与课次" onClick={close} />
                <NavLink to="/knowledge" on={onKnowledge} icon="database" label="知识库" onClick={close} />
                <NavGroup text="批改" />
                <NavLink to="/intake" on={onIntake} icon="inbox" label="收卷与缺页" badge={intakeBadge} onClick={close} />
                <NavLink to="/grading" on={onGrade} icon="grade" label="AI 批改台" badge={gradingBadge} onClick={close} />
                <NavLink to="/mistakes" on={onMistakes} icon="alert" label="错题中心" onClick={close} />
                <NavGroup text="学生" />
                <NavLink to="/analytics" on={onStudents} icon="students" label="学生学情" onClick={close} />
                <NavLink to="/reports" on={onReports} icon="report" label="学习报告" onClick={close} />
                {showRoster ? <NavLink to="/roster" on={onRoster} icon="roster" label="学生名册" onClick={close} /> : null}
              </nav>
              <div className={admin ? "border-t border-light-outline-variant" : "border-t border-light-outline-variant lg:hidden"} />
              <nav className={admin ? "flex flex-col gap-gutter-xs" : "flex flex-col gap-gutter-xs lg:hidden"} aria-label="更多">
                <div className="lg:hidden">
                  <NavLink to="/settings" on={onSettings} icon="settings" label="设置" onClick={close} />
                </div>
                {admin ? <NavLink to="/admin" on={false} icon="shield" label="管理与排版" onClick={close} /> : null}
              </nav>
            </>
          )}
        </div>
        <div className="flex flex-col gap-gutter-sm">
          <SessionBar onAdmin={onAdmin} onNavigate={close} />
        </div>
      </aside>
      <div className="lg:pl-[240px] min-h-screen pb-[calc(4rem+env(safe-area-inset-bottom))] lg:pb-0"><PageBoundary resetKey={path}>{children}</PageBoundary></div>
      <nav className="lg:hidden fixed bottom-0 inset-x-0 z-20 bg-light-surface-container-lowest border-t border-light-outline-variant pb-[env(safe-area-inset-bottom)]" aria-label="快捷导航">
        <div className="grid grid-cols-5 h-16 max-h-16">
          <Tab to="/today" on={onToday} icon="home" label="今日" onClick={close} />
          <Tab to="/" on={onCompose} icon="book" label="题库" onClick={close} />
          <Tab to="/intake" on={onIntake} icon="inbox" label="收卷" badge={intakeBadge} onClick={close} />
          <Tab to="/grading" on={onGrade} icon="grade" label="批改" badge={gradingBadge} onClick={close} />
          <Tab to="/analytics" on={onStudents} icon="students" label="学情" onClick={close} />
        </div>
      </nav>
    </div>
  );
}

/** Work comes in three steps: prepare, grade, look at the student. */
function NavGroup({ text }) {
  return <p className="px-gutter-sm pt-gutter-md pb-gutter-xs font-label text-label-md text-light-on-surface-variant">{text}</p>;
}

function NavLink({ to, on, icon, label, badge = 0, onClick }) {
  return (
    <Link to={to} className={on ? navOn : navOff} aria-current={on ? "page" : undefined} onClick={onClick}>
      <span className="inline-flex items-center gap-gutter-sm"><Icon name={icon} />{label}</span>
      {badge > 0 ? <span className="font-label text-label-md text-light-on-surface-variant tabular-nums">{badge}</span> : null}
    </Link>
  );
}

function Tab({ to, on, icon, label, badge = 0, onClick }) {
  return (
    <span className="relative block h-16 min-w-0">
      <Link to={to} className={on ? tabOn : tabOff} aria-current={on ? "page" : undefined} onClick={onClick}>
        <Icon name={icon} />
        {label}
      </Link>
      {badge > 0 ? <span className="pointer-events-none absolute top-1 left-1/2 ml-2 min-w-5 h-5 px-1 rounded-full bg-light-primary text-light-on-primary font-label text-label-sm tabular-nums text-center leading-5">{badge}</span> : null}
    </span>
  );
}
