import { useState, useSyncExternalStore } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { getSession, subscribe } from "./auth.js";
import { BrandMark, Icon } from "./icons.jsx";
import { focusTeacherView, getTeacherView, subscribeTeacherView } from "./nav_state.js";
import { SessionBar } from "./session_bar.jsx";

export function AppShell({ children }) {
  const navigate = useNavigate();
  const location = useLocation();
  const session = useSyncExternalStore(subscribe, getSession, getSession);
  const teacherView = useSyncExternalStore(subscribeTeacherView, getTeacherView, getTeacherView);
  const [open, setOpen] = useState(false);
  const admin = Boolean(session && session.role === "admin");
  const onAdmin = location.pathname === "/admin";

  function goTeacher(view) {
    setOpen(false);
    focusTeacherView(view);
    if (location.pathname !== "/") navigate("/");
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <button type="button" className="btn-outline menu-button" aria-label="打开菜单" onClick={() => setOpen(true)}>
          <Icon name="menu" />
          菜单
        </button>
        <p className="brand-name">番茄教育</p>
      </header>
      {open ? <button type="button" className="scrim" aria-label="关闭菜单" onClick={() => setOpen(false)} /> : null}
      <aside className={open ? "sidebar open" : "sidebar"}>
        <div className="brand">
          <BrandMark />
          <div>
            <p className="brand-name">番茄教育</p>
            <p className="brand-slogan">专注精准教学与学情成长</p>
          </div>
        </div>
        <p className="nav-label">教学闭环</p>
        <nav className="side-nav" aria-label="主导航">
          <button type="button" aria-pressed={location.pathname === "/" && teacherView === "overview"} onClick={() => goTeacher("overview")}>
            <Icon name="home" />
            工作台总览
          </button>
          <button type="button" aria-pressed={location.pathname === "/" && teacherView === "compose"} onClick={() => goTeacher("compose")}>
            <Icon name="book" />
            题库与组卷
          </button>
          <button type="button" aria-pressed={location.pathname === "/" && teacherView === "intake"} onClick={() => goTeacher("intake")}>
            <Icon name="inbox" />
            收卷与缺页
          </button>
          {admin ? (
            <Link to="/admin" aria-current={onAdmin ? "page" : undefined} onClick={() => setOpen(false)}>
              <Icon name="shield" />
              管理与排版
            </Link>
          ) : null}
        </nav>
        {onAdmin ? <p className="nav-label">机构配置与治理</p> : null}
        <div id="shell-nav-slot" onClick={() => setOpen(false)} />
        {onAdmin ? (
          <p className="side-back">
            <Link to="/" onClick={() => goTeacher("overview")}>
              切换回老师工作台
            </Link>
          </p>
        ) : null}
        <div className="side-foot">
          <SessionBar />
          <p className="vendor">软件出品公司：光束科技有限公司</p>
        </div>
      </aside>
      <div className="app-main">{children}</div>
      <nav className="tabbar" aria-label="快捷导航">
        <Link to="/" aria-current={location.pathname === "/" && teacherView === "overview" ? "page" : undefined} onClick={() => goTeacher("overview")}>总览</Link>
        <Link to="/" aria-current={location.pathname === "/" && teacherView === "compose" ? "page" : undefined} onClick={() => goTeacher("compose")}>题库</Link>
        <Link to="/" aria-current={location.pathname === "/" && teacherView === "intake" ? "page" : undefined} onClick={() => goTeacher("intake")}>收卷</Link>
        {admin ? <Link to="/admin" aria-current={onAdmin ? "page" : undefined}>管理</Link> : null}
      </nav>
    </div>
  );
}
