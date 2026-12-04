import { useState, useSyncExternalStore } from "react";
import { Link, useNavigate } from "react-router-dom";
import { getSession, logout, subscribe } from "./auth.js";
import { Icon } from "./icons.jsx";

export function SessionBar() {
  const navigate = useNavigate();
  const session = useSyncExternalStore(subscribe, getSession, getSession);
  const [error, setError] = useState(null);
  if (!session) return null;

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
    <header className="bar">
      <p>
        已登录：{session.role} {session.display_name}
      </p>
      <Link to="/account"><Icon name="user" />修改我的口令</Link>
      <button type="button" className="btn-outline" onClick={onLogout}><Icon name="logout" />注销</button>
      {error && (
        <p className="error">
          {error.code}：{error.message}
          {error.request_id ? " " + error.request_id : ""}
        </p>
      )}
    </header>
  );
}
