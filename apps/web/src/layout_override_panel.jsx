import { useEffect, useState } from "react";
import { call, getSession } from "./auth.js";

const SPACES = [
  ["", "跟随默认"],
  ["letter", "letter"],
  ["blanks", "blanks"],
  ["small", "small"],
  ["medium", "medium"],
  ["large", "large"],
  ["full", "full"],
];

const COLS = [
  ["", "跟随默认"],
  ["auto", "自动 auto"],
  ["4", "4 列"],
  ["2", "2 列"],
  ["1", "1 列"],
];

export function LayoutOverridePanel() {
  const [items, setItems] = useState([]);
  const [selected, setSelected] = useState("");
  const [view, setView] = useState(null);
  const [space, setSpace] = useState("");
  const [cols, setCols] = useState("");
  const [widths, setWidths] = useState("");
  const [height, setHeight] = useState("");
  const [previewUrl, setPreviewUrl] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    call("/api/catalog")
      .then((body) => {
        if (live) setItems(Array.isArray(body.items) ? body.items : []);
      })
      .catch((reason) => {
        if (live) setError(reason);
      });
    return () => {
      live = false;
    };
  }, []);

  function replacePreview(next) {
    setPreviewUrl((current) => {
      if (current) URL.revokeObjectURL(current);
      return next;
    });
  }

  useEffect(() => {
    replacePreview("");
    setNotice("");
    if (!selected) {
      setView(null);
      return undefined;
    }
    let live = true;
    call("/api/admin/layout/questions/" + selected)
      .then((body) => {
        if (!live) return;
        setView(body);
        const saved = body.override;
        setSpace(saved && saved.answer_space ? saved.answer_space : "");
        setCols(saved && saved.option_cols ? saved.option_cols : "");
        setWidths(saved && saved.blank_widths ? saved.blank_widths.join(", ") : "");
        setHeight(saved && saved.box_height != null ? String(saved.box_height) : "");
        setError(null);
      })
      .catch((reason) => {
        if (live) setError(reason);
      });
    return () => {
      live = false;
    };
  }, [selected]);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  async function reload() {
    const body = await call("/api/admin/layout/questions/" + selected);
    setView(body);
    return body;
  }

  async function preview() {
    setError(null);
    setNotice("");
    const draft = draftFrom(space, cols, widths, height);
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
        body: JSON.stringify({
          question_version_ids: [selected],
          draft_overrides: { [selected]: draft.value },
        }),
      });
      if (!response.ok) {
        const failed = await response.json().catch(() => ({}));
        const reason = new Error(failed.message || "请求被拒绝");
        reason.code = failed.code || "refused";
        throw reason;
      }
      const blob = await response.blob();
      replacePreview(URL.createObjectURL(blob));
      setNotice("预览未保存");
    } catch (reason) {
      setError(reason);
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    setError(null);
    setNotice("");
    const draft = draftFrom(space, cols, widths, height);
    if (draft.error) {
      setError(draft.error);
      return;
    }
    setBusy(true);
    try {
      const result = await call("/api/admin/layout/questions/" + selected, {
        method: "PUT",
        body: JSON.stringify(draft.value),
      });
      await reload();
      setNotice("已保存 " + (result.outcome || ""));
    } catch (reason) {
      setError(reason);
    } finally {
      setBusy(false);
    }
  }

  async function reset() {
    setError(null);
    setNotice("");
    setBusy(true);
    try {
      const result = await call("/api/admin/layout/questions/" + selected, { method: "DELETE" });
      const body = await reload();
      const saved = body.override;
      setSpace(saved && saved.answer_space ? saved.answer_space : "");
      setCols(saved && saved.option_cols ? saved.option_cols : "");
      setWidths(saved && saved.blank_widths ? saved.blank_widths.join(", ") : "");
      setHeight(saved && saved.box_height != null ? String(saved.box_height) : "");
      setNotice("已恢复默认 " + (result.outcome || ""));
    } catch (reason) {
      setError(reason);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>单题版式与预览</h2>
      {notice && <p className="note">{notice}</p>}
      {error && (
        <p className="error">
          {error.code}：{error.message}
        </p>
      )}
      <label>
        题目
        <select name="layout-question" value={selected} onChange={(event) => setSelected(event.target.value)}>
          <option value="">选择一道题</option>
          {items.map((item) => (
            <option key={item.question_version_id} value={item.question_version_id}>
              {item.question_version_id} · {item.book_id || "无书"} · {item.lesson_title || "无课时"} · {statusOf(item)}
            </option>
          ))}
        </select>
      </label>
      {view && (
        <>
          <p className="note">
            有效档位 {view.effective_space} · 空数 {view.blank_count} · 默认空宽 {view.default_blank_width} · 默认框高{" "}
            {view.default_box_height == null ? "随页" : view.default_box_height} · 内容宽度 {view.content_width} ·{" "}
            {view.has_override ? "已有覆写" : "尚未覆写"}
          </p>
          <label>
            答题区档位
            <select name="layout-space" value={space} onChange={(event) => setSpace(event.target.value)}>
              {SPACES.map(([value, label]) => (
                <option key={value || "default"} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            选项列数
            <select name="layout-cols" value={cols} onChange={(event) => setCols(event.target.value)}>
              {COLS.map(([value, label]) => (
                <option key={value || "default"} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            各空宽度
            <input name="layout-widths" value={widths} onChange={(event) => setWidths(event.target.value)} placeholder="逗号分隔，留空为默认" />
          </label>
          <label>
            自定义框高
            <input name="layout-height" value={height} onChange={(event) => setHeight(event.target.value)} placeholder="pt，留空为默认" />
          </label>
          <button type="button" disabled={busy} onClick={preview}>
            预览 PDF
          </button>
          <button type="button" disabled={busy} onClick={save}>
            保存（全员复用）
          </button>
          <button type="button" disabled={busy} onClick={reset}>
            恢复默认
          </button>
          {previewUrl && (
            <>
              <p>
                <a href={previewUrl} target="_blank" rel="noreferrer">
                  新标签页打开
                </a>
              </p>
              <iframe title="版式预览" src={previewUrl} />
            </>
          )}
        </>
      )}
    </section>
  );
}

function statusOf(item) {
  if (item.retired) return "已停用";
  if (item.question_approved && item.answer_approved) return "已核准";
  return "未核准";
}

function draftFrom(space, cols, widths, height) {
  const parsed = parseWidths(widths);
  if (parsed.error) return parsed;
  const box = height.trim();
  if (box && !Number.isFinite(Number(box))) {
    return { error: { code: "validation_failed", message: "框高不是数字" } };
  }
  return {
    value: {
      answer_space: space || null,
      option_cols: cols || null,
      blank_widths: parsed.value,
      box_height: box ? Number(box) : null,
    },
  };
}

function parseWidths(text) {
  const raw = text.trim();
  if (!raw) return { value: null };
  const parts = raw.split(",").map((item) => item.trim()).filter(Boolean);
  if (!parts.length) return { value: null };
  const numbers = parts.map(Number);
  if (numbers.some((item) => !Number.isFinite(item))) {
    return { error: { code: "validation_failed", message: "空宽必须是数字" } };
  }
  return { value: numbers };
}
