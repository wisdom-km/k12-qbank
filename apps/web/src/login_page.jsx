import { useEffect, useState, useSyncExternalStore } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { login } from "./auth.js";
import { getBranding, loadBranding, subscribeBranding } from "./branding.js";
import { BrandMark, Icon } from "./icons.jsx";
import { btnWide, field } from "./ui_tone.js";

export function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const expired = Boolean(location.state && location.state.expired);
  const brand = useSyncExternalStore(subscribeBranding, getBranding, getBranding);
  useEffect(() => {
    loadBranding();
  }, []);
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
    <main className="min-h-screen bg-light-surface-container-low flex flex-col items-center justify-center p-gutter-lg gap-gutter-md">
      <div className="w-full max-w-4xl bg-light-surface-container-lowest border border-light-outline-variant rounded-xl overflow-hidden grid grid-cols-1 md:grid-cols-[360px_1fr]">
        <section className="bg-light-surface-container p-gutter-lg flex flex-col gap-gutter-lg justify-between">
          <div className="flex items-center gap-gutter-sm">
            <BrandMark src={brand.has_logo ? brand.logo_url : ""} />
            <div>
              <p className="font-title text-title-lg text-light-on-surface">{brand.org_name}</p>
              <p className="font-label text-label-sm text-light-on-surface-variant">{brand.org_slogan}</p>
            </div>
          </div>
          <div className="flex flex-col gap-gutter-sm">
            <h2 className="font-headline text-headline-md text-light-on-surface">机构主导，高效协同</h2>
            <p className="font-body text-body-md text-light-on-surface-variant">题库、出卷、收卷和批改都在同一套工作台里完成。</p>
          </div>
          <div className="flex flex-col gap-gutter-sm">
            <p className="rounded-md bg-light-surface-container-lowest border border-light-outline-variant px-gutter-sm py-gutter-sm font-body text-body-md">老师账号 · 题库核验、出卷、收卷与批改</p>
            <p className="rounded-md bg-light-surface-container-lowest border border-light-outline-variant px-gutter-sm py-gutter-sm font-body text-body-md">管理员账号 · 整书导入、版式画布与授权管理</p>
          </div>
        </section>
        <section className="bg-light-surface-container-lowest p-gutter-lg flex flex-col gap-gutter-md">
          <h1 className="font-headline text-headline-lg text-light-on-surface">机构账号登录</h1>
          <p className="font-body text-body-md text-light-on-surface-variant">请输入机构分配的账号与密码</p>
          {expired ? <p className="font-body text-body-md text-light-on-surface-variant" role="status">当前登录已过期或已退出，请重新登录</p> : null}
          <form className="flex flex-col gap-gutter-md" onSubmit={onSubmit}>
            <label>
              当前机构名称
              <input className={field} name="org-name" value={brand.org_name} readOnly />
            </label>
            <label>
              账号
              <input className={field} name="username" value={username} onChange={(event) => setUsername(event.target.value)} />
            </label>
            <label>
              密码
              <span className="relative block w-full">
                <input className="w-full px-gutter-sm py-gutter-sm pr-24 rounded bg-light-surface-container-low border border-light-outline-variant font-body text-body-md text-light-on-surface" name="secret" type={shown ? "text" : "password"} value={secret} onChange={(event) => setSecret(event.target.value)} />
                <button type="button" className="absolute right-3 top-1/2 -translate-y-1/2 inline-flex items-center gap-gutter-xs font-label text-label-md text-light-primary" aria-label={shown ? "隐藏密码" : "显示密码"} onClick={() => setShown((value) => !value)}>
                  <Icon name={shown ? "eye-off" : "eye"} />{shown ? "隐藏" : "显示"}
                </button>
              </span>
            </label>
            <button type="submit" className={btnWide}>登录进入工作台</button>
          </form>
          {error && (
            <p className="font-body text-body-md text-light-error">
              {error.code}：{error.message}
            </p>
          )}
        </section>
      </div>
      <p className="text-center font-label text-label-sm text-light-on-surface-variant">软件出品公司：光束科技有限公司</p>
    </main>
  );
}
