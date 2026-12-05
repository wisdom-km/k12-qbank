import { useEffect, useState, useSyncExternalStore } from "react";
import { Link, useLocation } from "react-router-dom";
import { call, getSession, subscribe } from "./auth.js";
import { getBranding, loadBranding, subscribeBranding } from "./branding.js";
import { BrandMark, Icon } from "./icons.jsx";
import { applyPreferences } from "./preferences.js";
import { getGradingBadge, getIntakeBadge, setGradingBadge, setIntakeBadge, subscribeGradingBadge, subscribeIntakeBadge } from "./nav_state.js";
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
  const admin = Boolean(session && session.role === "admin");
  const path = location.pathname;
  const onAdmin = path === "/admin";
  const onCompose = path === "/";
  const onIntake = path === "/intake";
  const onGrade = path === "/grading" || path.startsWith("/papers/");
  const onStudents = path === "/analytics" || path.startsWith("/students");
  const onReports = path.startsWith("/reports");
  const onSettings = path === "/settings";

  useEffect(() => {
    if (!session) return undefined;
    let live = true;
    call("/api/practice/papers")
      .then(async (body) => {
        const papers = body && Array.isArray(body.papers) ? body.papers : [];
        if (!live) return;
        setGradingBadge(papers.filter((row) => row && row.status === "已发放").length);
        const rows = await Promise.all(
          papers.map((paper) =>
            call("/api/practice/papers/" + paper.paper_id + "/intake")
              .then((page) => [paper, page])
              .catch(() => [paper, null]),
          ),
        );
        if (live) setIntakeBadge(missingPapers(rows));
      })
      .catch(() => {
        if (!live) return;
        setGradingBadge(0);
        setIntakeBadge(0);
      });
    return () => {
      live = false;
    };
  }, [session]);

  function close() {
    setOpen(false);
  }

  return (
    <div className="min-h-screen bg-light-surface text-light-on-surface font-body">
      <header className="lg:hidden sticky top-0 z-30 flex items-center gap-gutter-sm px-gutter-md min-h-12 bg-light-surface-container-lowest border-b border-light-outline-variant">
        <button type="button" className="inline-flex items-center justify-center gap-gutter-xs min-h-12 min-w-12 rounded-full border border-light-outline-variant bg-light-surface-container-lowest" aria-label="打开菜单" onClick={() => setOpen(true)}>
          <Icon name="menu" />菜单
        </button>
        <p className="font-title text-title-md">{brand.org_name}</p>
      </header>
      {open ? <button type="button" className="lg:hidden fixed inset-0 z-30 bg-light-scrim/40" aria-label="关闭菜单" onClick={close} /> : null}
      <aside className={open ? sideOpen : sideClosed}>
        <div className="flex flex-col gap-gutter-md min-h-0">
          <div className="flex items-center gap-gutter-sm">
            <BrandMark src={brand.has_logo ? brand.logo_url : ""} />
            <div className="min-w-0">
              <p className="font-title text-title-md text-light-on-surface">{brand.org_name}</p>
              <p className="font-label text-label-sm text-light-on-surface-variant">{onAdmin ? "机构管理中心" : brand.org_slogan}</p>
            </div>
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
              <p className="font-label text-label-sm text-light-on-surface-variant">教学闭环</p>
              <nav className="flex flex-col gap-gutter-xs" aria-label="主导航">
                <NavLink to="/" on={onCompose} icon="book" label="题库与组卷" onClick={close} />
                <NavLink to="/intake" on={onIntake} icon="inbox" label="收卷与缺页" badge={intakeBadge} onClick={close} />
                <NavLink to="/grading" on={onGrade} icon="grade" label="AI 批改台" badge={gradingBadge} onClick={close} />
                <NavLink to="/analytics" on={onStudents} icon="students" label="学生学情" onClick={close} />
                <NavLink to="/reports" on={onReports} icon="report" label="学习报告" onClick={close} />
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
          <p className="font-label text-label-sm text-light-on-surface-variant">软件出品公司：光束科技有限公司</p>
        </div>
      </aside>
      <div className="lg:pl-[240px] min-h-screen pb-16 lg:pb-0">{children}</div>
      <nav className="lg:hidden fixed bottom-0 inset-x-0 z-20 grid grid-cols-4 bg-light-surface-container-lowest border-t border-light-outline-variant" aria-label="快捷导航">
        <Tab to="/" on={onCompose} label="题库" onClick={close} />
        <Tab to="/intake" on={onIntake} label="收卷" onClick={close} />
        <Tab to="/grading" on={onGrade} label="批改" onClick={close} />
        <Tab to="/analytics" on={onStudents} label="学情" onClick={close} />
      </nav>
    </div>
  );
}

function NavLink({ to, on, icon, label, badge = 0, onClick }) {
  return (
    <Link to={to} className={on ? navOn : navOff} aria-current={on ? "page" : undefined} onClick={onClick}>
      <span className="inline-flex items-center gap-gutter-sm"><Icon name={icon} />{label}</span>
      {badge > 0 ? <span className="min-w-5 px-gutter-xs rounded-full bg-light-error text-light-on-error font-label text-label-sm tabular-nums text-center">{badge}</span> : null}
    </Link>
  );
}

function Tab({ to, on, label, onClick }) {
  return (
    <Link to={to} className={on ? tabOn : tabOff} aria-current={on ? "page" : undefined} onClick={onClick}>{label}</Link>
  );
}

function missingPapers(rows) {
  let missing = 0;
  for (const pair of rows) {
    const paper = pair[0];
    const body = pair[1];
    if (!paper) continue;
    const pages = body && Array.isArray(body.pages) ? body.pages : [];
    const received = pages.filter((page) => page && page.received).length;
    const total = body && body.page_count ? Number(body.page_count) : Number(paper.page_count) || 0;
    const open = total > 0 && received < total && (paper.status === "已发放" || received > 0);
    if (open) missing += 1;
  }
  return missing;
}
