import { useEffect, useState } from "react";
import { call } from "./auth.js";
import { Icon } from "./icons.jsx";

const PROVIDERS = [
  ["volcengine", "火山引擎"],
  ["openai_compatible", "OpenAI 兼容"],
  ["dashscope", "通义"],
  ["deepseek", "DeepSeek"],
  ["custom", "自定义"],
];
const FIELD = "px-gutter-sm py-gutter-xs rounded bg-light-surface-container-low border border-light-outline-variant font-body text-body-md text-light-on-surface w-full";
const PRIMARY = "inline-flex items-center gap-gutter-xs px-gutter-md py-gutter-xs rounded bg-light-primary text-light-on-primary font-label text-label-md whitespace-nowrap";
const QUIET = "inline-flex items-center gap-gutter-xs px-gutter-md py-gutter-xs rounded bg-light-surface-container border border-light-outline-variant text-light-on-surface font-label text-label-md whitespace-nowrap";

export function SlotBoard() {
  const [doc, setDoc] = useState(null);
  const [fault, setFault] = useState("");

  async function reload() {
    const body = await call("/api/admin/ai/slots");
    setDoc(body);
    setFault("");
    return body;
  }

  useEffect(() => {
    let live = true;
    call("/api/admin/ai/slots")
      .then((body) => {
        if (live) setDoc(body);
      })
      .catch((reason) => {
        if (live) setFault(reason.message || "槽位读取失败");
      });
    return () => {
      live = false;
    };
  }, []);

  if (fault && !doc) return <p className="font-body text-body-md text-light-error">{fault}</p>;
  if (!doc) return <p className="font-body text-body-md text-light-on-surface-variant">正在读取槽位…</p>;
  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-gutter-md" data-ai-slots>
      <p className="font-body text-body-md text-light-on-surface-variant">
        加密密钥：{encryptionText(doc)}
        {doc.key_encryption_message ? "。" + doc.key_encryption_message : ""}
      </p>
      {(doc.slots || []).map((slot) => (
        <SlotCard key={slot.slot_key} slot={slot} onSaved={reload} />
      ))}
    </div>
  );
}

export function encryptionText(doc) {
  if (!doc) return "待配置";
  if (doc.key_encryption_mode === "configured") return "已就绪";
  if (doc.key_encryption_mode === "dev_ephemeral") return "开发临时密钥";
  return "未就绪";
}

function SlotCard({ slot, onSaved }) {
  const [draft, setDraft] = useState(() => fromSlot(slot));
  const [secret, setSecret] = useState("");
  const [clearKey, setClearKey] = useState(false);
  const [note, setNote] = useState("");
  const [bad, setBad] = useState("");
  const vision = slot.slot_key === "vision_grading";

  useEffect(() => {
    setDraft(fromSlot(slot));
    setSecret("");
    setClearKey(false);
  }, [slot]);

  function setField(key) {
    return (event) => setDraft((current) => ({ ...current, [key]: event.target.value }));
  }

  async function onSave() {
    setNote("");
    setBad("");
    const body = {
      enabled: draft.enabled,
      provider: draft.provider,
      base_url: draft.base_url.trim(),
      model_name: draft.model_name.trim(),
      key_mode: vision ? "independent" : draft.key_mode,
      api_key: secret,
      clear_key: clearKey,
      timeout_sec: Number(draft.timeout_sec),
      confidence_threshold: vision && draft.confidence_threshold !== "" ? Number(draft.confidence_threshold) : null,
    };
    try {
      await call("/api/admin/ai/slots/" + slot.slot_key, { method: "PUT", body: JSON.stringify(body) });
      setSecret("");
      setClearKey(false);
      await onSaved();
      setNote("配置已保存");
    } catch (reason) {
      setBad(reason.message || "保存失败");
    }
  }

  async function onTest() {
    setNote("");
    setBad("");
    try {
      const body = await call("/api/admin/ai/slots/" + slot.slot_key + "/test", { method: "POST", body: "{}" });
      if (body.ok) setNote(body.message || "连通正常");
      else setBad(body.message || "连通失败");
    } catch (reason) {
      setBad(reason.message || "连通失败");
    }
  }

  const placeholder = slot.has_key ? "已保存（" + slot.api_key_hint + "），留空不修改" : "填写 API Key";
  return (
    <article className="border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-sm" data-slot={slot.slot_key}>
      <header className="flex flex-wrap items-center justify-between gap-gutter-sm">
        <div>
          <h2 className="font-title text-title-md text-light-on-surface">{slot.title}</h2>
          <p className="font-label text-label-md text-light-on-surface-variant">
            {slot.ready ? "已就绪 · " + (slot.source === "env" ? "环境变量" : "已保存配置") : "待配置"}
            {slot.api_key_hint ? " · " + slot.api_key_hint : ""}
          </p>
        </div>
        <label className="font-label text-label-md text-light-on-surface">
          <input type="checkbox" checked={draft.enabled} onChange={(event) => setDraft((current) => ({ ...current, enabled: event.target.checked }))} />
          启用
        </label>
      </header>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm">
        <label className="font-label text-label-md text-light-on-surface">供应商
          <select aria-label={slot.title + " 供应商"} className={FIELD} value={draft.provider} onChange={setField("provider")}>
            {PROVIDERS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </select>
        </label>
        <label className="font-label text-label-md text-light-on-surface">模型名
          <input aria-label={slot.title + " 模型名"} className={FIELD} value={draft.model_name} onChange={setField("model_name")} />
        </label>
      </div>
      <label className="font-label text-label-md text-light-on-surface">接口地址
        <input aria-label={slot.title + " 接口地址"} className={FIELD} value={draft.base_url} onChange={setField("base_url")} />
      </label>
      {vision ? (
        <p className="font-body text-body-md text-light-on-surface">主槽位使用独立 API Key</p>
      ) : (
        <div className="flex flex-wrap gap-gutter-sm">
          <button type="button" className={draft.key_mode === "inherit_primary" ? PRIMARY : QUIET} onClick={() => setDraft((current) => ({ ...current, key_mode: "inherit_primary" }))}>共用主通道 API Key</button>
          <button type="button" className={draft.key_mode === "independent" ? PRIMARY : QUIET} onClick={() => setDraft((current) => ({ ...current, key_mode: "independent" }))}>独立填写跨平台 API Key</button>
        </div>
      )}
      {vision || draft.key_mode !== "inherit_primary" ? (
        <label className="font-label text-label-md text-light-on-surface">API Key
          <input aria-label={slot.title + " API Key"} className={FIELD} type="password" autoComplete="off" value={secret} placeholder={placeholder} onChange={(event) => setSecret(event.target.value)} />
        </label>
      ) : null}
      {slot.has_key ? (
        <label className="font-label text-label-md text-light-on-surface">
          <input type="checkbox" checked={clearKey} onChange={(event) => setClearKey(event.target.checked)} />
          清除已存密钥
        </label>
      ) : null}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm">
        <label className="font-label text-label-md text-light-on-surface">超时（秒）
          <input aria-label={slot.title + " 超时"} className={FIELD} inputMode="numeric" value={draft.timeout_sec} onChange={setField("timeout_sec")} />
        </label>
        {vision ? (
          <label className="font-label text-label-md text-light-on-surface">置信度阈值
            <input aria-label="置信度阈值" className={FIELD} inputMode="decimal" value={draft.confidence_threshold} onChange={setField("confidence_threshold")} />
          </label>
        ) : null}
      </div>
      <div className="flex flex-wrap gap-gutter-sm">
        <button type="button" className={PRIMARY} onClick={onSave}>保存配置</button>
        <button type="button" className={QUIET} onClick={onTest}><Icon name="link" />测试连通</button>
      </div>
      {note ? <p className="font-body text-body-md text-success">{note}</p> : null}
      {bad ? <p className="font-body text-body-md text-light-error">{bad}</p> : null}
    </article>
  );
}

function fromSlot(slot) {
  return {
    enabled: Boolean(slot.enabled),
    provider: slot.provider || "openai_compatible",
    base_url: slot.base_url || "",
    model_name: slot.model_name || "",
    key_mode: slot.key_mode || "inherit_primary",
    timeout_sec: String(slot.timeout_sec || 30),
    confidence_threshold: slot.confidence_threshold == null ? "" : String(slot.confidence_threshold),
  };
}
