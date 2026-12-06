/** One paper, one conclusion per item. A suggestion is not a result until the teacher saves it. */

import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AiPanel } from "./ai_panel.jsx";
import { boxTone, overlayBoxes, pageOfItem, wantsCloseup } from "./grade_boxes.js";
import { GradePhotos } from "./grade_photos.jsx";
import { HandwritingCrop } from "./handwriting_crop.jsx";
import { preparePhoto } from "./intake_decode.js";
import { studentLabel } from "./student_label.js";
import { formatMathText, mathSnippet } from "./math_text.js";
import { btnOutline, btnPrimary, field } from "./ui_tone.js";

const actionPrimary = btnPrimary + " w-full min-w-0 whitespace-normal break-words max-lg:min-h-12";
const actionOutline = btnOutline + " w-full min-w-0 whitespace-normal break-words max-lg:min-h-12";

const VERDICT = {
  correct: "对",
  incorrect: "错",
  partial: "部分对",
  blank: "空白",
  unsure: "不确定",
};

const JUDGED = {
  local: "本机判",
  model: "模型判",
};

const TYPE = {
  single_choice: "选择",
  multiple_choice: "多选",
  fill_blank: "填空",
  solution: "解答",
  composite: "综合",
};

const REFUSAL = {
  cannot_adopt_unsure: "不确定的建议不能采用",
  suggestion_stale: "这张照片已经换过，请重新识别或手评",
  suggestion_required: "当前没有建议，请手评",
};

const RETRY = ["incorrect", "partial", "blank"];

const FOLLOW = {
  no_retry_items: "暂无可再练的已确认错题",
  decision_required: "有题还没有老师结论，不能再出练习",
  invalid_order_no: "题号无效",
  retired: "有题已经停用，不能再出练习",
  question_retired: "有题已经停用，不能再出练习",
  formula_unsupported: "有公式暂不支持排版，不能再出练习",
  formula_unstructured: "有公式还没拆开，不能再出练习",
  formula_too_wide: "有公式比一行宽，不能再出练习",
  item_too_long: "有题放不进一页，不能再出练习",
  permission_denied: "没有权限为这张卷再出练习",
  not_found: "找不到这张卷",
};

function visibleIdentity(studentId, rows, printed) {
  const label = studentLabel(studentId, rows, printed);
  const row = (rows || []).find((item) => item && item.student_id === studentId);
  const external = String(printed || (row && row.external_id) || "").trim();
  const name = String((row && row.name) || "").trim();
  if (!external && !name) return "";
  return label;
}

function quietCall(call, path) {
  try {
    return Promise.resolve(call(path)).then((body) => body, () => null);
  } catch {
    return Promise.resolve(null);
  }
}

export function GradePage({ paperId, call, papers = null, onSwitchPaper = null }) {
  const navigate = useNavigate();
  const [review, setReview] = useState(null);
  const [note, setNote] = useState("");
  const [preview, setPreview] = useState(null);
  const [editing, setEditing] = useState(null);
  const [draft, setDraft] = useState({ verdict: "correct", transcript: "", comment: "" });
  const [pageNo, setPageNo] = useState("1");
  const [picked, setPicked] = useState([]);
  const [follow, setFollow] = useState(null);
  const [followCount, setFollowCount] = useState(0);
  const [followNote, setFollowNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [roster, setRoster] = useState({ paper: null, rows: [], papers: [] });
  const [selectedOrder, setSelectedOrder] = useState(0);
  const [focusPage, setFocusPage] = useState(0);
  const [focusTick, setFocusTick] = useState(0);
  const [live, setLive] = useState({ pageNo: 0, intakeId: "", url: "" });

  useEffect(() => {
    let stop = false;
    call("/api/practice/papers/" + paperId + "/review")
      .then((body) => {
        if (!stop) {
          setReview(body);
          setPicked(defaultRetry(body));
        }
      })
      .catch((reason) => {
        if (!stop) setNote(label(reason));
      });
    return () => {
      stop = true;
    };
  }, [paperId, call]);

  useEffect(() => {
    let stop = false;
    Promise.all([quietCall(call, "/api/practice/papers"), quietCall(call, "/api/students")]).then(([papersBody, studentsBody]) => {
      if (stop) return;
      const list = papersBody && Array.isArray(papersBody.papers) ? papersBody.papers : [];
      const paper = list.find((row) => row && row.paper_id === paperId) || null;
      const rows = studentsBody && Array.isArray(studentsBody.students) ? studentsBody.students : [];
      setRoster({ paper, rows, papers: list });
    });
    return () => {
      stop = true;
    };
  }, [paperId, call]);

  function refresh(body) {
    setReview(body);
    setPicked(defaultRetry(body));
    setNote("");
    setEditing(null);
  }

  function fail(reason) {
    setNote(label(reason));
  }

  function adopt(orderNo) {
    call(decisionUrl(paperId, orderNo), { method: "PUT", body: JSON.stringify({ action: "adopt" }) })
      .then(() => call("/api/practice/papers/" + paperId + "/review"))
      .then(refresh)
      .catch(fail);
  }

  function openEditor(orderNo, action) {
    setEditing({ orderNo, action });
    setDraft({ verdict: "correct", transcript: "", comment: "" });
    setNote("");
  }

  function saveEditor(event) {
    event.preventDefault();
    if (!editing) return;
    call(decisionUrl(paperId, editing.orderNo), {
      method: "PUT",
      body: JSON.stringify({
        action: editing.action,
        verdict: draft.verdict,
        corrected_transcription: draft.transcript,
        comment: draft.comment,
      }),
    })
      .then(() => call("/api/practice/papers/" + paperId + "/review"))
      .then(refresh)
      .catch(fail);
  }

  function askBulk() {
    setPreview(confidentOrders(review));
    setNote("");
  }

  function confirmBulk() {
    call("/api/practice/papers/" + paperId + "/decisions/adopt-confident", {
      method: "POST",
      body: "{}",
    })
      .then(() => call("/api/practice/papers/" + paperId + "/review"))
      .then((body) => {
        setPreview(null);
        refresh(body);
      })
      .catch(fail);
  }

  async function relocate(event) {
    const file = event.target.files && event.target.files[0];
    event.target.value = "";
    if (!file) return;
    try {
      const photo = await preparePhoto(file);
      const query = "?located_by=manual&replace=true";
      await call("/api/practice/papers/" + paperId + "/pages/" + pageNo + "/intake" + query, {
        method: "PUT",
        body: photo.blob,
        headers: { "Content-Type": "image/jpeg" },
      });
      refresh(await call("/api/practice/papers/" + paperId + "/review"));
    } catch (reason) {
      fail(reason);
    }
  }

  function toggleRetry(orderNo) {
    setPicked((current) => {
      const next = current.includes(orderNo)
        ? current.filter((value) => value !== orderNo)
        : current.concat(orderNo);
      return next.slice().sort((left, right) => left - right);
    });
  }

  function followUp() {
    const orderNos = picked.slice();
    setBusy(true);
    setFollowNote("");
    call("/api/practice/papers/" + paperId + "/follow-up", {
      method: "POST",
      body: JSON.stringify({ order_nos: orderNos }),
    })
      .then((body) => {
        setFollow(body);
        setFollowCount(orderNos.length);
        setBusy(false);
      })
      .catch((reason) => {
        setFollowNote(followLabel(reason));
        setBusy(false);
      });
  }

  function handFollow() {
    if (!follow) return;
    setBusy(true);
    setFollowNote("");
    call("/api/practice/papers/" + follow.paper_id + "/handout", { method: "POST", body: "{}" })
      .then((body) => {
        setFollow(body);
        setBusy(false);
      })
      .catch((reason) => {
        setFollowNote(followLabel(reason));
        setBusy(false);
      });
  }

  const items = review ? ranked(review.items || []) : [];
  const confirmed = items.filter((item) => item.decision);
  const pending = items.filter((item) => !item.decision);
  const firstPending = pending.length ? pending[0].order_no : 0;
  const mismatch = review ? review.mismatch_pages || [] : [];
  const studentId = (roster.paper && roster.paper.student_id) || (review && review.student_id) || "";
  const printed = (roster.paper && roster.paper.printed_external_id) || "";
  const identity = visibleIdentity(studentId, roster.rows, printed);
  const switchPapers = papers || roster.papers || [];
  const confident = confidentOrders(review);

  function switchPaper(next) {
    if (!next || next === paperId) return;
    if (onSwitchPaper) onSwitchPaper(next);
    else navigate("/papers/" + next + "/grade");
  }

  function locate(item) {
    setSelectedOrder(item.order_no);
    setFocusPage(pageOfItem(item));
    setFocusTick((value) => value + 1);
  }

  function selectFromPhoto(orderNo) {
    setSelectedOrder(orderNo);
    const node = document.getElementById("grade-card-" + orderNo);
    if (node && typeof node.scrollIntoView === "function") node.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  function rememberPage(next) {
    setLive((current) => {
      if (current.pageNo === next.pageNo && current.intakeId === next.intakeId && current.url === next.url) return current;
      return next;
    });
  }

  return (
    <main className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(340px,420px)] min-h-screen bg-light-surface min-w-0">
      <GradePhotos paperId={paperId} call={call} identity={identity} papers={switchPapers} onSwitch={switchPaper} confirmed={review ? review.confirmed : null} total={review ? review.total : null} boxes={overlayBoxes(items, selectedOrder)} selectedOrder={selectedOrder} onSelectOrder={selectFromPhoto} focusPage={focusPage} focusTick={focusTick} onPage={rememberPage} />
      <aside className="min-w-0 overflow-x-hidden break-words bg-light-surface border-l border-light-outline-variant p-gutter-lg max-lg:pb-24 flex flex-col justify-between gap-gutter-md">
      <div className="flex flex-col gap-gutter-md">
      <div className="flex flex-col gap-gutter-sm pb-gutter-md border-b border-light-outline-variant">
      <div className="flex items-center justify-between gap-gutter-sm">
        <span className="font-title text-title-lg text-light-on-surface">逐题复核与确认</span>
        {review ? <span className="font-mono text-mono-md text-light-on-surface-variant tabular-nums">已确认 {review.confirmed} / {review.total}</span> : null}
      </div>
      <p className="font-body text-body-md text-light-on-surface-variant">AI 建议只有经老师采用或改判后才算结果</p>
      {review && review.done ? <p className="font-label text-label-md text-success">已批完</p> : null}
      <button type="button" className="w-full min-h-11 px-gutter-md rounded-md bg-light-surface-container-low border border-light-outline-variant text-light-primary font-label text-label-lg" onClick={askBulk}>
        采用全部高把握本机判结果 ({confident.length} 题)
      </button>
      {mismatch.length ? (
        <p className="text-light-error font-body text-body-md">照片上的学号或页码和这张卷对不上，请核对</p>
      ) : null}
      {mismatch.length ? (
        <div className="flex flex-wrap items-center gap-gutter-sm">
          <label>
            页
            <select className={field} aria-label="重新定位的页" value={pageNo} onChange={(event) => setPageNo(event.target.value)}>
              {mismatch.map((page) => (
                <option key={page} value={page}>第 {page} 页</option>
              ))}
            </select>
          </label>
          <label className="relative inline-flex items-center justify-center min-h-12 px-gutter-md rounded border border-light-outline-variant bg-light-surface-container-lowest font-label text-label-lg">
            重新定位这张照片
            <input className="sr-only" type="file" accept="image/*" aria-label="重新定位这张照片" onChange={relocate} />
          </label>
        </div>
      ) : null}
      {preview ? (
        <div role="dialog" aria-label="确认采用" className="border border-light-primary rounded-md p-gutter-md bg-light-on-primary-container flex flex-col gap-gutter-sm">
          <p>{preview.length ? "将采用第 " + preview.join("、") + " 题" : "没有可一次采用的题"}</p>
          <div className="flex flex-wrap items-center gap-gutter-sm">
            <button type="button" className={btnPrimary} onClick={confirmBulk} disabled={!preview.length}>确认采用</button>
            <button type="button" className={btnOutline} onClick={() => setPreview(null)}>取消</button>
          </div>
        </div>
      ) : null}
      {note ? <p className="text-light-error font-body text-body-md">{note}</p> : null}
      {live.intakeId ? <AiPanel intakeId={live.intakeId} call={call} paperId={paperId} pageNo={live.pageNo} /> : null}
      </div>
      <ol className="flex flex-col gap-gutter-sm list-none p-0 m-0">
        {items.map((item) => (
          <GradeCard
            key={item.order_no}
            item={item}
            loud={!item.decision && (item.order_no === firstPending || Boolean(item.suggestion && item.suggestion.needs_review))}
            editing={editing && editing.orderNo === item.order_no ? editing : null}
            draft={draft}
            setDraft={setDraft}
            onAdopt={() => adopt(item.order_no)}
            onRevise={() => openEditor(item.order_no, "revise")}
            onManual={() => openEditor(item.order_no, "manual")}
            onSave={saveEditor}
            onCancel={() => setEditing(null)}
            selected={selectedOrder === item.order_no}
            onLocate={() => locate(item)}
            cropSrc={Number(live.pageNo) === pageOfItem(item) ? live.url : ""}
          />
        ))}
      </ol>
      </div>
      {review ? (
        <div className="border-t border-light-outline-variant pt-gutter-md flex flex-col gap-gutter-sm" aria-label="按错题生成再练纸卷">
          <ul className="flex flex-col gap-gutter-xs list-none p-0 m-0">
            {confirmed.map((item) => (
              <li key={item.order_no}>
                <label className="inline-flex items-center gap-gutter-sm font-body text-body-md">
                  <input type="checkbox" aria-label={"再练题 " + item.order_no} checked={picked.includes(item.order_no)} onChange={() => toggleRetry(item.order_no)} />
                  第 {item.order_no} 题 {VERDICT[item.decision.verdict] || item.decision.verdict}
                </label>
              </li>
            ))}
          </ul>
          {picked.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">暂无可再练的已确认错题</p> : null}
          <button type="button" className={btnPrimary} onClick={followUp} disabled={picked.length === 0 || busy}>
            按错题生成再练纸卷 ({picked.length} 题)
          </button>
          {followNote ? <p className="text-light-error font-body text-body-md">{followNote}</p> : null}
          {follow ? (
            <div className="flex flex-col gap-gutter-sm">
              <p>新卷号 {follow.paper_id}</p>
              <p>包含 {followCount} 题</p>
              <p>状态 {follow.status}</p>
              {follow.file_id ? <p><a href={"/api/practice/files/" + follow.file_id}>打开 PDF</a></p> : null}
              <button type="button" className={btnPrimary} onClick={handFollow} disabled={busy}>正式发放</button>
              <p><Link to="/">返回老师页</Link></p>
            </div>
          ) : null}
        </div>
      ) : null}
      </aside>
    </main>
  );
}

function GradeCard({ item, loud, editing, draft, setDraft, onAdopt, onRevise, onManual, onSave, onCancel, selected, onLocate, cropSrc }) {
  const suggestion = item.suggestion;
  const usable = Boolean(suggestion && !item.stale && suggestion.verdict !== "unsure");
  const canRevise = Boolean(suggestion && !item.stale);
  const actions = item.decision ? [] : actionButtons({ usable, canRevise, onAdopt, onRevise, onManual });
  const shell = cardShell(item, loud, selected, editing);
  return (
    <li className={suggestion && suggestion.needs_review ? "needs-review" : ""}>
      <article id={"grade-card-" + item.order_no} data-order-no={item.order_no} data-tone={boxTone(item, selected ? item.order_no : 0)} tabIndex={0} className={shell} onClick={() => onLocate()} onFocus={() => onLocate()}>
        <div className="flex items-start justify-between gap-gutter-sm min-w-0">
          <p className="font-title text-title-md min-w-0 break-words">第 {item.order_no} 题 · {TYPE[item.question_type] || item.question_type}</p>
          {item.decision ? (
            <span className="inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-success-container text-on-success-container font-label text-label-sm whitespace-normal break-words max-w-full text-right">
              老师已确认 · {VERDICT[item.decision.verdict] || item.decision.verdict}
            </span>
          ) : (
            <span className="inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-warning-container text-on-warning-container font-label text-label-sm whitespace-normal break-words max-w-full text-right">
              {suggestion ? "AI 建议 " + (VERDICT[suggestion.verdict] || suggestion.verdict) + " · 置信度 " + confidencePercent(suggestion.confidence) + "%" : "待手评"}
              {suggestion && suggestion.needs_review ? " · 需要老师看" : ""}
            </span>
          )}
        </div>
        {item.decision ? (
          <p className="font-body text-body-md text-light-on-surface-variant">
            {snippet(item.stem)} · 标准答案 {formatMathText(item.standard_answer)}
            {item.decision.comment ? " · 评语 " + item.decision.comment : ""}
          </p>
        ) : (
          <div className="bg-light-surface-container-low rounded-md p-gutter-sm flex flex-col gap-gutter-xs font-body text-body-md">
            <p>{formatMathText(item.stem)}</p>
            {suggestion ? <p>识别转写 {suggestion.transcription || "（空）"} · {JUDGED[suggestion.judged_by] || suggestion.judged_by}</p> : <p>没有 AI 建议</p>}
            <p>标准答案 {formatMathText(item.standard_answer)}</p>
            {item.stale ? <p>这张照片已经换过，请重新识别或手评</p> : null}
            {suggestion && suggestion.verdict === "unsure" ? <p>不确定，请手评</p> : null}
          </div>
        )}
        {(item.boxes || []).length ? (
          <button type="button" className="min-h-11 self-start px-gutter-sm font-label text-label-md text-light-primary" onClick={(event) => { event.stopPropagation(); onLocate(); }}>定位到原图</button>
        ) : null}
        <HandwritingCrop src={cropSrc} boxes={item.boxes || []} pageNo={pageOfItem(item)} active={wantsCloseup(item, Boolean(editing))} />
        {item.decision ? (
          <div className="flex justify-end">
            <button type="button" className="min-h-11 px-gutter-sm font-label text-label-md text-light-primary" onClick={canRevise ? onRevise : onManual}>修改</button>
          </div>
        ) : (
          <div className={(actions.length >= 3 ? "grid grid-cols-1 lg:grid-cols-3 gap-gutter-sm" : "grid grid-cols-1 lg:grid-cols-2 gap-gutter-sm") + " min-w-0"}>{actions}</div>
        )}
        {editing ? (
          <form className="bg-light-surface-container-low rounded-md p-gutter-sm flex flex-col gap-gutter-sm" onSubmit={onSave}>
            <label>
              结论
              <select className={field} aria-label="结论" value={draft.verdict} onChange={(event) => setDraft({ ...draft, verdict: event.target.value })}>
                <option value="correct">对</option>
                <option value="incorrect">错</option>
                <option value="partial">部分对</option>
                <option value="blank">空白</option>
              </select>
            </label>
            <label>
              修正转写
              <input className={field} aria-label="修正转写" value={draft.transcript} onChange={(event) => setDraft({ ...draft, transcript: event.target.value })} />
            </label>
            <label>
              评语
              <input className={field} aria-label="评语" value={draft.comment} onChange={(event) => setDraft({ ...draft, comment: event.target.value })} />
            </label>
            <div className="flex flex-wrap items-center gap-gutter-sm">
              <button type="submit" className={btnPrimary}>{editing.action === "manual" ? "保存手评" : "保存改判"}</button>
              <button type="button" className={btnOutline} onClick={onCancel}>取消</button>
            </div>
          </form>
        ) : null}
      </article>
    </li>
  );
}

function cardShell(item, loud, selected, editing) {
  const fit = " min-w-0 break-words w-full";
  if (selected && !editing) return "bg-light-surface-container-lowest border-2 border-light-primary rounded-lg p-gutter-md flex flex-col gap-gutter-sm" + fit;
  if (item.decision) return "bg-light-surface-container-low border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-sm" + fit;
  if (loud) return "bg-light-surface-container-lowest border-2 border-light-primary rounded-lg p-gutter-md flex flex-col gap-gutter-sm" + fit;
  return "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-sm" + fit;
}

function actionButtons({ usable, canRevise, onAdopt, onRevise, onManual }) {
  const buttons = [];
  if (usable) {
    buttons.push(<button key="adopt" type="button" className={actionPrimary} onClick={onAdopt}>确认采纳</button>);
  }
  if (canRevise) {
    buttons.push(<button key="revise" type="button" className={actionOutline} onClick={onRevise}>改判</button>);
  }
  if (!usable || canRevise) {
    buttons.push(<button key="manual" type="button" className={actionOutline} onClick={onManual}>手评批注</button>);
  }
  return buttons;
}

function confidencePercent(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "0";
  const percent = number <= 1 ? number * 100 : number;
  return String(Math.round(percent));
}

function ranked(items) {
  return [...items].sort((left, right) => {
    const leftFirst = left.suggestion && left.suggestion.needs_review ? 0 : 1;
    const rightFirst = right.suggestion && right.suggestion.needs_review ? 0 : 1;
    if (leftFirst !== rightFirst) return leftFirst - rightFirst;
    return left.order_no - right.order_no;
  });
}

function confidentOrders(review) {
  if (!review) return [];
  return (review.items || [])
    .filter((item) => {
      const suggestion = item.suggestion;
      if (!suggestion || item.decision) return false;
      return (
        suggestion.judged_by === "local" &&
        suggestion.confidence >= review.threshold &&
        suggestion.verdict !== "unsure"
      );
    })
    .map((item) => item.order_no);
}

function defaultRetry(review) {
  return (review && review.items ? review.items : [])
    .filter((item) => item.decision && RETRY.includes(item.decision.verdict))
    .map((item) => item.order_no)
    .sort((left, right) => left - right);
}

function followLabel(reason) {
  const code = reason && reason.code;
  return FOLLOW[code] || (reason && reason.message) || "再出练习失败";
}

function decisionUrl(paperId, orderNo) {
  return "/api/practice/papers/" + paperId + "/items/" + orderNo + "/decision";
}

function snippet(stem) {
  const text = mathSnippet(stem, 24);
  const full = formatMathText(stem);
  return full.length > text.length ? text + "…" : text;
}

function label(reason) {
  const code = reason && reason.code;
  return REFUSAL[code] || (reason && reason.message) || "失败";
}
