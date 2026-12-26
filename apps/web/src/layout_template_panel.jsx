import { useEffect, useRef, useState } from "react";
import { call, getSession } from "./auth.js";
import { LayoutCanvas } from "./layout_canvas.jsx";
import { LAYOUT_PRESETS, clampDragPatch, computePageGeometry, detectLayoutIssues, formatPtCm } from "./layout_canvas_math.js";
import { btnDangerOutline, btnOutline, btnPrimary, btnSoft, field } from "./ui_tone.js";
import { ErrorNote } from "./page_states.jsx";

function pdfFrameSrc(url) {
  if (!url) return "";
  if (String(url).includes("navpanes=0")) return url;
  return url + "#navpanes=0&view=Fit";
}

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

const SLIDER_GROUPS = [
  ["字号与间距", [
    ["font_size", "正文字号", 8, 24, 0.5],
    ["line_height", "行高", 8, 36, 0.5],
    ["item_gap", "题间距", 0, 40, 1],
    ["box_top_gap", "框顶间距", 0, 24, 1],
  ]],
  ["答题框尺寸", [
    ["blank_width", "blank 宽", 36, 240, 2],
    ["blank_height", "blank 高", 20, 80, 1],
    ["blank_gap", "blank 间距", 0, 40, 1],
    ["small_height", "small 高度", 36, 240, 2],
    ["medium_height", "medium 高度", 36, 360, 2],
    ["large_height", "large 高度", 36, 640, 4],
  ]],
  ["页眉与二维码", [
    ["header_font_size", "页眉字号", 9, 18, 0.5],
    ["qr_module", "二维码模块", 1.7, 3, 0.1],
  ]],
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
  const [autoOn, setAutoOn] = useState(true);
  const timerRef = useRef(0);
  const tokenRef = useRef(0);
  const autoRef = useRef(true);
  const previewUrlRef = useRef("");

  function replacePreview(next) {
    const previous = previewUrlRef.current;
    previewUrlRef.current = next;
    if (previous) URL.revokeObjectURL(previous);
    setPreviewUrl(next);
  }

  function dropPendingPreview() {
    window.clearTimeout(timerRef.current);
    tokenRef.current += 1;
    setBusy(false);
  }

  useEffect(() => () => {
    window.clearTimeout(timerRef.current);
    tokenRef.current += 1;
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
  }, []);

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
    dropPendingPreview();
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

  function applyForm(next, message) {
    setForm(next);
    setError(null);
    if (message) setNotice(message);
    schedulePreview(next);
  }

  function onSlider(key, raw) {
    const draft = draftParams(form);
    if (draft.error) {
      setError(draft.error);
      return;
    }
    applyForm(formFrom(clampDragPatch(draft.value, { [key]: Number(raw) })));
  }

  function applyPreset(preset) {
    applyForm(formFrom(preset.params), `已套用 ${preset.title}`);
  }

  function clearQr() {
    applyForm({ ...form, qr_x: "", qr_y: "" }, "二维码已回到右上角");
  }

  async function save() {
    window.clearTimeout(timerRef.current);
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
    window.clearTimeout(timerRef.current);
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
      dropPendingPreview();
      replacePreview("");
      await reload("");
    } catch (reason) {
      setError(reason);
    } finally {
      setBusy(false);
    }
  }

  function schedulePreview(snapshot) {
    if (!autoRef.current) return;
    window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => {
      void runPreview(snapshot, false);
    }, 500);
  }

  async function preview() {
    window.clearTimeout(timerRef.current);
    await runPreview(form, true);
  }

  async function runPreview(snapshot, manual) {
    setError(null);
    if (manual) setNotice("");
    const ids = picked.filter(Boolean).slice(0, 3);
    const draft = draftParams(snapshot);
    if (draft.error) {
      if (manual) setError(draft.error);
      return;
    }
    if (!manual && !detectLayoutIssues(draft.value).valid) return;
    if (!ids.length || ids.length > 3) {
      if (manual) setError(Object.assign(new Error("请选择 1 到 3 道题"), { code: "validation_failed" }));
      return;
    }
    const token = ++tokenRef.current;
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
      if (token !== tokenRef.current) return;
      if (!response.ok) {
        const failed = await response.json().catch(() => ({}));
        const reason = new Error(failed.message || "请求被拒绝");
        reason.code = failed.code || "refused";
        throw reason;
      }
      const url = URL.createObjectURL(await response.blob());
      if (token !== tokenRef.current) {
        URL.revokeObjectURL(url);
        return;
      }
      replacePreview(url);
      setNotice("预览未保存");
    } catch (reason) {
      if (token === tokenRef.current) setError(reason);
    } finally {
      if (token === tokenRef.current) setBusy(false);
    }
  }

  function toggle(id) {
    setPicked((current) => {
      if (current.includes(id)) return current.filter((item) => item !== id);
      if (current.length >= 3) return current;
      return current.concat(id);
    });
  }

  const draft = draftParams(form);
  const params = draft.error ? null : draft.value;
  const geometry = params ? computePageGeometry(params) : null;
  const guard = params ? detectLayoutIssues(params) : { valid: false, issues: [draft.error.message], badIds: new Set() };
  const current = rows.find((row) => row.template_id === selected);
  const locked = !selected || selected === "builtin-default" || (current && current.is_default);
  const qrAuto = !String(form.qr_x || "").trim() && !String(form.qr_y || "").trim();

  return (
    <section className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-lg flex flex-col gap-gutter-md">
      <h2>卷面模板</h2>
      {notice && <p className="note">{notice}</p>}
      {error && (
        <ErrorNote error={error} />
      )}
      <ul className="flex flex-wrap gap-gutter-sm list-none p-0 m-0">
        {rows.map((row) => (
          <li key={row.template_id}>
            <button type="button" className={row.template_id === selected ? "layout-chip active inline-flex items-center justify-center min-h-11 px-gutter-md rounded bg-light-primary text-light-on-primary font-label text-label-md" : "layout-chip inline-flex items-center justify-center min-h-11 px-gutter-md rounded border border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface font-label text-label-md"} onClick={() => choose(row)}>
              {row.name}
              {row.is_default ? "（当前默认）" : ""}
            </button>
          </li>
        ))}
      </ul>
      <label>
        模板名称
        <input className={field} name="template-name" value={name} onChange={(event) => setName(event.target.value)} />
      </label>
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-gutter-xs items-center">
        <span className="md:col-span-2 xl:col-span-3">快速预设：</span>
        {LAYOUT_PRESETS.map((preset) => (
          <button key={preset.id} type="button" className={btnSoft} onClick={() => applyPreset(preset)} disabled={busy}>
            {preset.title}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-gutter-sm">
        <button type="button" className={btnPrimary} onClick={save} disabled={busy}>
          保存模板
        </button>
        <button type="button" className={btnSoft} onClick={preview} disabled={busy}>
          预览模板 PDF
        </button>
        <button type="button" className={btnOutline} onClick={copyNew} disabled={busy}>
          基于当前复制新建
        </button>
        <button type="button" className={btnOutline} onClick={makeDefault} disabled={busy || !selected}>
          设为默认
        </button>
        <button type="button" className={btnDangerOutline} onClick={remove} disabled={busy || locked}>
          删除模板
        </button>
      </div>
      <div className="layout-studio w-full grid grid-cols-1 lg:grid-cols-2 gap-gutter-lg items-stretch mt-gutter-sm">
        <div className="flex flex-col gap-gutter-sm min-w-0 w-full">
          {geometry && (
            <LayoutCanvas
              params={params}
              geometry={geometry}
              badIds={guard.badIds}
              onChange={(next) => setForm(formFrom(next))}
              onCommit={(next) => applyForm(formFrom(next))}
            />
          )}
          <p className="flex flex-wrap items-center gap-gutter-sm">
            <button type="button" className={btnOutline} onClick={clearQr} disabled={busy || qrAuto}>
              恢复二维码自动右上角
            </button>
            <span>拖动页边距、页眉、二维码和答题框，松手后刷新预览。</span>
          </p>
          {guard.issues.length > 0 && (
            <div className="layout-issues bg-light-error-container text-light-error border border-light-error rounded p-gutter-sm">
              <ul>
                {guard.issues.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
        <div className="layout-preview-pane min-w-0 w-full flex flex-col gap-gutter-sm bg-light-surface-container rounded-md p-gutter-md border border-light-outline-variant/60">
          <label className="layout-check">
            <input
              type="checkbox"
              checked={autoOn}
              onChange={(event) => {
                autoRef.current = event.target.checked;
                setAutoOn(event.target.checked);
                if (!event.target.checked) window.clearTimeout(timerRef.current);
              }}
            />
            拖动/调整后自动刷新真实 PDF
          </label>
          <details className="sample-picker mt-gutter-sm border border-light-outline-variant rounded-md px-gutter-sm py-gutter-xs bg-light-surface-container-lowest">
            <summary>样例题（已选 {picked.length} / 3 题，点击切换）</summary>
            {picked.length >= 3 && <p className="layout-hint">最多同时预览 3 道样例题，请先取消勾选 1 道再选其他题</p>}
            {items.map((row) => (
              <label key={row.question_version_id}>
                <input
                  type="checkbox"
                  checked={picked.includes(row.question_version_id)}
                  disabled={picked.length >= 3 && !picked.includes(row.question_version_id)}
                  onChange={() => toggle(row.question_version_id)}
                />
                {row.question_version_id}
              </label>
            ))}
          </details>
          {previewUrl ? (
            <div className="flex-1 min-h-[28rem] w-full flex flex-col">
              <p className="shrink-0">
                <a href={previewUrl} target="_blank" rel="noreferrer">
                  新标签页打开预览
                </a>
              </p>
              <iframe className="flex-1 min-h-0 w-full border border-light-outline-variant rounded bg-light-surface-container-lowest" title="模板预览" src={pdfFrameSrc(previewUrl)} />
            </div>
          ) : (
            <div className="preview-placeholder flex-1 min-h-[28rem] w-full grid place-items-center text-center text-light-on-surface-variant border border-dashed border-light-outline-variant rounded-md p-gutter-md bg-light-surface-container-lowest">拖动左侧画布元素或点击『预览模板 PDF』查看可打印效果</div>
          )}
        </div>
      </div>
      <div className="w-full mt-gutter-md">
          <div className="layout-sliders grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-gutter-md">
            {SLIDER_GROUPS.map(([title, fields]) => (
              <fieldset key={title}>
                <legend>{title}</legend>
                {fields.map(([key, label, min, max, step]) => (
                  <label key={key}>
                    {label}
                    <span>{params ? formatPtCm(params[key]) : form[key]}</span>
                    <input
                      type="range"
                      name={"slider-" + key}
                      min={min}
                      max={max}
                      step={step}
                      value={params ? params[key] : min}
                      onChange={(event) => onSlider(key, event.target.value)}
                    />
                  </label>
                ))}
              </fieldset>
            ))}
          </div>
          <details className="advanced-params">
            <summary>高级数值微调（原始 pt 参数）</summary>
            <div className="template-fields grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-gutter-sm">
              {FIELDS.map(([key, label]) => (
                <label key={key}>
                  {label}
                  <input
                    className={field}
                    name={"template-" + key}
                    value={form[key]}
                    onChange={(event) => setForm((current) => ({ ...current, [key]: event.target.value }))}
                  />
                </label>
              ))}
            </div>
          </details>
      </div>
    </section>
  );
}

function applyRow(row, setSelected, setName, setForm) {
  setSelected(row.template_id);
  setName(row.name || "");
  setForm(formFrom(row.params || {}));
}

function formFrom(params) {
  const next = { ...EMPTY };
  for (const [key] of FIELDS) {
    if (params[key] === undefined || params[key] === null) next[key] = "";
    else next[key] = String(params[key]);
  }
  return next;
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
