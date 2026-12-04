import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { login } from "./auth.js";
import { BrandMark, Icon } from "./icons.jsx";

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
      <div className="login-shell">
      <section className="login-brand">
        <div className="brand">
          <BrandMark large />
          <div>
            <p className="brand-name">番茄教育</p>
            <p className="brand-slogan">专注精准教学与学情成长</p>
          </div>
        </div>
        <div>
          <h2>机构主导，高效协同</h2>
          <p className="note">题库、出卷、收卷和批改都在同一套工作台里完成。</p>
        </div>
        <div>
          <p className="role-note">老师账号 · 题库核验、出卷、收卷与批改</p>
          <p className="role-note">管理员账号 · 整书导入、版式画布与授权管理</p>
        </div>
      </section>
      <section className="login-card">
        <h1>登录</h1>
        <p className="note">请输入机构分配的账号与口令</p>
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
      </div>
      <p className="vendor">软件出品公司：光束科技有限公司</p>
    </main>
  );
}
