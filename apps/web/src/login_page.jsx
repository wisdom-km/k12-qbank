import { useEffect, useState, useSyncExternalStore } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { login } from "./auth.js";
import { getBranding, loadBranding, subscribeBranding } from "./branding.js";
import { BrandMark, Icon } from "./icons.jsx";
import { btnWide, field } from "./ui_tone.js";

const REMEMBER_KEY = "k12_remembered_username";

function readRemembered() {
  try {
    return window.localStorage.getItem(REMEMBER_KEY) || "";
  } catch {
    return "";
  }
}

function storeRemembered(username, remember) {
  try {
    if (remember && username) window.localStorage.setItem(REMEMBER_KEY, username);
    else window.localStorage.removeItem(REMEMBER_KEY);
  } catch {
    /* The browser can refuse storage. The password stays out of it either way. */
  }
}

export function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const expired = Boolean(location.state && location.state.expired);
  const brand = useSyncExternalStore(subscribeBranding, getBranding, getBranding);
  const remembered = readRemembered();
  const [username, setUsername] = useState(remembered);
  const [secret, setSecret] = useState("");
  const [remember, setRemember] = useState(Boolean(remembered));
  const [shown, setShown] = useState(false);
  const [error, setError] = useState(null);
  useEffect(() => {
    loadBranding();
  }, []);

  async function onSubmit(event) {
    event.preventDefault();
    setError(null);
    storeRemembered(username, remember);
    try {
      const row = await login(username, secret);
      navigate(row.role === "admin" ? "/admin" : "/", { replace: true });
    } catch (reason) {
      setError(reason);
    }
  }

  const orgName = brand.org_name || "番茄教育";

  return (
    <main className="min-h-screen bg-light-surface text-light-on-surface flex flex-col justify-between p-6 md:p-8">
      <div className="flex-1 flex items-center justify-center w-full">
        <div className="w-full max-w-4xl bg-light-surface-container-lowest rounded-2xl border border-light-outline-variant overflow-hidden grid grid-cols-1 md:grid-cols-12">
          <section className="md:col-span-5 bg-light-surface-container-low p-8 md:p-10 flex flex-col justify-between border-b md:border-b-0 md:border-r border-light-outline-variant">
            <div>
              <div className="flex items-center gap-3 mb-10">
                <BrandMark src={brand.has_logo ? brand.logo_url : ""} />
                <span className="font-label text-label-lg text-light-primary">{orgName}</span>
              </div>
              <div className="flex flex-col gap-3">
                <p className="font-label text-label-md text-light-primary">{brand.org_slogan || "专注精准教学与学情成长"}</p>
                <h2 className="font-headline text-headline-lg text-light-on-surface">机构主导，高效协同</h2>
              </div>
            </div>
            <div className="mt-10 pt-6 border-t border-light-outline-variant flex flex-wrap gap-2">
              <span className="inline-flex items-center px-3 py-1.5 rounded-full bg-light-secondary-container text-light-primary font-label text-label-md border border-light-outline-variant">老师账号</span>
              <span className="inline-flex items-center px-3 py-1.5 rounded-full bg-light-secondary-container text-light-primary font-label text-label-md border border-light-outline-variant">管理员账号</span>
            </div>
          </section>
          <section className="md:col-span-7 p-8 md:p-12 flex flex-col justify-center bg-light-surface-container-lowest">
            <div className="max-w-sm w-full mx-auto">
              <h1 className="font-headline text-headline-md text-light-on-surface mb-1">{orgName}</h1>
              <p className="font-body text-body-sm text-light-on-surface-variant mb-8">机构账号登录 · 请输入机构分配的账号与密码</p>
              {expired ? <p className="font-body text-body-md text-light-on-surface-variant mb-4" role="status">当前登录已过期或已退出，请重新登录</p> : null}
              <form className="flex flex-col gap-5" autoComplete="on" method="post" onSubmit={onSubmit}>
                <label className="font-label text-label-md text-light-on-surface">
                  账号
                  <input className={field + " mt-2"} name="username" autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} placeholder="请输入机构分配的账号" />
                </label>
                <label className="font-label text-label-md text-light-on-surface">
                  密码
                  <span className="relative block w-full mt-2">
                    <input className="w-full pl-3 pr-11 py-3 rounded-xl bg-light-surface-container-lowest border border-light-outline-variant font-body text-body-md text-light-on-surface" name="password" autoComplete="current-password" type={shown ? "text" : "password"} value={secret} onChange={(event) => setSecret(event.target.value)} placeholder="请输入密码" />
                    <button type="button" className="absolute inset-y-0 right-0 px-3 flex items-center text-light-on-surface-variant" aria-label={shown ? "隐藏密码" : "显示密码"} onClick={() => setShown((value) => !value)}>
                      <Icon name={shown ? "eye-off" : "eye"} />
                    </button>
                  </span>
                </label>
                <label className="inline-flex items-center gap-2 font-body text-body-sm text-light-on-surface-variant" htmlFor="remember-account">
                  <input id="remember-account" name="remember" type="checkbox" className="w-4 h-4" checked={remember} onChange={(event) => setRemember(event.target.checked)} />
                  记住账号
                </label>
                <button type="submit" className={btnWide}>登录进入工作台</button>
              </form>
              {error && (
                <p className="font-body text-body-md text-light-error mt-4">
                  {error.code}：{error.message}
                </p>
              )}
            </div>
          </section>
        </div>
      </div>
      <footer className="w-full py-4 text-center">
        <p className="font-body text-body-sm text-light-on-surface-variant">Copyright © 2025-2026 Harbin Guangshu Technology Development Co., Ltd. All rights reserved.</p>
      </footer>
    </main>
  );
}
