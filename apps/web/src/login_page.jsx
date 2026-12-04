import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { login } from "./auth.js";
import { Icon } from "./icons.jsx";

export function LoginPage() {
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [secret, setSecret] = useState("");
  const [shown, setShown] = useState(false);
  const [error, setError] = useState(null);

  async function onSubmit(event) {
    event.preventDefault();
    setError(null);
    try {
      const row = await login(username, secret);
      navigate(row.role === "admin" ? "/admin" : "/", { replace: true });
    } catch (reason) {
      setError(reason);
    }
  }

  return (
    <main className="login-screen">
      <section className="login-brand">
        <p className="brand-name">番茄教育</p>
        <p className="brand-slogan">专注精准教学与学情成长</p>
      </section>
      <section className="login-card">
        <h1>登录</h1>
        <form onSubmit={onSubmit}>
          <label>
            用户名
            <input name="username" value={username} onChange={(event) => setUsername(event.target.value)} />
          </label>
          <label>
            口令
            <span className="field-row">
              <input
                name="secret"
                type={shown ? "text" : "password"}
                value={secret}
                onChange={(event) => setSecret(event.target.value)}
              />
              <button type="button" className="btn-outline" aria-label={shown ? "隐藏口令" : "显示口令"} onClick={() => setShown((value) => !value)}>
                <Icon name="eye" />
                {shown ? "隐藏" : "显示"}
              </button>
            </span>
          </label>
          <button type="submit">登录</button>
        </form>
        {error && (
          <p className="error">
            {error.code}：{error.message}
          </p>
        )}
      </section>
      <p className="vendor">软件出品公司：光束科技有限公司</p>
    </main>
  );
}
