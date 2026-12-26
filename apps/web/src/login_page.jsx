import { useEffect, useState, useSyncExternalStore } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { accountKey, login } from "./auth.js";
import { getBranding, loadBranding, subscribeBranding } from "./branding.js";
import { reasonText } from "./error_text.js";
import { BrandMark, Icon } from "./icons.jsx";
import { btnWide } from "./ui_tone.js";

const REMEMBER_KEY = "k12_remembered_username";
const loginField = "w-full h-11 px-3.5 rounded-lg bg-light-surface-container-low border border-light-outline-variant font-body text-body-md text-light-on-surface";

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

const signedOutMark = "k12_student_signed_out";

export function clearStudentDeviceMemory() {
  storeRemembered("", false);
  try {
    window.sessionStorage.setItem(signedOutMark, "1");
  } catch {
    /* Storage can be blocked. Logout still drops the session. */
  }
}

export function readStudentSignedOut() {
  try {
    return window.sessionStorage.getItem(signedOutMark) === "1";
  } catch {
    return false;
  }
}

export function forgetStudentSignedOut() {
  try {
    window.sessionStorage.removeItem(signedOutMark);
  } catch {
    /* A missing flag still leaves the student on the fresh session. */
  }
}

async function offerPasswordSave(id, password) {
  try {
    if (window.PasswordCredential && navigator.credentials && navigator.credentials.store) {
      const credential = new window.PasswordCredential({ id, password, name: id });
      await navigator.credentials.store(credential);
    }
  } catch {
    /* Edge and Chrome may refuse the store. Login already succeeded. */
  }
}

function homeFor(role) {
  if (role === "student") return "/student";
  if (role === "admin") return "/admin";
  return "/today";
}

/** A different account, or a page this role cannot open, starts from its own home. */
function landing(row, state) {
  const from = String((state && state.from) || "");
  const user = String((state && state.user) || "");
  const home = homeFor(row.role);
  if (row.role === "student" || !from.startsWith("/") || from.startsWith("/login")) return home;
  if (user && user !== accountKey(row)) return home;
  if (from === "/" && !user) return home;
  if (from.startsWith("/admin") && row.role !== "admin") return home;
  return from;
}

export function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const expired = Boolean(location.state && location.state.expired);
  const asked = Boolean(!expired && location.state && location.state.from && location.state.from !== "/");
  const studentSignedOut = Boolean(location.state && location.state.studentSignedOut);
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
  useEffect(() => {
    if (studentSignedOut) {
      clearStudentDeviceMemory();
      setUsername("");
      setSecret("");
      setRemember(false);
      return;
    }
    const stored = readRemembered();
    setUsername((current) => current || stored);
    if (stored) setRemember(true);
  }, [location.key, location.pathname, studentSignedOut]);
  useEffect(() => {
    if (!studentSignedOut) return undefined;
    const trap = () => {
      if (window.location.pathname !== "/login") {
        navigate("/login", { replace: true, state: { expired: true, studentSignedOut: true } });
      }
    };
    window.addEventListener("popstate", trap);
    return () => window.removeEventListener("popstate", trap);
  }, [navigate, studentSignedOut]);

  function onRemember(event) {
    const next = event.target.checked;
    setRemember(next);
    if (!next) storeRemembered("", false);
  }

  async function onSubmit(event) {
    event.preventDefault();
    setError(null);
    const trimmed = username.trim();
    try {
      const row = await login(trimmed, secret);
      if (row.role === "student") {
        storeRemembered("", false);
        forgetStudentSignedOut();
      } else {
        if (remember && trimmed) storeRemembered(trimmed, true);
        await offerPasswordSave(trimmed, secret);
      }
      navigate(landing(row, location.state), { replace: true });
    } catch (reason) {
      setError(reason);
    }
  }

  const orgName = brand.org_name || "番茄教育";
  const slogan = brand.org_slogan || "专注精准教学与学情成长";

  return (
    <main className="min-h-screen bg-light-surface text-light-on-surface flex flex-col justify-between p-6 md:p-8">
      <div className="flex-1 flex items-center justify-center w-full">
        <div className="w-full max-w-4xl bg-light-surface-container-lowest rounded-2xl border border-light-outline-variant overflow-hidden grid grid-cols-1 md:grid-cols-2">
          <section className="bg-light-surface-container-low p-8 md:p-12 flex flex-col items-center justify-center text-center border-b md:border-b-0 md:border-r border-light-outline-variant">
            <div className="w-24 h-24 rounded-2xl bg-light-surface-container-lowest border border-light-outline-variant shadow-sm overflow-hidden mb-6">
              <BrandMark large src={brand.has_logo ? brand.logo_url : ""} />
            </div>
            <p className="font-display text-display-lg text-light-on-surface">{orgName}</p>
            <p className="font-title text-title-lg text-light-on-surface-variant mt-3">{slogan}</p>
          </section>
          <section className="p-8 md:p-12 flex flex-col justify-center bg-light-surface-container-lowest">
            <div className="max-w-sm w-full mx-auto">
              <h1 className="font-headline text-headline-md text-light-on-surface mb-1">{orgName}</h1>
              <p className="font-body text-body-sm text-light-on-surface-variant mb-8">机构账号登录 · 请输入机构分配的账号与密码</p>
              {expired ? <p className="font-body text-body-md text-light-on-surface-variant mb-4" role="status">当前登录已过期或已退出，请重新登录</p> : null}
              {asked ? <p className="font-body text-body-md text-light-on-surface-variant mb-4" role="status">请先登录，登录后会打开您要去的页面</p> : null}
              <form className="flex flex-col gap-5" autoComplete={studentSignedOut ? "off" : "on"} method="post" action="/api/login" onSubmit={onSubmit}>
                <label className="font-label text-label-md text-light-on-surface" htmlFor="login-username">
                  账号
                  <input id="login-username" className={loginField + " mt-2"} name="username" autoComplete={studentSignedOut ? "off" : "username"} value={username} onChange={(event) => setUsername(event.target.value)} placeholder="请输入机构分配的账号" />
                </label>
                <label className="font-label text-label-md text-light-on-surface" htmlFor="login-password">
                  密码
                  <span className="relative block w-full mt-2">
                    <input id="login-password" className={loginField + " pr-10"} name="password" autoComplete="current-password" type={shown ? "text" : "password"} value={secret} onChange={(event) => setSecret(event.target.value)} placeholder="请输入密码" style={{ paddingRight: "2.5rem" }} />
                    <button type="button" className="absolute inset-y-0 right-0 px-3 flex items-center text-light-on-surface-variant" aria-label={shown ? "隐藏密码" : "显示密码"} onClick={() => setShown((value) => !value)}>
                      <Icon name={shown ? "eye-off" : "eye"} />
                    </button>
                  </span>
                </label>
                <label className="inline-flex items-center gap-2 font-body text-body-sm text-light-on-surface-variant" htmlFor="remember-account">
                  <input id="remember-account" name="remember" type="checkbox" className="w-4 h-4" checked={remember} onChange={onRemember} />
                  记住账号
                </label>
                <button type="submit" className={btnWide}>登录进入工作台</button>
              </form>
              {error && (
                <p className="font-body text-body-md text-light-error mt-4" role="alert">
                  {error.code === "unauthenticated" ? "账号或密码不正确" : reasonText(error, "登录没有完成，请稍后再试")}
                </p>
              )}
            </div>
          </section>
        </div>
      </div>
      <footer className="w-full py-4 text-center">
        <p className="font-label text-label-sm text-light-on-surface-variant/60 opacity-75">Copyright © 2025-2026 Harbin Guangshu Technology Development Co., Ltd. All rights reserved.</p>
      </footer>
    </main>
  );
}
