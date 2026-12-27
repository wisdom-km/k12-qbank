import { useEffect, useRef, useState } from "react";
import { call, getSession } from "./auth.js";
import { formatPtCm } from "./layout_canvas_math.js";
import { btnDangerOutline, btnOutline, btnPrimary, btnSoft, field } from "./ui_tone.js";
import { ErrorNote } from "./page_states.jsx";

const reviewControl = "h-11 min-h-11 w-auto min-w-[9.5rem] px-gutter-sm rounded bg-light-surface-container-low border border-light-outline-variant font-body text-body-md text-light-on-surface";

function pdfFrameSrc(url) {
  if (!url) return "";
  if (String(url).includes("navpanes=0")) return url;
  return url + "#navpanes=0&view=Fit";
}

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

const STYLES = [
  ["", "自动（推荐）"],
  ["inline", "行内（括号/横线）"],
  ["box", "独立轻框"],
];

const HEIGHT_LOCKED = new Set(["letter", "blanks", "full"]);

export function LayoutOverridePanel() {
  const [items, setItems] = useState([]);
  const [overrideIds, setOverrideIds] = useState(() => new Set());
  const [lesson, setLesson] = useState("");
  const [status, setStatus] = useState("all");
  const [selected, setSelected] = useState("");
  const [view, setView] = useState(null);
  const [viewId, setViewId] = useState("");
  const [space, setSpace] = useState("");
  const [cols, setCols] = useState("");
  const [style, setStyle] = useState("");
  const [widths, setWidths] = useState("");
  const [height, setHeight] = useState("");
  const [previewUrl, setPreviewUrl] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [autoOn, setAutoOn] = useState(true);
  const [listTick, setListTick] = useState(0);
  const timerRef = useRef(0);
  const tokenRef = useRef(0);
  const autoRef = useRef(true);
  const previewUrlRef = useRef("");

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

  useEffect(() => {
    let live = true;
    call("/api/admin/layout/overrides")
      .then((body) => {
        if (live) setOverrideIds(new Set(body.question_version_ids || []));
      })
      .catch((reason) => {
        void reason;
        if (live) setOverrideIds(new Set());
      });
    return () => {
      live = false;
    };
  }, [listTick]);

  function replacePreview(next) {
    const previous = previewUrlRef.current;
    previewUrlRef.current = next;
    if (previous) URL.revokeObjectURL(previous);
    setPreviewUrl(next);
  }

  useEffect(() => {
    window.clearTimeout(timerRef.current);
    tokenRef.current += 1;
    setBusy(false);
    setViewId("");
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
        setStyle(saved && (saved.answer_style === "inline" || saved.answer_style === "box") ? saved.answer_style : "");
        setWidths(saved && saved.blank_widths ? saved.blank_widths.join(", ") : "");
        setHeight(saved && saved.box_height != null ? String(saved.box_height) : "");
        setViewId(selected);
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
    if (!selected || viewId !== selected || !autoRef.current) return undefined;
    void runPreview({ space, cols, widths, height, style }, false);
    return undefined;
  }, [viewId, selected]);

  useEffect(() => () => {
    window.clearTimeout(timerRef.current);
    tokenRef.current += 1;
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
  }, []);

  async function reload() {
    const body = await call("/api/admin/layout/questions/" + selected);
    setView(body);
    return body;
  }

  function schedule(snapshot) {
    if (!autoRef.current) return;
    window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => {
      void runPreview(snapshot, false);
    }, 500);
  }

  function chooseSpace(value) {
    const nextEffective = value || (view && view.effective_space) || "";
    const nextHeight = HEIGHT_LOCKED.has(nextEffective) ? "" : height;
    setSpace(value);
    if (HEIGHT_LOCKED.has(nextEffective)) setHeight("");
    schedule({ space: value, cols, widths, height: nextHeight, style });
  }

  function chooseCols(value) {
    setCols(value);
    schedule({ space, cols: value, widths, height, style });
  }

  function chooseStyle(value) {
    setStyle(value);
    schedule({ space, cols, widths, height, style: value });
  }

  function changeWidths(next) {
    setWidths(next);
    schedule({ space, cols, widths: next, height, style });
  }

  function changeHeight(next) {
    setHeight(next);
    schedule({ space, cols, widths, height: next, style });
  }

  async function preview() {
    window.clearTimeout(timerRef.current);
    await runPreview({ space, cols, widths, height, style }, true);
  }

  async function runPreview(snapshot, manual) {
    setError(null);
    if (manual) setNotice("");
    const draft = draftFrom(snapshot.space, snapshot.cols, snapshot.widths, snapshot.height, snapshot.style);
    if (draft.error) {
      if (manual) setError(draft.error);
      return;
    }
    const token = ++tokenRef.current;
    if (manual) setBusy(true);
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
      if (token !== tokenRef.current) return;
      if (!response.ok) {
        const failed = await response.json().catch(() => ({}));
        const reason = new Error(failed.message || "请求被拒绝");
        reason.code = failed.code || "refused";
        throw reason;
      }
      const blob = await response.blob();
      if (token !== tokenRef.current) return;
      replacePreview(URL.createObjectURL(blob));
      setNotice("预览未保存");
    } catch (reason) {
      if (token === tokenRef.current) setError(reason);
    } finally {
      if (manual && token === tokenRef.current) setBusy(false);
    }
  }

  async function save() {
    window.clearTimeout(timerRef.current);
    setError(null);
    setNotice("");
    const draft = draftFrom(space, cols, widths, height, style);
    if (draft.error) {
      setError(draft.error);
      return false;
    }
    setBusy(true);
    try {
      const result = await call("/api/admin/layout/questions/" + selected, {
        method: "PUT",
        body: JSON.stringify(draft.value),
      });
      await reload();
      setListTick((current) => current + 1);
      setNotice("已保存 " + (result.outcome || ""));
      return true;
    } catch (reason) {
      setError(reason);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function saveAndNext() {
    const ok = await save();
    if (!ok) return;
    const index = shown.findIndex((item) => item.question_version_id === selected);
    const next = shown[index + 1];
    if (!next) {
      setNotice("已到最后一题");
      return;
    }
    setSelected(next.question_version_id);
  }

  function skipNext() {
    move(1);
  }

  async function reset() {
    window.clearTimeout(timerRef.current);
    setError(null);
    setNotice("");
    setBusy(true);
    try {
      const result = await call("/api/admin/layout/questions/" + selected, { method: "DELETE" });
      const body = await reload();
      const saved = body.override;
      setSpace(saved && saved.answer_space ? saved.answer_space : "");
      setCols(saved && saved.option_cols ? saved.option_cols : "");
      setStyle(saved && (saved.answer_style === "inline" || saved.answer_style === "box") ? saved.answer_style : "");
      setWidths(saved && saved.blank_widths ? saved.blank_widths.join(", ") : "");
      setHeight(saved && saved.box_height != null ? String(saved.box_height) : "");
      setListTick((current) => current + 1);
      setNotice("已恢复默认 " + (result.outcome || ""));
    } catch (reason) {
      setError(reason);
    } finally {
      setBusy(false);
    }
  }

  const lessons = lessonOptions(items);
  const shown = items.filter((item) => matchesFilter(item, lesson, status, overrideIds));
  const index = shown.findIndex((item) => item.question_version_id === selected);
  const progress = "第 " + (index >= 0 ? index + 1 : 0) + " / " + shown.length + " 题";
  const picked = index >= 0 ? selected : "";

  function move(step) {
    const next = shown[index + step];
    if (!next) {
      setNotice(step > 0 ? "已到最后一题" : "已到第一题");
      return;
    }
    setSelected(next.question_version_id);
  }

  const effective = space || (view && view.effective_space) || "";
  const heightLocked = HEIGHT_LOCKED.has(effective);
  const blankCount = Math.max(1, Number(view && view.blank_count) || 1);
  const blankMax = Math.max(36, Math.floor(Number(view && view.content_width) || 499));
  const styleLabel = view && view.effective_style === "inline" ? "行内" : "轻框";

  return (
    <section className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-lg flex flex-col gap-gutter-md">
      <h2>逐题排版复核台</h2>
      {notice && <p className="note">{notice}</p>}
      {error && (
        <ErrorNote error={error} />
      )}
      <div className="review-bar flex flex-wrap items-end gap-gutter-sm">
        <label className="flex flex-col justify-end gap-gutter-xs font-label text-label-md">
          课时
          <select className={reviewControl} name="layout-lesson" value={lesson} onChange={(event) => setLesson(event.target.value)}>
            <option value="">全部课时</option>
            {lessons.map((key) => (
              <option key={key} value={key}>
                {key}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col justify-end gap-gutter-xs font-label text-label-md">
          状态
          <select className={reviewControl} name="layout-status" value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="all">全部</option>
            <option value="open">未覆写</option>
            <option value="saved">已有覆写</option>
          </select>
        </label>
        <button type="button" className={btnOutline + " h-11 min-h-11"} onClick={() => move(-1)}>
          上一题
        </button>
        <button type="button" className={btnOutline + " h-11 min-h-11"} onClick={() => move(1)}>
          下一题
        </button>
        <span className="inline-flex items-center h-11 min-h-11 px-gutter-sm rounded-full bg-light-surface-container font-label text-label-sm whitespace-nowrap">{progress}</span>
      </div>
      <label>
        题目
        <select className={field} name="layout-question" value={picked} onChange={(event) => setSelected(event.target.value)}>
          <option value="">选择一道题</option>
          {shown.map((item) => (
            <option key={item.question_version_id} value={item.question_version_id}>
              {item.question_version_id} · {item.book_id || "无书"} · {item.lesson_title || "无课时"} · {statusOf(item)}
            </option>
          ))}
        </select>
      </label>
      {view && (
        <div className="layout-studio grid grid-cols-1 lg:grid-cols-[minmax(360px,460px)_minmax(0,1fr)] gap-gutter-md items-start mt-gutter-md">
          <div className="min-w-0 w-full">
            <p className="note">
              有效档位 {view.effective_space} · 当前实际样式 {styleLabel} · 空数 {view.blank_count} · 默认空宽 {view.default_blank_width}（
              {formatPtCm(view.default_blank_width)}） · 默认框高 {view.default_box_height == null ? "随页" : view.default_box_height} · 内容宽度{" "}
              {view.content_width}（{formatPtCm(view.content_width)}） · {view.has_override ? "已有覆写" : "尚未覆写"}
            </p>
            <div className="flex flex-col gap-gutter-md">
              <div className="flex flex-col gap-gutter-xs">
                <span className="font-label text-label-sm text-light-on-surface-variant">作答样式</span>
                <div className="flex flex-wrap gap-2">
                  {STYLES.map(([value, label]) => (
                    <button key={value || "auto"} type="button" className={style === value ? "layout-chip active inline-flex items-center justify-center min-h-11 px-gutter-md rounded bg-light-primary text-light-on-primary font-label text-label-md" : "layout-chip inline-flex items-center justify-center min-h-11 px-gutter-md rounded border border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface font-label text-label-md"} onClick={() => chooseStyle(value)}>
                      {label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="flex flex-col gap-gutter-xs">
                <span className="font-label text-label-sm text-light-on-surface-variant">答题区档位</span>
                <div className="flex flex-wrap gap-2">
                  {SPACES.map(([value, label]) => (
                    <button key={value || "default"} type="button" className={space === value ? "layout-chip active inline-flex items-center justify-center min-h-11 px-gutter-md rounded bg-light-primary text-light-on-primary font-label text-label-md" : "layout-chip inline-flex items-center justify-center min-h-11 px-gutter-md rounded border border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface font-label text-label-md"} onClick={() => chooseSpace(value)}>
                      {label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="flex flex-col gap-gutter-xs">
                <span className="font-label text-label-sm text-light-on-surface-variant">选项列数</span>
                <div className="flex flex-wrap gap-2">
                  {COLS.map(([value, label]) => (
                    <button key={value || "default"} type="button" className={cols === value ? "layout-chip active inline-flex items-center justify-center min-h-11 px-gutter-md rounded bg-light-primary text-light-on-primary font-label text-label-md" : "layout-chip inline-flex items-center justify-center min-h-11 px-gutter-md rounded border border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface font-label text-label-md"} onClick={() => chooseCols(value)}>
                      {label}
                    </button>
                  ))}
                </div>
              </div>
            </div>
            {effective === "blanks" && (
              <div className="layout-sliders">
                {blankSlots(widths, blankCount, view.default_blank_width).map((value, slot) => (
                  <label key={slot}>
                    第 {slot + 1} 空宽
                    <span>{formatPtCm(value)}</span>
                    <input
                      type="range"
                      name={"layout-blank-" + slot}
                      min="36"
                      max={blankMax}
                      step="2"
                      value={value}
                      onChange={(event) => changeWidths(writeBlank(widths, blankCount, view.default_blank_width, slot, event.target.value))}
                    />
                  </label>
                ))}
                <button type="button" className={btnOutline} onClick={() => changeWidths("")}>
                  清空各空宽度
                </button>
              </div>
            )}
            <label>
              自定义框高
              <span>{heightLocked ? "当前档位不使用自定义框高" : formatPtCm(height || view.default_box_height || 0)}</span>
              <input
                type="range"
                name="layout-height-range"
                min="36"
                max="520"
                step="4"
                disabled={heightLocked}
                value={height || view.default_box_height || 36}
                onChange={(event) => changeHeight(event.target.value)}
              />
            </label>
            <div className="flex flex-wrap items-center gap-gutter-sm">
              <button type="button" className={btnPrimary} disabled={busy} onClick={saveAndNext}>
                保存并看下一题
              </button>
              <button type="button" className={btnSoft} disabled={busy} onClick={save}>
                保存（全员复用）
              </button>
              <button type="button" className={btnOutline} disabled={busy} onClick={skipNext}>
                没问题，下一题
              </button>
              <button type="button" className={btnOutline} disabled={busy} onClick={preview}>
                预览 PDF
              </button>
              <button type="button" className={btnDangerOutline} disabled={busy} onClick={reset}>
                恢复默认
              </button>
            </div>
            <details className="advanced-params">
              <summary>高级数值微调</summary>
              <label>
                作答样式
                <select className={field} name="layout-style" value={style} onChange={(event) => setStyle(event.target.value)}>
                  {STYLES.map(([value, label]) => (
                    <option key={value || "auto"} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                答题区档位
                <select className={field} name="layout-space" value={space} onChange={(event) => setSpace(event.target.value)}>
                  {SPACES.map(([value, label]) => (
                    <option key={value || "default"} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                选项列数
                <select className={field} name="layout-cols" value={cols} onChange={(event) => setCols(event.target.value)}>
                  {COLS.map(([value, label]) => (
                    <option key={value || "default"} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                各空宽度
                <input className={field} name="layout-widths" value={widths} onChange={(event) => setWidths(event.target.value)} placeholder="逗号分隔，留空为默认" />
              </label>
              <label>
                自定义框高
                <input className={field} name="layout-height" value={height} onChange={(event) => setHeight(event.target.value)} placeholder="pt，留空为默认" />
              </label>
            </details>
          </div>
          <div className="layout-preview-pane w-full max-w-[680px] mx-auto lg:sticky lg:top-4">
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
              切题/调整后自动刷新 PDF
            </label>
            {previewUrl ? (
              <div className="h-[74vh] min-h-[30rem] max-h-[800px] w-full flex flex-col">
                <p className="shrink-0">
                  <a href={previewUrl} target="_blank" rel="noreferrer">
                    新标签页打开
                  </a>
                </p>
                <iframe className="flex-1 min-h-0 w-full border border-light-outline-variant rounded bg-light-surface-container-lowest" title="版式预览" src={pdfFrameSrc(previewUrl)} />
              </div>
            ) : (
              <div className="preview-placeholder min-h-64 grid place-items-center text-center text-light-on-surface-variant border border-dashed border-light-outline-variant rounded-md p-gutter-md bg-light-surface-container-lowest">选择档位后可预览这道题的可打印效果</div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

function lessonOptions(items) {
  const found = [];
  const seen = new Set();
  for (const item of items) {
    const key = lessonKey(item);
    if (seen.has(key)) continue;
    seen.add(key);
    found.push(key);
  }
  return found;
}

function lessonKey(item) {
  return (item.book_id || "无书") + " · " + (item.lesson_title || "无课时");
}

function matchesFilter(item, lesson, status, overrideIds) {
  if (lesson && lessonKey(item) !== lesson) return false;
  const marked = overrideIds.has(item.question_version_id);
  if (status === "open" && marked) return false;
  if (status === "saved" && !marked) return false;
  return true;
}

function statusOf(item) {
  if (item.retired) return "已停用";
  if (item.question_approved && item.answer_approved) return "已核准";
  return "未核准";
}

function draftFrom(space, cols, widths, height, style) {
  const parsed = parseWidths(widths);
  if (parsed.error) return parsed;
  const box = String(height ?? "").trim();
  if (box && !Number.isFinite(Number(box))) {
    return { error: { code: "validation_failed", message: "框高不是数字" } };
  }
  return {
    value: {
      answer_space: space || null,
      option_cols: cols || null,
      blank_widths: parsed.value,
      box_height: box ? Number(box) : null,
      answer_style: style || null,
    },
  };
}

function parseWidths(text) {
  const raw = String(text ?? "").trim();
  if (!raw) return { value: null };
  const parts = raw.split(",").map((item) => item.trim()).filter(Boolean);
  if (!parts.length) return { value: null };
  const numbers = parts.map(Number);
  if (numbers.some((item) => !Number.isFinite(item))) {
    return { error: { code: "validation_failed", message: "空宽必须是数字" } };
  }
  return { value: numbers };
}

function blankSlots(text, count, fallback) {
  const parsed = parseWidths(text);
  const values = parsed.value ? [...parsed.value] : [];
  while (values.length < count) values.push(Number(fallback) || 36);
  return values.slice(0, count).map((item) => Math.min(Math.max(item, 36), 2000));
}

function writeBlank(text, count, fallback, index, raw) {
  const values = blankSlots(text, count, fallback);
  values[index] = Number(raw);
  return values.join(", ");
}
