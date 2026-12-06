import { useEffect, useState, useSyncExternalStore } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { call, getSession, logout, subscribe } from "./auth.js";
import { Icon } from "./icons.jsx";

const menuClosed = "hidden max-lg:hidden absolute bottom-full left-0 right-0 mb-gutter-sm z-30 shadow-md bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-xs flex flex-col gap-gutter-xs";
const menuOpen = "max-lg:hidden absolute bottom-full left-0 right-0 mb-gutter-sm z-30 shadow-md bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-xs flex flex-col gap-gutter-xs";
const itemOff = "flex items-center gap-gutter-sm px-gutter-sm py-gutter-xs rounded text-light-on-surface hover:bg-light-surface-container max-lg:min-h-12";
const itemOn = "flex items-center gap-gutter-sm px-gutter-sm py-gutter-xs rounded bg-light-primary text-light-on-primary max-lg:min-h-12";
const mobileItem = "lg:hidden flex items-center gap-gutter-sm min-h-12 px-gutter-sm rounded border border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface font-label text-label-lg";

export function SessionBar({ onAdmin, onNavigate }) {
  const navigate = useNavigate();
  const location = useLocation();
  const session = useSyncExternalStore(subscribe, getSession, getSession);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(false);
  const [ai, setAi] = useState(null);

  useEffect(() => {
    if (!open) return undefined;
    function close(event) {
      const node = event.target;
      if (node && node.closest && node.closest("[data-account-menu-trigger], [data-account-menu]")) return;
      setOpen(false);
    }
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, [open]);

  useEffect(() => {
    if (!session) return undefined;
    let live = true;
    call("/api/ai/status")
      .then((body) => {
        if (live) setAi(body);
      })
      .catch(() => {
        if (live) setAi(null);
      });
    return () => {
      live = false;
    };
  }, [session]);

  if (!session) return null;
  const initial = String(session.display_name || "?").trim().slice(0, 1).toUpperCase() || "?";
  const adminSession = session.role === "admin";
  const onSettings = location.pathname === "/settings";

  async function onLogout() {
    setError(null);
    try {
      await logout();
      navigate("/login", { replace: true });
    } catch (reason) {
      setError(reason);
    }
  }

  return (
    <div className="relative flex flex-col gap-gutter-sm">
      <div data-account-menu className={open ? menuOpen : menuClosed}>
        <div className="flex items-center justify-between px-gutter-sm py-gutter-xs">
          <span className="font-label text-label-md text-light-on-surface-variant">机构共享 AI 额度</span>
          <span className="font-mono text-mono-sm text-light-primary tabular-nums">{quotaLabel(ai)}</span>
        </div>
        <div className="border-t border-light-outline-variant my-gutter-xs" />
        {adminSession ? null : <Link to="/settings" className={onSettings ? itemOn : itemOff} onClick={() => setOpen(false)}><Icon name="settings" />设置</Link>}
        <Link to="/account" className={itemOff} onClick={() => setOpen(false)}><Icon name="key" />修改密码</Link>
        {onAdmin ? (
          <Link to="/" className={itemOff} onClick={onNavigate}>返回老师工作台</Link>
        ) : null}
        <button type="button" className="flex items-center gap-gutter-sm px-gutter-sm py-gutter-xs rounded text-light-error hover:bg-light-error-container w-full max-lg:min-h-12" onClick={onLogout}><Icon name="logout" />退出登录</button>
        {error && (
          <p className="px-gutter-sm py-gutter-xs text-light-error font-body text-body-md">
            {error.code}：{error.message}
            {error.request_id ? " " + error.request_id : ""}
          </p>
        )}
      </div>
      <div className="lg:hidden flex flex-col gap-gutter-xs">
        <p className="flex items-center justify-between px-gutter-sm min-h-11 font-label text-label-sm text-light-on-surface-variant">
          <span>机构共享 AI 额度</span>
          <span className="font-mono text-mono-sm text-light-primary tabular-nums">{quotaLabel(ai)}</span>
        </p>
        {adminSession ? null : <Link to="/settings" className={mobileItem} onClick={onNavigate}><Icon name="settings" />设置</Link>}
        <Link to="/account" className={mobileItem} onClick={onNavigate}><Icon name="key" />修改密码</Link>
        {onAdmin ? <Link to="/" className={mobileItem} onClick={onNavigate}>返回老师工作台</Link> : null}
        <button type="button" className="lg:hidden flex items-center gap-gutter-sm min-h-12 px-gutter-sm rounded border border-light-error text-light-error font-label text-label-lg w-full" onClick={onLogout}><Icon name="logout" />退出登录</button>
      </div>
      <button type="button" data-account-menu-trigger aria-expanded={open} className="w-full flex items-center justify-between min-h-12 px-gutter-sm py-gutter-xs rounded-md bg-light-surface-container-lowest border border-light-outline-variant text-light-on-surface hover:bg-light-surface-container" onClick={() => setOpen((value) => !value)}>
        <span className="inline-flex items-center gap-gutter-sm min-w-0">
          <span className="inline-flex items-center justify-center w-7 h-7 rounded-full bg-light-primary text-light-on-primary font-label text-label-md shrink-0" aria-hidden="true">{initial}</span>
          <span className="truncate font-title text-title-md">{session.display_name}</span>
        </span>
        <Icon name="chevron" />
      </button>
    </div>
  );
}

function quotaLabel(ai) {
  if (!ai || !ai.configured) return "未配置";
  return "已连通 · " + ai.used_today + "/" + ai.daily_limit;
}
