import { useEffect, useRef, useState } from "react";
import { call as apiCall } from "./auth.js";
import { MathRichText } from "./math_rich_text.jsx";
import { TeachingBoardLayer, TeachingBoardTools, useTeachingBoard } from "./teaching_board_canvas.jsx";
import { btnOutline, btnPrimary, btnText, field } from "./ui_tone.js";
import { ClassroomTool, TOOL_LABELS } from "./widgets/index.jsx";

const COVER = "课堂演示准备中 / 安全封面";
const LOST = "网络断开了，已回到安全封面。连上网后点「进入/继续公开演示」，会回到刚才那一页。";
const RETRY_WAITS = [500, 1500];
const SLIDE = "h-full min-w-0 max-w-full overflow-auto px-[6vw] py-[4vh] leading-relaxed [&_.math-rich]:text-[1em] [&_.math-rich]:leading-relaxed";
const slideSize = (zoom) => "calc(clamp(1.25rem, 2.4vw, 3rem) * " + zoom / 100 + ")";

export function TeachingPresentPage({ sessionId, call = apiCall, navigate }) {
  const [held, setHeld] = useState(null);
  const [entered, setEntered] = useState(false);
  const [title, setTitle] = useState("课堂演示");
  const [notice, setNotice] = useState(COVER);
  const [askStop, setAskStop] = useState(false);
  const [localBlank, setLocalBlank] = useState(false);
  const [full, setFull] = useState(false);
  const [tool, setTool] = useState("");
  const [waiting, setWaiting] = useState(false);
  const latest = useRef(0);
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
    const turn = ++latest.current;
    if ("current_step_index" in patch) {
      setTool("");
      board.putAway();
    }
    try {
      const body = await steady(
        () => call(base + "/state", { method: "PUT", body: JSON.stringify(patch) }),
        () => turn === latest.current && setWaiting(true),
        () => turn === latest.current,
      );
      if (turn !== latest.current) return body;
      setWaiting(false);
      setHeld(body);
      setTitle(body.title || "课堂演示");
      setNotice(body.safe_cover_notice || COVER);
      setLocalBlank(Boolean(body.blank_screen));
      return body;
    } catch (reason) {
      if (turn !== latest.current) return null;
      setWaiting(false);
      setEntered(false);
      setHeld(null);
      setLocalBlank(false);
      setAskStop(false);
      setNotice(passing(reason) ? LOST : COVER);
      return null;
    }
  }

  async function enterShow() {
    try {
      let body = held;
      if (!body) body = await steady(() => call(base));
      if (body.safe_cover) {
        body = await steady(() => call(base + "/state", { method: "PUT", body: JSON.stringify({ safe_cover: false }) }));
      }
      setHeld(body);
      setTitle(body.title || "课堂演示");
      setNotice(body.safe_cover_notice || COVER);
      setLocalBlank(Boolean(body.blank_screen));
      setEntered(true);
    } catch (reason) {
      setHeld(null);
      setEntered(false);
      setLocalBlank(false);
      setNotice(passing(reason) ? LOST : COVER);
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
      if (navigate) navigate("/teaching?session=" + sessionId);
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
        {waiting ? <p id="present-waiting" role="status" className="font-label text-label-md m-0">正在重新连接…</p> : null}
      </header>
      <div className="flex-1 min-h-0 min-w-0 overflow-hidden relative">
        {!entered ? (
          <section id="present-cover" className="h-full min-w-0 overflow-hidden flex flex-col items-center justify-center gap-gutter-md p-gutter-lg text-center">
            <p className="font-title text-title-lg">{title}</p>
            <p id="present-notice">{notice}</p>
            <button type="button" id="present-enter" className={btnPrimary} onClick={enterShow}>进入/继续公开演示</button>
            <button type="button" id="present-stop" className={btnOutline} onClick={() => setAskStop(true)}>停止投影并返回备课工作台</button>
          </section>
        ) : null}
        {entered && !black && tool ? (
          <section id="present-tool-panel" className={SLIDE} style={{ fontSize: slideSize(zoom) }}>
            <div className="flex items-start justify-between gap-gutter-md mb-[0.4em]">
              <h2 className="font-title text-[1.2em] font-semibold leading-tight m-0">{TOOL_LABELS.find((row) => row.key === tool).label}</h2>
              <button type="button" id="present-tool-close" className={btnOutline + " shrink-0"} onClick={() => setTool("")}>回到这一页</button>
            </div>
            <ClassroomTool key={tool} name={tool} />
          </section>
        ) : null}
        {entered && !black && step && !tool ? (
          <article
            id="present-slide"
            data-zoom={zoom}
            className={SLIDE}
            style={{ fontSize: slideSize(zoom) }}
          >
            <h2 className={"font-title font-semibold leading-tight mt-0 " + (step.widget ? "text-[1.2em] mb-[0.4em]" : "text-[1.5em] mb-[0.6em]")}>{step.title}</h2>
            <MathRichText text={step.public_content || ""} />
            {step.widget ? <ClassroomTool key={step.step_id} name={step.widget} /> : null}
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
      {entered && !black ? (
        <div className="shrink-0 flex flex-wrap items-center justify-center gap-gutter-xs p-gutter-sm border-t border-light-outline-variant bg-light-surface-container-lowest min-w-0">
          <button type="button" id="present-prev" className={btnOutline} onClick={() => move(-1)}>上一页</button>
          <button type="button" id="present-next" className={btnPrimary} onClick={() => move(1)}>下一页</button>
          <button type="button" id="present-substep" className={btnOutline} onClick={revealMore} disabled={!step || subShown >= subTotal}>分步展开</button>
          <button type="button" id="present-answer" className={btnOutline} onClick={toggleAnswer} disabled={!step || step.step_type !== "question"}>
            {!step || step.step_type !== "question" ? "无需答案揭示" : step.answer_revealed ? "隐藏答案" : "揭示答案"}
          </button>
          <button type="button" id="present-blank" className={btnOutline} onClick={toggleBlank}>暂停黑屏</button>
          <TeachingBoardTools board={board} />
          <details id="present-more" className="relative min-w-0">
            <summary className={btnText + " cursor-pointer list-none"}>更多</summary>
            <div className="absolute bottom-full right-0 z-10 mb-gutter-xs w-72 flex flex-wrap items-center gap-gutter-xs p-gutter-sm rounded-xl border border-light-outline-variant bg-light-surface-container-lowest shadow-lg">
              <button type="button" id="present-zoom-100" className={zoom === 100 ? btnPrimary : btnOutline} onClick={() => setZoom(100)}>100%</button>
              <button type="button" id="present-zoom-125" className={zoom === 125 ? btnPrimary : btnOutline} onClick={() => setZoom(125)}>125%</button>
              <button type="button" id="present-zoom-150" className={zoom === 150 ? btnPrimary : btnOutline} onClick={() => setZoom(150)}>150%</button>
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
              {held.subject_id === "math" ? (
                <label className="basis-full font-label text-label-sm">
                  临时打开互动组件
                  <select id="present-tool" className={field} value={tool} onChange={(event) => {
                    setTool(event.target.value);
                    event.target.closest("details").open = false;
                  }}>
                    <option value="">不打开</option>
                    {TOOL_LABELS.map((row) => <option key={row.key} value={row.key}>{row.label}</option>)}
                  </select>
                </label>
              ) : null}
            </div>
          </details>
          <button type="button" id="present-stop" className={btnText} onClick={() => setAskStop(true)}>结束投影</button>
        </div>
      ) : null}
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

/** Only a dropped line or a server hiccup is worth trying again. A refusal is an answer. */
function passing(reason) {
  const status = reason ? reason.status : undefined;
  return status === 0 || Number(status) >= 500;
}

/** Saving a slide position twice is harmless, so a short network drop does not interrupt the lesson. */
async function steady(task, onWait = () => {}, wanted = () => true) {
  for (const wait of RETRY_WAITS) {
    try {
      return await task();
    } catch (reason) {
      if (!passing(reason) || !wanted()) throw reason;
      onWait();
      await new Promise((done) => setTimeout(done, wait));
      if (!wanted()) throw reason;
    }
  }
  return task();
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
