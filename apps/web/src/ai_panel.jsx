/** Read-only recognition status. Adopting a suggestion is a later batch. */

import { useEffect, useRef, useState } from "react";
import { collectItemCrops } from "./item_crops.js";
import { btnOutline, btnPrimary } from "./ui_tone.js";

const TEACHER_LOOK = 0.6;
const POLL_MS = 1000;
const POLL_TRIES = 5;

const VERDICT = {
  correct: "对",
  incorrect: "错",
  partial: "部分对",
  unsure: "不确定",
};

const JUDGED = {
  local: "本机判",
  model: "模型判",
};

const REASON = {
  timeout: "超时",
  auth_failed: "鉴权失败",
  model_output_invalid: "输出不合格",
  network: "网络不通",
  interrupted: "中断",
  model_not_found: "模型不对",
  ai_provider_incomplete: "未配置",
  failed: "失败",
  ai_daily_limit: "已达今日上限",
  ai_run_in_progress: "识别中",
};

export function AiPanel({ intakeId, call, initialRun, paperId, pageNo, onFinished }) {
  const storageKey = "k12-ai-run:" + intakeId;
  const [run, setRun] = useState(initialRun || null);
  const [note, setNote] = useState("");
  const [pending, setPending] = useState(false);
  const [stalled, setStalled] = useState(false);
  const finished = useRef(onFinished);
  finished.current = onFinished;
  const status = run ? run.status : "";
  const runId = run ? run.run_id : "";

  useEffect(() => {
    if (initialRun) return undefined;
    const saved = sessionStorage.getItem(storageKey);
    if (!saved) return undefined;
    let stop = false;
    call("/api/practice/ai-runs/" + saved)
      .then((body) => {
        if (!stop) setRun(body);
      })
      .catch((reason) => {
        if (!stop) setNote(label(reason && reason.code));
      });
    return () => {
      stop = true;
    };
  }, [storageKey, initialRun, call]);

  useEffect(() => {
    if (status !== "queued" && status !== "running") return undefined;
    if (!runId || stalled) return undefined;
    let stop = false;
    let timer = 0;
    let misses = 0;
    /** The next question waits for the last answer, so a slow server is not asked twice. */
    function ask() {
      call("/api/practice/ai-runs/" + runId)
        .then((body) => {
          if (stop) return;
          misses = 0;
          setRun(body);
          if (body && (body.status === "queued" || body.status === "running")) timer = window.setTimeout(ask, POLL_MS);
          else if (body && body.status === "succeeded" && finished.current) finished.current();
        })
        .catch(() => {
          if (stop) return;
          misses += 1;
          if (misses >= POLL_TRIES) setStalled(true);
          else timer = window.setTimeout(ask, POLL_MS);
        });
    }
    timer = window.setTimeout(ask, POLL_MS);
    return () => {
      stop = true;
      window.clearTimeout(timer);
    };
  }, [status, runId, call, stalled]);

  function start() {
    if (pending) return;
    setPending(true);
    setNote("");
    const posted = paperId && pageNo
      ? collectItemCrops({ call, paperId, pageNo, intakeId }).then(
          (crops) => (crops && Object.keys(crops).length ? JSON.stringify({ item_crops: crops }) : "{}"),
          () => "{}",
        )
      : Promise.resolve("{}");
    posted.then((body) => call("/api/practice/intake/" + intakeId + "/ai-runs", { method: "POST", body }))
      .then((body) => {
        sessionStorage.setItem(storageKey, body.run_id);
        setRun({ run_id: body.run_id, status: body.status || "queued", suggestions: [] });
      })
      .catch((reason) => setNote(label(reason && reason.code)))
      .finally(() => setPending(false));
  }

  const busy = pending || status === "queued" || status === "running";
  const mismatch = run && (run.external_match === "mismatch" || run.page_match === "mismatch");
  const failed = status === "failed";

  return (
    <div className="flex flex-col gap-gutter-sm">
      <div className="flex flex-wrap items-center gap-gutter-sm">
        <p className="font-body text-body-md text-light-on-surface-variant">AI 建议，老师确认前不算结果</p>
        <span className={failed ? "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-light-error-container text-light-error font-label text-label-sm" : status === "succeeded" ? "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-success-container text-on-success-container font-label text-label-sm" : "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-light-surface-container text-light-on-surface-variant font-label text-label-sm"}>状态：{statusText(status)}</span>
        <button type="button" className={failed ? btnOutline : btnPrimary} onClick={start} disabled={busy}>
          {failed ? "重试" : "AI 识别"}
        </button>
      </div>
      {mismatch ? <p className="font-body text-body-md text-light-error">照片上的学号或页码和这张卷对不上，请核对</p> : null}
      {failed ? <p>{label(run.error_code)}</p> : null}
      {note ? <p>{note}</p> : null}
      {stalled ? (
        <div role="alert" className="flex flex-wrap items-center gap-gutter-sm">
          <p className="font-body text-body-md text-light-error">识别进度没有读到，识别可能还在进行</p>
          <button type="button" className={btnOutline} onClick={() => setStalled(false)}>继续查看</button>
        </div>
      ) : null}
      {status === "succeeded" ? (
        <ul className="divide-y divide-light-outline-variant list-none p-0 m-0">
          {(run.suggestions || []).map((item) => (
            <li key={item.order_no} className="py-gutter-xs font-body text-body-md">
              转写 {item.transcription} 置信度 {item.confidence} 建议 {VERDICT[item.verdict] || item.verdict} 依据{" "}
              {item.reason} {JUDGED[item.judged_by] || item.judged_by}
              {item.unreadable || item.confidence < TEACHER_LOOK ? " 需要老师看" : ""}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function statusText(status) {
  if (status === "queued" || status === "running") return "识别中";
  if (status === "succeeded") return "完成";
  if (status === "failed") return "失败";
  return "未识别";
}

function label(code) {
  return REASON[code] || "失败";
}
