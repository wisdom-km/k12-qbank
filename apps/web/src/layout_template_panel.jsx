import { useEffect, useState } from "react";
import { call, getSession } from "./auth.js";

const FIELDS = [
  ["page_width", "纸张宽"],
  ["page_height", "纸张高"],
  ["margin_left", "左边距"],
  ["margin_right", "右边距"],
  ["margin_top", "上边距"],
  ["margin_bottom", "下边距"],
  ["font_size", "正文字号"],
  ["line_height", "行高"],
  ["item_gap", "题间距"],
  ["box_top_gap", "框顶间距"],
  ["header_x", "页眉 x"],
  ["header_y", "页眉 y"],
  ["header_font_size", "页眉字号"],
  ["qr_x", "二维码 x"],
  ["qr_y", "二维码 y"],
  ["qr_module", "二维码模块"],
  ["qr_quiet_modules", "二维码静区"],
  ["mark_size", "定位块大小"],
  ["mark_inset", "定位块边距"],
  ["letter_width", "letter 宽"],
  ["letter_height", "letter 高"],
  ["blank_width", "blank 宽"],
  ["blank_height", "blank 高"],
  ["blank_gap", "blank 间距"],
  ["small_height", "small 高度"],
  ["medium_height", "medium 高度"],
  ["large_height", "large 高度"],
];

const EMPTY = Object.fromEntries(FIELDS.map(([key]) => [key, ""]));

export function LayoutTemplatePanel() {
  const [rows, setRows] = useState([]);
  const [items, setItems] = useState([]);
  const [picked, setPicked] = useState([]);
  const [selected, setSelected] = useState("builtin-default");
  const [name, setName] = useState("系统默认 A4");
  const [form, setForm] = useState(EMPTY);
  const [previewUrl, setPreviewUrl] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  function replacePreview(next) {
    setPreviewUrl((current) => {
      if (current) URL.revokeObjectURL(current);
      return next;
    });
  }

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  useEffect(() => {
    let live = true;
    Promise.all([call("/api/admin/layout/templates"), call("/api/catalog")])
      .then(([listed, catalog]) => {
        if (!live) return;
        const templates = Array.isArray(listed.templates) ? listed.templates : [];
        const questions = Array.isArray(catalog.items) ? catalog.items : [];
        setRows(templates);
        setItems(questions);
        setPicked(questions.slice(0, 3).map((row) => row.question_version_id).filter(Boolean));
        const current = templates.find((row) => row.is_default) || templates[0];
        if (current) applyRow(current, setSelected, setName, setForm);
        setError(null);
      })
      .catch((reason) => {
        if (live) setError(reason);
      });
    return () => {
      live = false;
    };
  }, []);

  async function reload(prefer) {
    const listed = await call("/api/admin/layout/templates");
    const templates = Array.isArray(listed.templates) ? listed.templates : [];
    setRows(templates);
    const current = templates.find((row) => row.template_id === prefer) || templates.find((row) => row.is_default);
    if (current) applyRow(current, setSelected, setName, setForm);
    return templates;
  }

  function choose(row) {
    replacePreview("");
    setNotice("");
    setError(null);
    applyRow(row, setSelected, setName, setForm);
  }

  function copyNew() {
    setSelected("");
    setName((current) => (current + " 副本").slice(0, 64));
    setNotice("未保存的新模板");
    setError(null);
  }

  async function save() {
    setError(null);
    setNotice("");
    const draft = draftParams(form);
    if (draft.error) {
      setError(draft.error);
      return;
    }
    const updating = Boolean(selected && selected !== "builtin-default");
    const current = rows.find((row) => row.template_id === selected);
    const body = JSON.stringify({
      name,
      params: draft.value,
      is_default: updating ? Boolean(current && current.is_default) : false,
    });
    setBusy(true);
    try {
      const path = selected && selected !== "builtin-default" ? "/api/admin/layout/templates/" + selected : "/api/admin/layout/templates";
      const method = selected && selected !== "builtin-default" ? "PUT" : "POST";
      const saved = await call(path, { method, body });
      setNotice("已保存 " + saved.template_id);
      await reload(saved.template_id);
    } catch (reason) {
      setError(reason);
    } finally {
      setBusy(false);
    }
  }

  async function makeDefault() {
    if (!selected) return;
    setError(null);
    setNotice("");
    setBusy(true);
    try {
      await call("/api/admin/layout/templates/" + selected + "/default", { method: "POST", body: "{}" });
      setNotice("已设为默认");
      await reload(selected);
    } catch (reason) {
      setError(reason);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!selected || selected === "builtin-default") return;
    setError(null);
    setNotice("");
    setBusy(true);
    try {
      await call("/api/admin/layout/templates/" + selected, { method: "DELETE" });
      setNotice("已删除");
      replacePreview("");
      await reload("");
    } catch (reason) {
      setError(reason);
    } finally {
      setBusy(false);
    }
  }

  async function preview() {
    setError(null);
    setNotice("");
    const ids = picked.filter(Boolean).slice(0, 3);
    if (!ids.length || ids.length > 3) {
      setError(Object.assign(new Error("请选择 1 到 3 道题"), { code: "validation_failed" }));
      return;
    }
    const draft = draftParams(form);
    if (draft.error) {
      setError(draft.error);
      return;
    }
    setBusy(true);
    try {
      const session = getSession();
      const headers = { "Content-Type": "application/json", Accept: "application/pdf" };
      if (session && session.csrf_token) headers["X-K12-CSRF"] = session.csrf_token;
      const response = await fetch("/api/admin/layout/preview", {
        method: "POST",
        credentials: "same-origin",
        headers,
        body: JSON.stringify({ question_version_ids: ids, draft_params: draft.value }),
      });
      if (!response.ok) {
        const failed = await response.json().catch(() => ({}));
        const reason = new Error(failed.message || "请求被拒绝");
        reason.code = failed.code || "refused";
        throw reason;
      }
      const url = URL.createObjectURL(await response.blob());
      replacePreview(url);
      setNotice("预览未保存");
    } catch (reason) {
      setError(reason);
    } finally {
      setBusy(false);
    }
  }

  function toggle(id) {
    setPicked((current) => {
      if (current.includes(id)) return current.filter((item) => item !== id);
      if (current.length >= 3) return current;
      return current.concat(id);
    });
  }

  const current = rows.find((row) => row.template_id === selected);
  const locked = !selected || selected === "builtin-default" || (current && current.is_default);

  return (
    <section>
      <h2>卷面模板</h2>
      {notice && <p className="note">{notice}</p>}
      {error && (
        <p className="error">
          {error.code}：{error.message}
        </p>
      )}
      <ul>
        {rows.map((row) => (
          <li key={row.template_id}>
            <button type="button" onClick={() => choose(row)}>
              {row.name}
              {row.is_default ? "（当前默认）" : ""}
            </button>
          </li>
        ))}
      </ul>
      <label>
        模板名称
        <input name="template-name" value={name} onChange={(event) => setName(event.target.value)} />
      </label>
      <div className="template-fields">
        {FIELDS.map(([key, label]) => (
          <label key={key}>
            {label}
            <input
              name={"template-" + key}
              value={form[key]}
              onChange={(event) => setForm((current) => ({ ...current, [key]: event.target.value }))}
            />
          </label>
        ))}
      </div>
      <fieldset>
        <legend>样例题</legend>
        {items.map((row) => (
          <label key={row.question_version_id}>
            <input
              type="checkbox"
              checked={picked.includes(row.question_version_id)}
              onChange={() => toggle(row.question_version_id)}
            />
            {row.question_version_id}
          </label>
        ))}
      </fieldset>
      <button type="button" onClick={copyNew} disabled={busy}>
        基于当前复制新建
      </button>
      <button type="button" onClick={preview} disabled={busy}>
        预览模板 PDF
      </button>
      <button type="button" onClick={save} disabled={busy}>
        保存模板
      </button>
      <button type="button" onClick={makeDefault} disabled={busy || !selected}>
        设为默认
      </button>
      <button type="button" onClick={remove} disabled={busy || locked}>
        删除模板
      </button>
      {previewUrl && (
        <div>
          <p>
            <a href={previewUrl} target="_blank" rel="noreferrer">
              新标签页打开预览
            </a>
          </p>
          <iframe title="模板预览" src={previewUrl} />
        </div>
      )}
    </section>
  );
}

function applyRow(row, setSelected, setName, setForm) {
  setSelected(row.template_id);
  setName(row.name || "");
  const next = { ...EMPTY };
  const params = row.params || {};
  for (const [key] of FIELDS) {
    if (params[key] === undefined || params[key] === null) next[key] = "";
    else next[key] = String(params[key]);
  }
  setForm(next);
}

function draftParams(form) {
  const params = {};
  for (const [key] of FIELDS) {
    const text = String(form[key] ?? "").trim();
    if ((key === "qr_x" || key === "qr_y") && text === "") continue;
    if (text === "") {
      return { error: Object.assign(new Error(key + " 不能为空"), { code: "validation_failed" }) };
    }
    const value = Number(text);
    if (!Number.isFinite(value)) {
      return { error: Object.assign(new Error(key + " 不是数字"), { code: "validation_failed" }) };
    }
    params[key] = key === "qr_quiet_modules" ? Math.trunc(value) : value;
  }
  return { value: params };
}
