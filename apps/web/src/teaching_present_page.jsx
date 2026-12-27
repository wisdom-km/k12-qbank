import { useEffect, useState } from "react";
import { call as apiCall } from "./auth.js";
import { MathRichText } from "./math_rich_text.jsx";
import { NumberLineWidget } from "./number_line_widget.jsx";
import { TeachingBoardLayer, TeachingBoardTools, useTeachingBoard } from "./teaching_board_canvas.jsx";
import { btnOutline, btnPrimary } from "./ui_tone.js";

const COVER = "课堂演示准备中 / 安全封面";

export function TeachingPresentPage({ sessionId, call = apiCall, navigate }) {
  const [held, setHeld] = useState(null);
  const [entered, setEntered] = useState(false);
  const [title, setTitle] = useState("课堂演示");
  const [notice, setNotice] = useState(COVER);
  const [askStop, setAskStop] = useState(false);
  const [localBlank, setLocalBlank] = useState(false);
  const [full, setFull] = useState(false);
  const [showLine, setShowLine] = useState(false);
  const board = useTeachingBoard(sessionId, call, entered && !localBlank);

  const base = "/api/practice/teaching/sessions/" + sessionId + "/presentation";

  useEffect(() => {
    let live = true;
    setEntered(false);
    setHeld(null);
    setAskStop(false);
    setLocalBlank(false);
    setNotice(COVER);
    call(base)
      .then((body) => {
        if (!live) return;
        setHeld(body);
        setTitle(body.title || "课堂演示");
        setNotice(body.safe_cover_notice || COVER);
      })
      .catch(() => {
        if (!live) return;
        setHeld(null);
        setEntered(false);
        setNotice(COVER);
      });
    return () => {
      live = false;
    };
  }, [base, call]);

  useEffect(() => {
    function onFull() {
      setFull(Boolean(document.fullscreenElement));
    }
    document.addEventListener("fullscreenchange", onFull);
    return () => document.removeEventListener("fullscreenchange", onFull);
  }, []);

  async function commit(patch) {
    try {
      const body = await call(base + "/state", { method: "PUT", body: JSON.stringify(patch) });
      setHeld(body);
      setTitle(body.title || "课堂演示");
      setNotice(body.safe_cover_notice || COVER);
      setLocalBlank(Boolean(body.blank_screen));
      return body;
    } catch {
      setEntered(false);
      setHeld(null);
      setLocalBlank(false);
      setAskStop(false);
      setNotice(COVER);
      return null;
    }
  }

  async function enterShow() {
    try {
      let body = held;
      if (!body) body = await call(base);
      if (body.safe_cover) {
        body = await call(base + "/state", { method: "PUT", body: JSON.stringify({ safe_cover: false }) });
      }
      setHeld(body);
      setTitle(body.title || "课堂演示");
      setNotice(body.safe_cover_notice || COVER);
      setLocalBlank(Boolean(body.blank_screen));
      setEntered(true);
    } catch {
      setHeld(null);
      setEntered(false);
      setLocalBlank(false);
      setNotice(COVER);
    }
  }

  function move(delta) {
    if (!held || !held.step_count) return;
    const next = held.current_step_index + delta;
    if (next < 0 || next >= held.step_count) return;
    commit({ current_step_index: next });
  }

  function toggleBlank() {
    const next = !localBlank;
    setLocalBlank(next);
    commit({ blank_screen: next });
  }

  function revealMore() {
    if (!held) return;
    const step = currentStep(held);
    if (!step) return;
    const total = step.substeps ? step.substeps.total_substeps : 0;
    const counts = { ...(held.revealed_substep_counts || {}) };
    const shown = counts[step.step_id] || 0;
    if (shown >= total) return;
    counts[step.step_id] = shown + 1;
    commit({ revealed_substep_counts: counts });
  }

  function toggleAnswer() {
    if (!held) return;
    const step = currentStep(held);
    if (!step) return;
    const ids = new Set(held.revealed_step_ids || []);
    if (ids.has(step.step_id)) ids.delete(step.step_id);
    else ids.add(step.step_id);
    commit({ revealed_step_ids: [...ids] });
  }

  function setZoom(percent) {
    commit({ zoom_percent: percent });
  }

  async function toggleFull() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch {
      setFull(Boolean(document.fullscreenElement));
    }
  }

  async function confirmStop() {
    try {
      await call(base + "/stop", { method: "POST", body: JSON.stringify({ confirmed: true }) });
      if (navigate) navigate("/teaching");
    } catch {
      setEntered(false);
      setHeld(null);
      setAskStop(false);
      setLocalBlank(false);
      setNotice(COVER);
    }
  }

  useEffect(() => {
    function onKey(event) {
      if (event.key === "Escape") {
        if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen();
        event.preventDefault();
        return;
      }
      if (!entered || askStop || typing(event.target)) return;
      if (event.key === "ArrowLeft" || event.key === "PageUp") {
        event.preventDefault();
        move(-1);
      } else if (event.key === "ArrowRight" || event.key === "PageDown") {
        event.preventDefault();
        move(1);
      } else if (event.key === "b" || event.key === "B") {
        event.preventDefault();
        toggleBlank();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const step = entered && held ? currentStep(held) : null;
  const black = entered && localBlank;
  const zoom = held && held.zoom_percent ? held.zoom_percent : 100;
  const stepCount = held && held.step_count ? held.step_count : 0;
  const index = held ? held.current_step_index : 0;
  const subTotal = step && step.substeps ? step.substeps.total_substeps : 0;
  const subShown = step && held ? (held.revealed_substep_counts || {})[step.step_id] || 0 : 0;

  return (
    <div id="present-root" className="fixed inset-0 z-40 overflow-hidden bg-light-surface text-light-on-surface flex flex-col min-w-0">
      <header className="shrink-0 flex flex-wrap items-center gap-gutter-sm p-gutter-sm border-b border-light-outline-variant min-w-0">
        <h1 id="present-title" className="font-title text-title-md min-w-0 truncate">{title}</h1>
        {entered ? (
          <p id="present-progress" className="font-label text-label-lg">{stepCount ? (index + 1) + " / " + stepCount : "0 / 0"}</p>
        ) : null}
      </header>
      {entered && !black ? (
        <div className="shrink-0 flex flex-wrap gap-gutter-xs p-gutter-sm min-w-0">
          <button type="button" id="present-prev" className={btnOutline} onClick={() => move(-1)}>上一页</button>
          <button type="button" id="present-next" className={btnOutline} onClick={() => move(1)}>下一页</button>
          <button type="button" id="present-substep" className={btnOutline} onClick={revealMore} disabled={!step || subShown >= subTotal}>分步展开</button>
          <button type="button" id="present-answer" className={btnOutline} onClick={toggleAnswer} disabled={!step || step.step_type !== "question"}>
            {!step || step.step_type !== "question" ? "无需答案揭示" : step.answer_revealed ? "隐藏答案" : "揭示答案"}
          </button>
          <button type="button" id="present-zoom-100" className={zoom === 100 ? btnPrimary : btnOutline} onClick={() => setZoom(100)}>100%</button>
          <button type="button" id="present-zoom-125" className={zoom === 125 ? btnPrimary : btnOutline} onClick={() => setZoom(125)}>125%</button>
          <button type="button" id="present-zoom-150" className={zoom === 150 ? btnPrimary : btnOutline} onClick={() => setZoom(150)}>150%</button>
          <button type="button" id="present-blank" className={btnOutline} onClick={toggleBlank}>暂停黑屏</button>
          <button type="button" id="present-full" className={btnOutline} onClick={toggleFull}>{full ? "退出全屏" : "进入全屏"}</button>
          <label className="inline-flex items-center gap-gutter-xs font-label text-label-sm min-w-0">
            播放进度
            <input
              id="present-range"
              type="range"
              min="0"
              max={Math.max(stepCount - 1, 0)}
              value={Math.min(index, Math.max(stepCount - 1, 0))}
              onChange={(event) => commit({ current_step_index: Number(event.target.value) })}
            />
          </label>
          <button type="button" id="present-number-line" className={showLine ? btnPrimary : btnOutline} onClick={() => setShowLine((value) => !value)}>数轴与绝对值</button>
          <TeachingBoardTools board={board} />
          <button type="button" id="present-stop" className={btnOutline} onClick={() => setAskStop(true)}>停止投影并返回备课工作台</button>
        </div>
      ) : null}
      {entered && !black && showLine ? (
        <div id="present-number-line-panel" className="shrink-0 max-h-64 overflow-auto border-b border-light-outline-variant min-w-0">
          <NumberLineWidget />
        </div>
      ) : null}
      <div className="flex-1 min-h-0 min-w-0 overflow-hidden relative">
        {!entered ? (
          <section id="present-cover" className="h-full min-w-0 overflow-hidden flex flex-col items-center justify-center gap-gutter-md p-gutter-lg text-center">
            <p className="font-title text-title-lg">{title}</p>
            <p id="present-notice">{notice}</p>
            <button type="button" id="present-enter" className={btnPrimary} onClick={enterShow}>进入/继续公开演示</button>
            <button type="button" id="present-stop" className={btnOutline} onClick={() => setAskStop(true)}>停止投影并返回备课工作台</button>
          </section>
        ) : null}
        {entered && !black && step ? (
          <article
            id="present-slide"
            data-zoom={zoom}
            className="h-full min-w-0 max-w-full overflow-auto p-gutter-lg"
            style={{ fontSize: zoom + "%" }}
          >
            <h2 className="font-title text-title-lg m-0">{step.title}</h2>
            <MathRichText text={step.public_content || ""} />
            {(step.substeps && step.substeps.items ? step.substeps.items : []).map((item, itemIndex) => (
              <div key={step.step_id + "-" + itemIndex} className="mt-gutter-sm">
                <MathRichText text={item} />
              </div>
            ))}
            {step.answer_revealed && step.answer_text ? (
              <div id="present-answer-text" className="mt-gutter-md">
                <MathRichText text={step.answer_text} />
              </div>
            ) : null}
          </article>
        ) : null}
        {entered && !black ? <TeachingBoardLayer board={board} /> : null}
      </div>
      {black ? (
        <div id="present-black" className="fixed inset-0 z-50 bg-black text-white flex items-center justify-center">
          <button type="button" id="present-blank-off" className={btnOutline} onClick={toggleBlank}>结束黑屏</button>
        </div>
      ) : null}
      {askStop ? (
        <div id="present-stop-dialog" role="dialog" aria-modal="true" className="fixed inset-0 z-[60] bg-black/70 flex items-center justify-center p-gutter-md">
          <div className="bg-light-surface text-light-on-surface rounded-lg p-gutter-lg flex flex-col gap-gutter-md max-w-md w-full">
            <p className="font-title text-title-md m-0">确认停止投影并返回备课工作台？</p>
            <div className="flex flex-wrap gap-gutter-sm">
              <button type="button" id="present-stop-cancel" className={btnOutline} onClick={() => setAskStop(false)}>取消</button>
              <button type="button" id="present-stop-confirm" className={btnPrimary} onClick={confirmStop}>确认停止</button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function currentStep(held) {
  const steps = held.steps || [];
  if (!steps.length) return null;
  const index = held.current_step_index || 0;
  return steps[index] || steps[0];
}

function typing(target) {
  if (!target || !target.tagName) return false;
  return target.isContentEditable === true || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}
