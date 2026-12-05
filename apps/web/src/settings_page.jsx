import { useEffect, useState, useSyncExternalStore } from "react";
import { Link, useNavigate } from "react-router-dom";
import { call, getSession, logout, subscribe } from "./auth.js";
import { getBranding, loadBranding, resetLogo, saveBranding, subscribeBranding, uploadLogo } from "./branding.js";
import { Icon } from "./icons.jsx";
import { getDensity, getTheme, setDensity, setTheme } from "./preferences.js";
import { AcademicPanel } from "./academic_panel.jsx";
import { SlotBoard } from "./settings_slots.jsx";

const NAV_ON = "text-left px-gutter-sm py-gutter-xs rounded bg-light-surface-container text-light-on-surface font-label text-label-lg";
const NAV_OFF = "text-left px-gutter-sm py-gutter-xs rounded text-light-on-surface-variant hover:bg-light-surface-container font-body text-body-md";
const THEME_ON = "text-left p-gutter-md rounded-lg border-2 border-light-primary bg-light-surface-container-low flex flex-col gap-gutter-xs";
const THEME_OFF = "text-left p-gutter-md rounded-lg border border-light-outline-variant bg-light-surface-container-lowest flex flex-col gap-gutter-xs hover:bg-light-surface-container-low";
const PRIMARY = "px-gutter-md py-gutter-xs rounded bg-light-primary text-light-on-primary font-label text-label-md whitespace-nowrap";
const QUIET = "px-gutter-md py-gutter-xs rounded bg-light-surface-container border border-light-outline-variant text-light-on-surface font-label text-label-md cursor-pointer whitespace-nowrap";
const GHOST = "px-gutter-sm py-gutter-xs rounded text-light-on-surface-variant hover:bg-light-surface-container font-label text-label-md whitespace-nowrap";
const DANGER = "px-gutter-md py-gutter-xs rounded bg-light-error-container text-light-on-error-container font-label text-label-md whitespace-nowrap";
const FIELD = "px-gutter-sm py-gutter-xs rounded bg-light-surface-container-low border border-light-outline-variant font-body text-body-md text-light-on-surface w-48";
const KPI = "p-gutter-md rounded-lg bg-light-surface-container-low border border-light-outline-variant flex flex-col gap-gutter-xs";
const TABS = [
  { id: "api", label: "机构共享 AI 接口", title: "机构共享 AI 接口", subtitle: "由机构管理员统一接入并分配模型能力，全校老师端与移动端拍照识题、AI 批改共用此通道。" },
  { id: "general", label: "常规与外观", title: "常规与外观", subtitle: "配色和画面密度只保存在这台浏览器上。" },
  { id: "org", label: "机构品牌设置", title: "机构品牌设置", subtitle: "名称、标语和 Logo 保存后，登录页和左上角会一起更新。" },
  { id: "account", label: "账号与角色切换", title: "账号与角色切换", subtitle: "当前登录账号与角色。" },
];
const THEMES = [
  { id: "blue", name: "经典系统蓝", note: "默认 Apple HIG 配色", swatch: "w-5 h-5 rounded-full bg-[#004E9F]" },
  { id: "green", name: "护眼墨绿", note: "长时间阅卷更柔和", swatch: "w-5 h-5 rounded-full bg-success" },
  { id: "amber", name: "暖纸琥珀", note: "接近纸质练习册", swatch: "w-5 h-5 rounded-full bg-warning" },
];

export function SettingsPage() {
  const navigate = useNavigate();
  const session = useSyncExternalStore(subscribe, getSession, getSession);
  const brand = useSyncExternalStore(subscribeBranding, getBranding, getBranding);
  const admin = Boolean(session && session.role === "admin");
  const [active, setActive] = useState("api");
  const [status, setStatus] = useState(null);
  const [probe, setProbe] = useState(null);
  const [name, setName] = useState(brand.org_name);
  const [slogan, setSlogan] = useState(brand.org_slogan);
  const [theme, setThemeState] = useState(getTheme());
  const [density, setDensityState] = useState(getDensity());
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    loadBranding();
    let live = true;
    call("/api/ai/status")
      .then((body) => {
        if (live) setStatus(body);
      })
      .catch(() => {
        if (live) setStatus(null);
      });
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    setName(brand.org_name);
    setSlogan(brand.org_slogan);
  }, [brand.org_name, brand.org_slogan, brand.updated_at]);

  const section = TABS.find((item) => item.id === active) || TABS[0];
  const initial = String((session && session.display_name) || "?").trim().slice(0, 1) || "?";
  const role = session && session.role === "admin" ? "管理员" : "老师";

  async function onSaveName() {
    await persist(name, slogan);
  }

  async function onSaveSlogan() {
    await persist(name, slogan);
  }

  async function persist(nextName, nextSlogan) {
    setError("");
    setNotice("");
    const trimmed = String(nextName || "").trim();
    if (trimmed.length < 1 || trimmed.length > 40) {
      setError("名称需要 1 到 40 个字");
      return;
    }
    if (String(nextSlogan || "").trim().length > 80) {
      setError("标语最多 80 个字");
      return;
    }
    try {
      await saveBranding(trimmed, String(nextSlogan || "").trim());
      setNotice("机构品牌已保存");
    } catch (reason) {
      setError(reason.message || "保存失败");
    }
  }

  async function onLogo(event) {
    const file = event.target.files && event.target.files[0];
    event.target.value = "";
    if (!file) return;
    setError("");
    setNotice("");
    const mime = file.type === "image/jpg" ? "image/jpeg" : file.type;
    if (!["image/png", "image/jpeg", "image/webp"].includes(mime)) {
      setError("只支持 PNG、JPEG、WebP");
      return;
    }
    if (file.size > 512 * 1024) {
      setError("Logo 不能超过 512KB");
      return;
    }
    try {
      const bytes = await file.arrayBuffer();
      await uploadLogo(bytes, mime);
      setNotice("Logo 已更新");
    } catch (reason) {
      setError(reason.message || "上传失败");
    }
  }

  async function onResetLogo() {
    setError("");
    setNotice("");
    try {
      await resetLogo();
      setNotice("已恢复默认图标");
    } catch (reason) {
      setError(reason.message || "恢复失败");
    }
  }

  async function onProbe() {
    setError("");
    setProbe(null);
    try {
      const body = await call("/api/admin/ai/test-connection", { method: "POST", body: "{}" });
      setProbe(body);
    } catch (reason) {
      setProbe({ ok: false, message: reason.message || "测试失败", latency_ms: null });
    }
  }

  async function onLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  return (
    <div className="bg-light-surface w-full min-h-screen">
      <section role="region" aria-label="系统设置" className="w-full max-w-[1440px] mx-auto bg-light-surface-container-lowest border border-light-outline-variant rounded-xl overflow-hidden grid grid-cols-1 lg:grid-cols-[220px_minmax(0,1fr)]">
        <nav aria-label="设置二级菜单" className="bg-light-surface-container-low border-r border-light-outline-variant p-gutter-md flex flex-col gap-gutter-md">
          <div className="flex flex-col gap-gutter-xs">
            <span className="px-gutter-sm pb-gutter-xs font-label text-label-md text-light-on-surface-variant">设置</span>
            {TABS.map((item) => (
              <button key={item.id} type="button" data-settings-tab={item.id} className={active === item.id ? NAV_ON : NAV_OFF} onClick={() => setActive(item.id)}>
                {item.label}
              </button>
            ))}
          </div>
        </nav>
        <div className="p-gutter-lg flex flex-col gap-gutter-lg bg-light-surface-container-lowest">
          <header className="flex items-start justify-between gap-gutter-md">
            <div className="flex flex-col gap-gutter-xs">
              <h1 id="settings-heading" className="font-headline text-headline-md text-light-on-surface">{section.title}</h1>
              <p id="settings-subtitle" className="font-body text-body-md text-light-on-surface-variant">{section.subtitle}</p>
            </div>
            <Link to="/" aria-label="关闭设置" className="w-8 h-8 rounded-full bg-light-surface-container-low text-light-on-surface-variant flex items-center justify-center hover:bg-light-surface-container shrink-0">
              <Icon name="close" />
            </Link>
          </header>
          {active === "api" ? <AiSection status={status} probe={probe} admin={admin} onProbe={onProbe} /> : null}
          {active === "general" ? <GeneralSection theme={theme} density={density} onTheme={(id) => { setTheme(id); setThemeState(id); }} onDensity={(id) => { setDensity(id); setDensityState(id); }} /> : null}
          {active === "org" ? <OrgSection admin={admin} brand={brand} name={name} slogan={slogan} setName={setName} setSlogan={setSlogan} onSaveName={onSaveName} onSaveSlogan={onSaveSlogan} onLogo={onLogo} onResetLogo={onResetLogo} /> : null}
          {active === "org" && admin ? <AcademicPanel /> : null}
          {active === "account" ? <AccountSection session={session} initial={initial} role={role} onLogout={onLogout} /> : null}
          {notice ? <p className="font-body text-body-md text-success">{notice}</p> : null}
          {error ? <p className="font-body text-body-md text-light-error">{error}</p> : null}
        </div>
      </section>
    </div>
  );
}

function AiSection({ status, probe, admin, onProbe }) {
  const configured = Boolean(status && status.configured);
  const dot = configured ? "w-2 h-2 rounded-full bg-success" : "w-2 h-2 rounded-full bg-light-outline";
  const channel = probe && probe.ok && probe.latency_ms != null
    ? "已连通 · " + probe.latency_ms + "ms"
    : (configured ? "已连通" : "未配置");
  const used = status ? String(status.used_today) + " / " + String(status.daily_limit) : "—";
  const provider = configured && status.provider === "volcengine" ? "火山引擎方舟" : "未配置";
  const hosted = status && status.live_channel === "web_slot"
    ? "当前使用已启用的网页配置槽位（网页不回显密钥）"
    : status && status.key_managed_by === "server_env"
      ? "当前使用环境变量通道（网页不回显密钥）"
      : "服务端尚未配置 AI 通道环境变量";
  const modelNote = status && status.live_channel === "web_slot"
    ? "当前模型来自已启用的网页配置槽位，管理员可在下方槽位切换。"
    : status && status.live_channel === "env"
      ? "当前使用环境变量通道。启用网页槽位后改走网页配置。"
      : "启用网页槽位或配置环境变量后即可使用。";
  return (
    <div id="section-api" className="flex flex-col gap-gutter-sm">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-gutter-sm">
        <div className={KPI}>
          <span className="font-label text-label-sm text-light-on-surface-variant">通道状态</span>
          <span className={configured ? "font-title text-title-md text-success flex items-center gap-1" : "font-title text-title-md text-light-on-surface-variant flex items-center gap-1"}>
            <span className={dot} />
            <span>{channel}</span>
          </span>
        </div>
        <div className={KPI}>
          <span className="font-label text-label-sm text-light-on-surface-variant">今日全校调用</span>
          <span className="font-mono text-mono-md text-light-on-surface tabular-nums">{used}</span>
        </div>
        <div className={KPI}>
          <span className="font-label text-label-sm text-light-on-surface-variant">服务供应商</span>
          <span className="font-title text-title-md text-light-on-surface">{provider}</span>
        </div>
        <div className={KPI}>
          <span className="font-label text-label-sm text-light-on-surface-variant">加密密钥</span>
          <span className="font-title text-title-md text-light-on-surface">{admin ? "见下方槽位" : "由机构管理员统一维护"}</span>
        </div>
      </div>
      <div className="border border-light-outline-variant rounded-lg divide-y divide-light-outline-variant">
        <Row title="当前识别模型" note={modelNote} value={status && status.model ? status.model : "未配置"} />
        <Row title="置信度阈值" note="只读。低于该值的识别建议留给老师确认。" value={status ? String(status.confidence_threshold) : "—"} />
        <div className="p-gutter-md flex flex-wrap items-center justify-between gap-gutter-md">
          <div className="flex flex-col">
            <span className="font-title text-title-md text-light-on-surface">机构共享 API 密钥</span>
            <span className="font-label text-label-md text-light-on-surface-variant">{hosted}</span>
          </div>
          {admin ? (
            <button type="button" className={PRIMARY} onClick={onProbe}>测试连通性</button>
          ) : (
            <span className="font-label text-label-md text-light-on-surface-variant">由机构管理员统一维护</span>
          )}
        </div>
        {probe ? (
          <p className="px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface" data-ai-probe>
            {probe.message}{probe.latency_ms != null ? " · " + probe.latency_ms + " ms" : ""}
          </p>
        ) : null}
      </div>
      {admin ? <SlotBoard /> : null}
    </div>
  );
}

function Row({ title, note, value }) {
  return (
    <div className="p-gutter-md flex flex-wrap items-center justify-between gap-gutter-md">
      <div className="flex flex-col">
        <span className="font-title text-title-md text-light-on-surface">{title}</span>
        <span className="font-label text-label-md text-light-on-surface-variant">{note}</span>
      </div>
      <span className="px-gutter-sm py-gutter-xs rounded bg-light-surface-container border border-light-outline-variant font-mono text-mono-sm text-light-on-surface">{value}</span>
    </div>
  );
}

function GeneralSection({ theme, density, onTheme, onDensity }) {
  return (
    <div id="section-general" className="flex flex-col gap-gutter-sm pt-gutter-sm border-t border-light-outline-variant">
      <span className="font-title text-title-md text-light-on-surface">常规与外观</span>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-gutter-sm">
        {THEMES.map((item) => (
          <button key={item.id} type="button" data-theme-pick={item.id} className={theme === item.id ? THEME_ON : THEME_OFF} onClick={() => onTheme(item.id)}>
            <span className={item.swatch} />
            <span className="font-title text-title-md text-light-on-surface">{item.name}</span>
            <span className="font-label text-label-md text-light-on-surface-variant">{item.note}</span>
          </button>
        ))}
      </div>
      <div className="border border-light-outline-variant rounded-lg p-gutter-md flex items-center justify-between gap-gutter-md">
        <div className="flex flex-col">
          <span className="font-title text-title-md text-light-on-surface">画面密度与屏幕适配</span>
          <span className="font-label text-label-md text-light-on-surface-variant">控制题库列表与批改工作台的卡片间距</span>
        </div>
        <select aria-label="画面密度" className={FIELD} value={density} onChange={(event) => onDensity(event.target.value)}>
          <option value="comfortable">标准舒适</option>
          <option value="compact">紧凑高密度</option>
          <option value="large">触控大字</option>
        </select>
      </div>
      <div className="border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-xs">
        <span className="font-title text-title-md text-light-on-surface">纸卷打印防坑提示</span>
        <p className="font-body text-body-md text-light-on-surface-variant">打印请选实际大小（100%）。不要勾选“缩放以适应纸张”。二维码和定位块要完整留在页内，避免裁切。</p>
      </div>
    </div>
  );
}

function OrgSection({ admin, brand, name, slogan, setName, setSlogan, onSaveName, onSaveSlogan, onLogo, onResetLogo }) {
  return (
    <div id="section-org" className="flex flex-col gap-gutter-xs pt-gutter-sm border-t border-light-outline-variant">
      <span className="font-title text-title-md text-light-on-surface">机构品牌设置</span>
      {admin ? null : <span className="font-label text-label-md text-light-on-surface-variant">由机构管理员统一维护</span>}
      <div className="border border-light-outline-variant rounded-lg divide-y divide-light-outline-variant">
        <div className="p-gutter-md flex flex-wrap items-center justify-between gap-gutter-md">
          <div className="flex flex-col">
            <span className="font-title text-title-md text-light-on-surface">当前机构名称</span>
            <span className="font-label text-label-md text-light-on-surface-variant">保存后全端左上角与登录页均显示此名称</span>
          </div>
          <div className="flex items-center gap-gutter-xs">
            <input aria-label="当前机构名称" className={FIELD} value={name} readOnly={!admin} onChange={(event) => setName(event.target.value)} />
            {admin ? <button type="button" className={PRIMARY} onClick={onSaveName}>保存名称</button> : null}
          </div>
        </div>
        <div className="p-gutter-md flex flex-wrap items-center justify-between gap-gutter-md">
          <div className="flex items-center gap-gutter-sm">
            <div data-org-logo className="w-9 h-9 rounded bg-light-primary text-light-on-primary flex items-center justify-center shrink-0 overflow-hidden">
              {brand.has_logo ? <img src={brand.logo_url} alt="机构 Logo" className="w-full h-full object-cover" /> : <Icon name="image" />}
            </div>
            <div className="flex flex-col">
              <span className="font-title text-title-md text-light-on-surface">机构 Logo</span>
              <span className="font-label text-label-md text-light-on-surface-variant">支持 PNG / JPG / WebP，不超过 512KB</span>
            </div>
          </div>
          {admin ? (
            <div className="flex items-center gap-gutter-xs">
              <label className={QUIET}>
                上传 Logo
                <input id="org-logo-input" type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={onLogo} />
              </label>
              <button type="button" className={GHOST} onClick={onResetLogo}>恢复默认</button>
            </div>
          ) : null}
        </div>
        <div className="p-gutter-md flex flex-wrap items-center justify-between gap-gutter-md">
          <div className="flex flex-col">
            <span className="font-title text-title-md text-light-on-surface">机构 Slogan</span>
            <span className="font-label text-label-md text-light-on-surface-variant">展示在左上角机构名称下方及登录页品牌区</span>
          </div>
          <div className="flex items-center gap-gutter-xs">
            <input aria-label="机构 Slogan" className={FIELD} value={slogan} readOnly={!admin} onChange={(event) => setSlogan(event.target.value)} />
            {admin ? <button type="button" className={PRIMARY} onClick={onSaveSlogan}>保存标语</button> : null}
          </div>
        </div>
      </div>
    </div>
  );
}

function AccountSection({ session, initial, role, onLogout }) {
  const admin = Boolean(session && session.role === "admin");
  return (
    <div id="section-account" className="flex flex-col gap-gutter-xs pt-gutter-sm border-t border-light-outline-variant">
      <span className="font-title text-title-md text-light-on-surface">账号与角色切换</span>
      <div className="border border-light-outline-variant rounded-lg divide-y divide-light-outline-variant">
        <div className="p-gutter-md flex flex-wrap items-center justify-between gap-gutter-md">
          <div className="flex items-center gap-gutter-sm">
            <span className="w-9 h-9 rounded-full bg-light-primary text-light-on-primary font-title text-title-md flex items-center justify-center shrink-0">{initial}</span>
            <div className="flex flex-col">
              <span className="font-title text-title-md text-light-on-surface">{session ? session.display_name : ""}</span>
              <span className="font-mono text-mono-sm text-light-on-surface-variant">{role}</span>
            </div>
          </div>
          <div className="flex items-center gap-gutter-xs">
            <Link to="/account" className={QUIET}>修改密码</Link>
            {admin ? <Link to="/admin" className={QUIET}>进入管理台</Link> : null}
            <button type="button" className={DANGER} onClick={onLogout}>退出登录</button>
          </div>
        </div>
      </div>
    </div>
  );
}
