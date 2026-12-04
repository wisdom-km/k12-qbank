import { useEffect, useState, useSyncExternalStore } from "react";
import { Link, useNavigate } from "react-router-dom";
import { getSession, logout, subscribe } from "./auth.js";
import { Icon } from "./icons.jsx";

const menuClosed = "hidden absolute bottom-full left-0 right-0 mb-gutter-sm z-30 shadow-md bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-xs";
const menuOpen = "absolute bottom-full left-0 right-0 mb-gutter-sm z-30 shadow-md bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-xs";

export function SessionBar({ onAdmin, onNavigate }) {
  const navigate = useNavigate();
  const session = useSyncExternalStore(subscribe, getSession, getSession);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(false);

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

  if (!session) return null;
  const initial = String(session.display_name || "?").trim().slice(0, 1).toUpperCase() || "?";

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
    <div className="relative">
      <button type="button" data-account-menu-trigger aria-expanded={open} className="w-full flex items-center justify-between px-gutter-sm py-gutter-xs rounded-md bg-light-surface-container-lowest border border-light-outline-variant" onClick={() => setOpen((value) => !value)}>
        <span className="inline-flex items-center gap-gutter-sm min-w-0">
          <span className="inline-flex items-center justify-center w-7 h-7 rounded-full bg-light-primary text-light-on-primary font-label text-label-md shrink-0" aria-hidden="true">{initial}</span>
          <span className="truncate font-label text-label-md">{session.display_name}</span>
        </span>
        <Icon name="chevron" />
      </button>
      <div data-account-menu className={open ? menuOpen : menuClosed}>
        <p className="px-gutter-sm py-gutter-xs font-body text-body-md text-light-on-surface">已登录：{session.role} {session.display_name}</p>
        <Link to="/account" className="flex items-center gap-gutter-sm px-gutter-sm py-gutter-xs rounded text-light-on-surface hover:bg-light-surface-container" onClick={() => setOpen(false)}><Icon name="user" />修改我的口令</Link>
        {onAdmin ? (
          <Link to="/" className="flex items-center gap-gutter-sm px-gutter-sm py-gutter-xs rounded text-light-on-surface hover:bg-light-surface-container" onClick={onNavigate}>切换回老师工作台</Link>
        ) : null}
        <button type="button" className="flex items-center gap-gutter-sm px-gutter-sm py-gutter-xs rounded text-light-error hover:bg-light-error-container w-full" onClick={onLogout}><Icon name="logout" />注销</button>
        {error && (
          <p className="px-gutter-sm py-gutter-xs text-light-error font-body text-body-md">
            {error.code}：{error.message}
            {error.request_id ? " " + error.request_id : ""}
          </p>
        )}
      </div>
    </div>
  );
}
