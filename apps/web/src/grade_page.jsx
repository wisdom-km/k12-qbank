/** One paper, one conclusion per item. A suggestion is not a result until the teacher saves it. */

import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AiPanel } from "./ai_panel.jsx";
import { boxTone, overlayBoxes, pageOfItem, wantsCloseup } from "./grade_boxes.js";
import { GradePhotos } from "./grade_photos.jsx";
import { HandwritingCrop } from "./handwriting_crop.jsx";
import { preparePhoto } from "./intake_decode.js";
import { studentLabel } from "./student_label.js";
import { formatMathText, mathSnippet } from "./math_text.js";
import { requestBadgeRefresh } from "./nav_state.js";
import { btnOutline, btnPrimary, btnText, field, verdictHint, verdictOff, verdictOn } from "./ui_tone.js";

const VERDICT = {
  correct: "对",
  incorrect: "错",
  partial: "部分对",
  blank: "空白",
  unsure: "不确定",
};

const CHOICES = ["correct", "incorrect", "partial", "blank"];

const KEY_VERDICT = { 1: "correct", 2: "incorrect", 3: "partial", 4: "blank" };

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
  intake_ownership_conflict: "这张照片已归属其他试卷或页面，请核对后再上传",
  intake_photo_required: "该题所在页面尚未收到作答照片，请先收卷拍照后再批改",
  decision_conflict: "这份结论已经更新，请刷新后再改",
  evidence_changed: "原图已更换，请刷新后再复核",
  batch_preview_required: "请先核对批量确认预览，再提交这一组题目",
  batch_preview_changed: "预览之后卷面有变化，这一组没有写入",
  decision_needs_recheck: "这道题正在待复核，不能计入再练",
};

const DIFF_REASON = {
  photo_missing: "缺作答照片",
  photo_changed: "原图已更换",
  suggestion_changed: "AI 建议已更新",
  decision_changed: "教师结论已更新",
  set_changed: "可批采题目集合已变化",
};

const RETRY = ["incorrect", "partial", "blank"];

const FOLLOW = {
  no_retry_items: "暂无可再练的已确认错题",
  decision_required: "有题还没有老师结论，不能再出练习",
  decision_needs_recheck: "这道题正在待复核，不能计入再练",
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

function emptyDraft() {
  return { transcript: "", comment: "" };
}

function wordsOf(item) {
  const decision = item && item.decision;
  return {
    transcript: (decision && decision.corrected_transcription) || "",
    comment: (decision && decision.comment) || "",
  };
}

function emptyLive() {
  return { pageNo: 0, intakeId: "", url: "" };
}

function normalizeMismatch(body) {
  const raw = body && Array.isArray(body.mismatch_pages) ? body.mismatch_pages : [];
  const pages = [];
  for (const value of raw) {
    const number = Number(value);
    if (Number.isInteger(number) && number > 0 && !pages.includes(number)) pages.push(number);
  }
  return pages;
}

function pageForMismatch(current, mismatch) {
  if (mismatch.length === 0) return "";
  if (mismatch.length === 1) return String(mismatch[0]);
  if (mismatch.some((page) => String(page) === String(current))) return String(current);
  return "";
}

function loadLabel(reason) {
  const code = reason && reason.code;
  if (code && REFUSAL[code]) return REFUSAL[code];
  const message = reason && reason.message ? String(reason.message) : "";
  if (!message || /failed to fetch|load failed|networkerror/i.test(message)) {
    return "无法连接到服务，请检查网络后重试";
  }
  return message;
}

export function GradePage({ paperId, call, papers = null, onSwitchPaper = null, onLoadMore = null }) {
  const navigate = useNavigate();
  const activePaperRef = useRef(paperId);
  activePaperRef.current = paperId;
  const genRef = useRef(0);
  const reviewRef = useRef(null);
  const keysRef = useRef(() => {});
  const advanceRef = useRef(false);
  const [trackedPaper, setTrackedPaper] = useState(paperId);
  const [reloadKey, setReloadKey] = useState(0);
  const [review, setReview] = useState(null);
  const [note, setNote] = useState("");
  const [preview, setPreview] = useState(null);
  const [editing, setEditing] = useState(null);
  const [draft, setDraft] = useState(emptyDraft);
  const [pageNo, setPageNo] = useState("");
  const [picked, setPicked] = useState([]);
  const [follow, setFollow] = useState(null);
  const [followCount, setFollowCount] = useState(0);
  const [followNote, setFollowNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [saving, setSaving] = useState(0);
  const [lastSaved, setLastSaved] = useState(null);
  const [roster, setRoster] = useState({ paper: null, rows: [], papers: [] });
  const [selectedOrder, setSelectedOrder] = useState(0);
  const [focusPage, setFocusPage] = useState(0);
  const [focusTick, setFocusTick] = useState(0);
  const [live, setLive] = useState(emptyLive);
  const [loadStatus, setLoadStatus] = useState("loading");
  const switched = trackedPaper !== paperId;
  if (switched) {
    setTrackedPaper(paperId);
    genRef.current += 1;
    setLoadStatus("loading");
    setReview(null);
    setPreview(null);
    setEditing(null);
    setDraft(emptyDraft());
    setPageNo("");
    setPicked([]);
    setFollow(null);
    setFollowCount(0);
    setFollowNote("");
    setBusy(false);
    setBulkBusy(false);
    setSaving(0);
    setLastSaved(null);
    setLive(emptyLive());
    setSelectedOrder(0);
    setFocusPage(0);
    setNote("");
    setRoster({ paper: null, rows: [], papers: [] });
  }
  const shownReview = switched ? null : review;
  const shownNote = switched ? "" : note;
  const shownPreview = switched ? null : preview;
  const shownEditing = switched ? null : editing;
  const shownDraft = switched ? emptyDraft() : draft;
  const shownPage = switched ? "" : pageNo;
  const shownPicked = switched ? [] : picked;
  const shownFollow = switched ? null : follow;
  const shownFollowCount = switched ? 0 : followCount;
  const shownFollowNote = switched ? "" : followNote;
  const shownLive = switched ? emptyLive() : live;
  const shownSelected = switched ? 0 : selectedOrder;
  const shownFocus = switched ? 0 : focusPage;
  const shownStatus = switched ? "loading" : loadStatus;
  const shownRoster = switched ? { paper: null, rows: [], papers: [] } : roster;
  reviewRef.current = shownReview;
  const mismatch = normalizeMismatch(shownReview);
  const validPageNo = pageForMismatch(shownPage, mismatch);
  if (!switched && shownPage !== validPageNo) setPageNo(validPageNo);

  function sameGen(targetPaperId, reqGen) {
    return activePaperRef.current === targetPaperId && genRef.current === reqGen;
  }

  function canWrite() {
    if (shownStatus !== "ready" || !shownReview) return false;
    if (shownReview.paper_id && shownReview.paper_id !== paperId) return false;
    return activePaperRef.current === paperId;
  }

  function applyReview(body, options) {
    setReview(body);
    setPicked(defaultRetry(body));
    if (!(options && options.preserveNote)) setNote("");
    const keep = options && options.savedOrder;
    setEditing((current) => (keep && current && current.orderNo !== keep ? current : null));
    if (keep || (options && options.wrote)) requestBadgeRefresh();
    setLoadStatus("ready");
    setPageNo((current) => pageForMismatch(current, normalizeMismatch(body)));
  }

  /** New suggestions appear on the cards. An open edit stays open. */
  function showSuggestions() {
    const targetPaperId = paperId;
    const reqGen = genRef.current;
    call("/api/practice/papers/" + targetPaperId + "/review")
      .then((body) => {
        if (!body || !sameGen(targetPaperId, reqGen)) return;
        if (body.paper_id && body.paper_id !== targetPaperId) return;
        applyReview(body, { preserveNote: true, savedOrder: -1 });
      })
      .catch(() => {
        if (sameGen(targetPaperId, reqGen)) setNote("识别完成，但建议没有载入，请刷新页面");
      });
  }

  function settleConflict(targetPaperId, reqGen, reason) {
    const message = reason && reason.code === "batch_preview_changed" ? differenceNote(reason) : label(reason);
    setEditing(null);
    setPreview(null);
    call("/api/practice/papers/" + targetPaperId + "/review")
      .then((body) => {
        if (!body || !sameGen(targetPaperId, reqGen)) return;
        if (body.paper_id && body.paper_id !== targetPaperId) return;
        applyReview(body, { preserveNote: true });
        setNote(message);
      })
      .catch(() => {
        if (!sameGen(targetPaperId, reqGen)) return;
        setNote(message);
      });
  }

  useEffect(() => {
    const reqPaperId = paperId;
    const reqGen = genRef.current;
    let stop = false;
    call("/api/practice/papers/" + reqPaperId + "/review")
      .then((body) => {
        if (stop || !sameGen(reqPaperId, reqGen)) return;
        if (body && body.paper_id && body.paper_id !== reqPaperId) return;
        applyReview(body);
      })
      .catch((reason) => {
        if (stop || !sameGen(reqPaperId, reqGen)) return;
        setNote(loadLabel(reason));
        setLoadStatus("error");
      });
    return () => {
      stop = true;
    };
  }, [paperId, call, reloadKey]);

  useEffect(() => {
    const reqPaperId = paperId;
    const reqGen = genRef.current;
    let stop = false;
    const papersPromise = papers ? Promise.resolve({ papers }) : quietCall(call, "/api/practice/papers");
    Promise.all([papersPromise, quietCall(call, "/api/students")]).then(([papersBody, studentsBody]) => {
      if (stop || !sameGen(reqPaperId, reqGen)) return;
      const list = papersBody && Array.isArray(papersBody.papers) ? papersBody.papers : [];
      const paper = list.find((row) => row && row.paper_id === reqPaperId) || null;
      const rows = studentsBody && Array.isArray(studentsBody.students) ? studentsBody.students : [];
      setRoster({ paper, rows, papers: list });
    });
    return () => {
      stop = true;
    };
  }, [paperId, call, reloadKey, papers]);

  function retryLoad() {
    genRef.current += 1;
    setLoadStatus("loading");
    setReview(null);
    setNote("");
    setPreview(null);
    setEditing(null);
    setReloadKey((value) => value + 1);
  }

  function fail(reason) {
    setNote(label(reason));
  }

  /** One tap is one teacher conclusion. Tapping what the suggestion says adopts it; anything else is the teacher's own. */
  function judge(item, verdict) {
    if (!canWrite() || saving || !item || item.intake_status !== "received" || !CHOICES.includes(verdict)) return;
    const orderNo = item.order_no;
    const words = shownEditing && shownEditing.orderNo === orderNo ? shownDraft : wordsOf(item);
    const settled = Boolean(item.decision && !item.needs_recheck);
    if (settled && item.decision.verdict === verdict && !shownEditing) return;
    const fresh = Boolean(item.suggestion && !item.stale);
    const plain = !settled && !words.comment && !words.transcript;
    const adopting = fresh && plain && item.suggestion.verdict === verdict;
    const fields = adopting
      ? { action: "adopt" }
      : { action: fresh ? "revise" : "manual", verdict, corrected_transcription: words.transcript, comment: words.comment };
    setSaving(orderNo);
    setSelectedOrder(orderNo);
    setLastSaved(null);
    const targetPaperId = paperId;
    const reqGen = genRef.current;
    call(decisionUrl(targetPaperId, orderNo), {
      method: "PUT",
      body: JSON.stringify(decisionPayload(reviewRef.current, orderNo, fields)),
    })
      .then(() => {
        if (!sameGen(targetPaperId, reqGen)) return null;
        return call("/api/practice/papers/" + targetPaperId + "/review");
      })
      .then((body) => {
        if (!body || !sameGen(targetPaperId, reqGen)) return;
        if (body.paper_id && body.paper_id !== targetPaperId) return;
        advanceRef.current = !settled;
        setLastSaved({ orderNo, verdict });
        applyReview(body, { savedOrder: orderNo });
      })
      .catch((reason) => {
        if (!sameGen(targetPaperId, reqGen)) return;
        if (reason && (reason.code === "decision_conflict" || reason.code === "evidence_changed")) {
          settleConflict(targetPaperId, reqGen, reason);
          return;
        }
        fail(reason);
      })
      .finally(() => {
        if (sameGen(targetPaperId, reqGen)) setSaving(0);
      });
  }

  function openEditor(item) {
    setSelectedOrder(item.order_no);
    setEditing({ orderNo: item.order_no });
    setDraft(wordsOf(item));
    setNote("");
  }

  function saveWords(event, item) {
    event.preventDefault();
    if (!item.decision || item.needs_recheck) {
      setNote("请点一个结论，评语会一起保存");
      return;
    }
    judge(item, item.decision.verdict);
  }

  function askBulk() {
    if (!canWrite() || bulkBusy) return;
    const prepared = previewItems(shownReview);
    setPreview({
      expected_threshold: prepared.expected_threshold,
      operation_key: operationKey(),
      items: prepared.items.map((item) => ({ ...item })),
    });
    setNote("");
  }

  function confirmBulk() {
    if (!canWrite() || bulkBusy) return;
    const frozen = shownPreview;
    if (!frozen || !Array.isArray(frozen.items) || frozen.items.length === 0) {
      setNote("请先核对批量确认预览，再提交这一组题目");
      return;
    }
    const snapshot = {
      expected_threshold: frozen.expected_threshold,
      operation_key: frozen.operation_key,
      items: frozen.items.map((item) => ({ ...item })),
    };
    const targetPaperId = paperId;
    const reqGen = genRef.current;
    setBulkBusy(true);
    call("/api/practice/papers/" + targetPaperId + "/decisions/adopt-confident", {
      method: "POST",
      body: JSON.stringify(snapshot),
    })
      .then(() => {
        if (!sameGen(targetPaperId, reqGen)) return null;
        return call("/api/practice/papers/" + targetPaperId + "/review");
      })
      .then((body) => {
        if (!body || !sameGen(targetPaperId, reqGen)) return;
        if (body.paper_id && body.paper_id !== targetPaperId) return;
        setPreview(null);
        applyReview(body, { wrote: true });
      })
      .catch((reason) => {
        if (!sameGen(targetPaperId, reqGen)) return;
        if (reason && reason.code === "batch_preview_changed") {
          settleConflict(targetPaperId, reqGen, reason);
          return;
        }
        fail(reason);
      })
      .finally(() => {
        if (!sameGen(targetPaperId, reqGen)) return;
        setBulkBusy(false);
      });
  }

  async function relocate(event) {
    const file = event.target.files && event.target.files[0];
    event.target.value = "";
    if (!file) return;
    const targetPage = Number(validPageNo);
    const opened = normalizeMismatch(reviewRef.current);
    if (shownStatus !== "ready" || !paperId || !opened.includes(targetPage)) {
      setNote("请先选择异常页");
      return;
    }
    const targetPaperId = paperId;
    const reqGen = genRef.current;
    try {
      const photo = await preparePhoto(file);
      const latest = normalizeMismatch(reviewRef.current);
      if (activePaperRef.current !== targetPaperId || genRef.current !== reqGen || !latest.includes(targetPage)) {
        setNote("纸卷或异常页已变化，请重新确认后再上传");
        return;
      }
      const query = "?located_by=manual&replace=true";
      await call("/api/practice/papers/" + targetPaperId + "/pages/" + targetPage + "/intake" + query, {
        method: "PUT",
        body: photo.blob,
        headers: { "Content-Type": "image/jpeg" },
      });
      if (!sameGen(targetPaperId, reqGen)) return;
      const body = await call("/api/practice/papers/" + targetPaperId + "/review");
      if (!sameGen(targetPaperId, reqGen)) return;
      if (body && body.paper_id && body.paper_id !== targetPaperId) return;
      applyReview(body, { wrote: true });
    } catch (reason) {
      if (!sameGen(targetPaperId, reqGen)) return;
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
    if (!canWrite()) return;
    const targetPaperId = paperId;
    const reqGen = genRef.current;
    const orderNos = shownPicked.slice();
    setBusy(true);
    setFollowNote("");
    call("/api/practice/papers/" + targetPaperId + "/follow-up", {
      method: "POST",
      body: JSON.stringify({ order_nos: orderNos }),
    })
      .then((body) => {
        if (!sameGen(targetPaperId, reqGen)) return;
        setFollow(body);
        setFollowCount(orderNos.length);
        setBusy(false);
      })
      .catch((reason) => {
        if (!sameGen(targetPaperId, reqGen)) return;
        setFollowNote(followLabel(reason));
        setBusy(false);
      });
  }

  function handFollow() {
    if (!shownFollow) return;
    const targetPaperId = paperId;
    const reqGen = genRef.current;
    const followId = shownFollow.paper_id;
    setBusy(true);
    setFollowNote("");
    call("/api/practice/papers/" + followId + "/handout", { method: "POST", body: "{}" })
      .then((body) => {
        if (!sameGen(targetPaperId, reqGen)) return;
        setFollow(body);
        setBusy(false);
      })
      .catch((reason) => {
        if (!sameGen(targetPaperId, reqGen)) return;
        setFollowNote(followLabel(reason));
        setBusy(false);
      });
  }

  const items = shownReview ? ranked(shownReview.items || []) : [];
  const confirmed = items.filter((item) => item.decision && !item.needs_recheck);
  const awaitingRecheck = items.some((item) => item.needs_recheck);
  const pending = items.filter((item) => !item.decision || item.needs_recheck);
  const openOrder = shownEditing ? shownEditing.orderNo : shownSelected || (pending.length ? pending[0].order_no : 0);
  const studentId = (shownRoster.paper && shownRoster.paper.student_id) || (shownReview && shownReview.student_id) || "";
  const printed = (shownRoster.paper && shownRoster.paper.printed_external_id) || "";
  const identity = visibleIdentity(studentId, shownRoster.rows, printed);
  const switchPapers = papers || shownRoster.papers || [];
  const nextPaper = switchPapers.find((row) => row && row.paper_id !== paperId && row.has_received && Number(row.total_items) > 0 && Number(row.confirmed_items) < Number(row.total_items)) || null;
  const liveBulk = previewItems(shownReview);
  const bulkCount = shownPreview && Array.isArray(shownPreview.items) ? shownPreview.items.length : liveBulk.items.length;

  function switchPaper(next) {
    if (!next || next === paperId) return;
    if (shownPreview || shownEditing) {
      let proceed = true;
      try {
        if (typeof window.confirm === "function") {
          const answer = window.confirm("当前卷还有未保存的批改，切换后将放弃。继续切换？");
          proceed = answer !== false;
        }
      } catch {
        proceed = true;
      }
      if (!proceed) return;
    }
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

  const ready = shownStatus === "ready";

  function moveTo(item) {
    if (!item) return;
    locate(item);
    const node = document.getElementById("grade-card-" + item.order_no);
    if (node && typeof node.scrollIntoView === "function") node.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  // One listener for the page. The ref always holds the handler of the last render.
  keysRef.current = (event) => {
    if (!ready || shownPreview || event.ctrlKey || event.metaKey || event.altKey || event.repeat) return;
    const tag = event.target && event.target.tagName;
    if (event.key === "Escape" && shownEditing) {
      setEditing(null);
      return;
    }
    if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
    const at = items.findIndex((item) => item.order_no === openOrder);
    const key = event.key.toLowerCase();
    if (key === "j" || key === "k") {
      event.preventDefault();
      moveTo(at < 0 ? items[0] : items[at + (key === "j" ? 1 : -1)]);
      return;
    }
    const item = items[at];
    if (!item) return;
    if (key === "a") {
      if (item.stale || !item.suggestion || (item.decision && !item.needs_recheck)) return;
      judge(item, item.suggestion.verdict);
      return;
    }
    if (!KEY_VERDICT[key]) return;
    event.preventDefault();
    judge(item, KEY_VERDICT[key]);
  };

  useEffect(() => {
    const onKey = (event) => keysRef.current(event);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // A first conclusion moves on to the next open item. Changing an old one stays where it is.
  useEffect(() => {
    if (saving || !advanceRef.current) return;
    advanceRef.current = false;
    const at = items.findIndex((item) => item.order_no === openOrder);
    const waiting = (item) => !item.decision || item.needs_recheck;
    const next = items.slice(at + 1).find(waiting) || items.find(waiting);
    moveTo(next);
    const node = next && document.getElementById("grade-card-" + next.order_no);
    if (node) node.focus({ preventScroll: true });
  }, [saving]);

  return (
    <main className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(340px,420px)] min-h-screen bg-light-surface min-w-0">
      <GradePhotos key={paperId} paperId={paperId} call={call} identity={identity} papers={switchPapers} roster={shownRoster.rows} onSwitch={switchPaper} onLoadMore={onLoadMore} confirmed={shownReview ? shownReview.confirmed : null} total={shownReview ? shownReview.total : null} boxes={overlayBoxes(items, openOrder)} selectedOrder={openOrder} onSelectOrder={selectFromPhoto} focusPage={shownFocus} focusTick={focusTick} onPage={rememberPage} />
      <aside className="min-w-0 overflow-x-hidden break-words bg-light-surface lg:border-l border-light-outline-variant p-gutter-md lg:p-gutter-lg max-lg:pb-24 flex flex-col gap-gutter-md lg:sticky lg:top-0 lg:h-screen lg:overflow-y-auto">
      <div className="flex flex-col gap-gutter-md">
      <div className="flex flex-col gap-gutter-sm pb-gutter-md border-b border-light-outline-variant">
      <div className="flex items-baseline justify-between gap-gutter-sm">
        <h1 className="font-title text-title-lg text-light-on-surface">逐题批改</h1>
        {ready && shownReview ? <span className="font-label text-label-lg text-light-on-surface-variant tabular-nums">已确认 {shownReview.confirmed} / {shownReview.total}</span> : null}
      </div>
      {ready && shownReview && shownReview.total > 0 ? (
        <div className="h-1.5 rounded-full bg-light-surface-container-high overflow-hidden" aria-hidden="true">
          <div className="h-full rounded-full bg-light-primary transition-all duration-state-change" style={{ width: Math.round((100 * shownReview.confirmed) / shownReview.total) + "%" }} />
        </div>
      ) : null}
      <p className="font-body text-body-sm text-light-on-surface-variant">点一下就记下你的结论，并跳到下一题。AI 建议只有经老师采用或改判后才算结果。</p>
      {shownStatus === "loading" ? <p className="font-body text-body-md text-light-on-surface-variant">正在载入纸卷批改内容</p> : null}
      {shownStatus === "error" ? <button type="button" className={btnOutline} onClick={retryLoad}>重试</button> : null}
      {shownNote ? <p className="text-light-error font-body text-body-md">{shownNote}</p> : null}
      {ready && lastSaved ? (
        <p role="status" className="flex items-center justify-between gap-gutter-sm font-body text-body-md text-light-on-surface">
          <span>第 {lastSaved.orderNo} 题已记为「{VERDICT[lastSaved.verdict]}」</span>
          <button type="button" className={btnText} onClick={() => moveTo(items.find((item) => item.order_no === lastSaved.orderNo))}>改这一题</button>
        </p>
      ) : null}
      {ready && shownReview && shownReview.recheck_count > 0 ? (
        <p className="font-body text-body-md text-light-error">待复核 {shownReview.recheck_count} 题</p>
      ) : null}
      {ready && shownReview && shownReview.done ? <p className="font-label text-label-md text-success">已批完</p> : null}
      {ready && shownReview && shownReview.done && nextPaper ? (
        <button type="button" className={btnPrimary} onClick={() => switchPaper(nextPaper.paper_id)}>批下一份：{studentLabel(nextPaper.student_id, shownRoster.rows, nextPaper.printed_external_id)}</button>
      ) : null}
      {ready && bulkCount > 0 && !shownPreview ? (
      <button type="button" className={btnOutline + " w-full"} onClick={askBulk} disabled={bulkBusy}>
        一次采用 AI 有把握的 {bulkCount} 题
      </button>
      ) : null}
      {ready && mismatch.length ? (
        <p className="text-light-error font-body text-body-md">照片上的学号或页码和这张卷对不上，请核对</p>
      ) : null}
      {ready && mismatch.length ? (
        <div className="flex flex-wrap items-center gap-gutter-sm">
          <label>
            页
            <select className={field} aria-label="重新定位的页" value={validPageNo} onChange={(event) => setPageNo(event.target.value)}>
              {mismatch.length > 1 ? <option value="" disabled>请选择异常页</option> : null}
              {mismatch.map((page) => (
                <option key={page} value={String(page)}>第 {page} 页</option>
              ))}
            </select>
          </label>
          {mismatch.length > 1 && !validPageNo ? <p className="font-body text-body-md text-light-on-surface-variant">请先选择异常页</p> : null}
          <label className="relative inline-flex items-center justify-center min-h-12 px-gutter-md rounded border border-light-outline-variant bg-light-surface-container-lowest font-label text-label-lg">
            重新定位这张照片
            <input className="sr-only" type="file" accept="image/*" aria-label="重新定位这张照片" disabled={!validPageNo} onChange={relocate} />
          </label>
        </div>
      ) : null}
      {ready && shownPreview && Array.isArray(shownPreview.items) ? (
        <div role="dialog" aria-label="确认采用" className="arrive rounded-lg p-gutter-md bg-light-on-primary-container flex flex-col gap-gutter-sm">
          <p>{shownPreview.items.length ? "将采用第 " + shownPreview.items.map((item) => item.order_no).join("、") + " 题" : "没有可一次采用的题"}</p>
          <ul className="flex flex-col gap-gutter-xs list-none p-0 m-0">
            {shownPreview.items.map((item) => (
              <li key={item.order_no}>第 {item.order_no} 题 · {VERDICT[item.verdict] || item.verdict || "建议"}</li>
            ))}
          </ul>
          <div className="flex flex-wrap items-center gap-gutter-sm">
            <button type="button" className={btnPrimary} onClick={confirmBulk} disabled={bulkBusy || !shownPreview.items.length}>{bulkBusy ? "提交中" : "确认采用"}</button>
            <button type="button" className={btnOutline} onClick={() => setPreview(null)} disabled={bulkBusy}>取消</button>
          </div>
        </div>
      ) : null}
      {ready && shownLive.intakeId ? <AiPanel key={shownLive.intakeId} intakeId={shownLive.intakeId} call={call} paperId={paperId} pageNo={shownLive.pageNo} onFinished={showSuggestions} /> : null}
      </div>
      {ready ? (
      <ol className="flex flex-col gap-gutter-sm list-none p-0 m-0">
        {items.map((item) => (
          <GradeCard
            key={item.order_no}
            item={item}
            open={openOrder === item.order_no}
            editing={Boolean(shownEditing && shownEditing.orderNo === item.order_no)}
            draft={shownDraft}
            saving={Boolean(saving)}
            setDraft={setDraft}
            onJudge={(verdict) => judge(item, verdict)}
            onWrite={() => openEditor(item)}
            onSave={(event) => saveWords(event, item)}
            onCancel={() => setEditing(null)}
            onLocate={() => locate(item)}
            cropSrc={Number(shownLive.pageNo) === pageOfItem(item) ? shownLive.url : ""}
          />
        ))}
      </ol>
      ) : null}
      {ready ? <p className="hidden lg:block font-body text-body-sm text-light-on-surface-variant">快捷键：1 对、2 错、3 部分对、4 空白；A 采纳建议；J / K 下一题、上一题；Esc 收起评语</p> : null}
      </div>
      {ready && shownReview ? (
        <details open={Boolean(shownReview.done)} className="border-t border-light-outline-variant pt-gutter-sm" aria-label="按错题生成再练纸卷">
          <summary className="min-h-11 py-gutter-sm font-label text-label-lg text-light-on-surface">按错题再练（{shownPicked.length} 题）</summary>
          <div className="flex flex-col gap-gutter-sm pt-gutter-sm">
          <ul className="flex flex-col gap-gutter-xs list-none p-0 m-0">
            {confirmed.map((item) => (
              <li key={item.order_no}>
                <label className="inline-flex items-center gap-gutter-sm font-body text-body-md">
                  <input type="checkbox" aria-label={"再练题 " + item.order_no} checked={shownPicked.includes(item.order_no)} onChange={() => toggleRetry(item.order_no)} />
                  第 {item.order_no} 题 {VERDICT[item.decision.verdict] || item.decision.verdict}
                </label>
              </li>
            ))}
          </ul>
          {awaitingRecheck ? <p className="font-body text-body-md text-light-error">待复核题目暂不计入再练</p> : null}
          {shownPicked.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">暂无可再练的已确认错题</p> : null}
          <button type="button" className={btnPrimary} onClick={followUp} disabled={shownPicked.length === 0 || busy}>
            按错题生成再练纸卷 ({shownPicked.length} 题)
          </button>
          {shownFollowNote ? <p className="text-light-error font-body text-body-md">{shownFollowNote}</p> : null}
          {shownFollow ? (
            <div className="flex flex-col gap-gutter-sm">
              <p>新卷号 {shownFollow.paper_id}</p>
              <p>包含 {shownFollowCount} 题</p>
              <p>状态 {shownFollow.status}</p>
              {shownFollow.file_id ? <p><a href={"/api/practice/files/" + shownFollow.file_id}>打开 PDF</a></p> : null}
              <button type="button" className={btnPrimary} onClick={handFollow} disabled={busy}>正式发放</button>
              <p><Link to="/">返回老师页</Link></p>
            </div>
          ) : null}
          </div>
        </details>
      ) : null}
      </aside>
    </main>
  );
}

function GradeCard({ item, open, editing, draft, saving, setDraft, onJudge, onWrite, onSave, onCancel, onLocate, cropSrc }) {
  const suggestion = item.suggestion;
  const photoMissing = item.intake_status !== "received";
  const settled = Boolean(item.decision && !item.needs_recheck);
  const suggested = suggestion && !item.stale && !settled ? suggestion.verdict : "";
  return (
    <li className={suggestion && suggestion.needs_review ? "needs-review" : ""}>
      <article id={"grade-card-" + item.order_no} data-order-no={item.order_no} data-tone={boxTone(item, open ? item.order_no : 0)} tabIndex={0} aria-current={open ? "true" : undefined} className={open ? cardOpen : cardShut} onClick={() => onLocate()} onFocus={() => onLocate()}>
        <div className="flex items-center justify-between gap-gutter-sm min-w-0">
          <p className="min-w-0 truncate">
            <span className="font-title text-title-sm">第 {item.order_no} 题</span>
            <span className="font-body text-body-sm text-light-on-surface-variant"> · {open ? TYPE[item.question_type] || item.question_type : snippet(item.stem)}</span>
          </p>
          <Standing item={item} />
        </div>
        {open ? (
          <>
            {item.needs_recheck ? <p className="font-body text-body-md text-light-error">待复核，请对照新的作答照片后再确认</p> : null}
            <p className="font-body text-body-lg text-light-on-surface">{formatMathText(item.stem)}</p>
            <HandwritingCrop src={cropSrc} boxes={item.boxes || []} pageNo={pageOfItem(item)} active={wantsCloseup(item, editing)} />
            <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-gutter-md gap-y-gutter-xs font-body text-body-md">
              <dt className="text-light-on-surface-variant">标准答案</dt>
              <dd className="m-0">{formatMathText(item.standard_answer)}</dd>
              <dt className="text-light-on-surface-variant">识别转写</dt>
              <dd className="m-0">{suggestion ? (suggestion.transcription || "（空）") + " · " + (JUDGED[suggestion.judged_by] || suggestion.judged_by) : "没有 AI 建议"}</dd>
            </dl>
            {item.stale ? <p className="font-body text-body-md text-light-error">这张照片已经换过，请重新识别或手评</p> : null}
            {suggestion && suggestion.verdict === "unsure" && !settled ? <p className="font-body text-body-md">AI 拿不准，请你来判</p> : null}
            {photoMissing && !item.decision ? <p className="font-body text-body-md text-light-error">缺作答照片，请先收卷后再批改</p> : null}
          </>
        ) : null}
        {item.decision && item.decision.comment && !editing ? <p className="font-body text-body-md text-light-on-surface-variant">评语：{item.decision.comment}</p> : null}
        {open && editing ? (
          <form className="arrive flex flex-col gap-gutter-sm" onSubmit={onSave}>
            <label className="font-label text-label-md">
              评语
              <input className={field} aria-label="评语" autoFocus value={draft.comment} onChange={(event) => setDraft({ ...draft, comment: event.target.value })} />
            </label>
            <label className="font-label text-label-md">
              修正转写
              <input className={field} aria-label="修正转写" value={draft.transcript} onChange={(event) => setDraft({ ...draft, transcript: event.target.value })} />
            </label>
            {settled ? null : <p className="font-body text-body-sm text-light-on-surface-variant">写好后点下面的结论，一起保存。</p>}
            <div className="flex flex-wrap items-center gap-gutter-sm">
              {settled ? <button type="submit" className={btnPrimary} disabled={saving}>保存评语</button> : null}
              <button type="button" className={btnText} onClick={onCancel}>取消</button>
            </div>
          </form>
        ) : null}
        {open && !(settled && photoMissing) ? (
          <>
            <div role="group" aria-label={"第 " + item.order_no + " 题结论"} className="grid grid-cols-4 gap-gutter-xs">
              {CHOICES.map((verdict) => {
                const chosen = settled && item.decision.verdict === verdict;
                const hinted = suggested === verdict;
                return (
                  <button key={verdict} type="button" data-verdict={verdict} aria-pressed={chosen} className={chosen ? verdictOn : hinted ? verdictHint : verdictOff} disabled={photoMissing || saving} onClick={() => onJudge(verdict)}>
                    <span className="block">{VERDICT[verdict]}</span>
                    {hinted ? <span className="block text-label-sm font-normal">采纳建议</span> : null}
                  </button>
                );
              })}
            </div>
            {editing ? null : <button type="button" className={btnText + " self-start"} disabled={photoMissing} onClick={onWrite}>{item.decision && item.decision.comment ? "改评语" : "写评语"}</button>}
          </>
        ) : null}
      </article>
    </li>
  );
}

const cardOpen = "arrive bg-light-surface-container-lowest border-2 border-light-primary rounded-lg p-gutter-md flex flex-col gap-gutter-sm min-w-0 break-words w-full";
const cardShut = "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg px-gutter-md py-gutter-sm min-h-12 flex flex-col justify-center gap-gutter-xs min-w-0 break-words w-full cursor-pointer hover:bg-light-surface-container-low";

const pill = "shrink-0 inline-flex items-center px-gutter-sm py-0.5 rounded-full font-label text-label-md ";

function Standing({ item }) {
  if (item.needs_recheck) {
    return <span className={pill + "bg-warning-container text-on-warning-container"}>依据已换 · 待复核（原判：{VERDICT[item.decision && item.decision.verdict] || "未判"}）</span>;
  }
  if (item.decision) {
    return <span className={pill + "bg-success-container text-on-success-container"}>老师已确认 · {VERDICT[item.decision.verdict] || item.decision.verdict}</span>;
  }
  const suggestion = item.suggestion;
  if (!suggestion) return <span className={pill + "bg-light-surface-container-high text-light-on-surface-variant"}>待手评</span>;
  const tone = suggestion.needs_review ? "bg-warning-container text-on-warning-container" : "bg-light-surface-container-high text-light-on-surface-variant";
  return (
    <span className={pill + tone} title={"置信度 " + confidencePercent(suggestion.confidence) + "%"}>
      AI 建议 {VERDICT[suggestion.verdict] || suggestion.verdict}{suggestion.needs_review ? " · 需要老师看" : ""}
    </span>
  );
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

function defaultRetry(review) {
  return (review && review.items ? review.items : [])
    .filter((item) => item.decision && !item.needs_recheck && RETRY.includes(item.decision.verdict))
    .map((item) => item.order_no)
    .sort((left, right) => left - right);
}

function operationKey() {
  return "op-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10);
}

function decisionPayload(review, orderNo, fields) {
  const item = ((review && review.items) || []).find((row) => row.order_no === orderNo) || null;
  return {
    ...fields,
    expected_decision_id: (item && item.decision && item.decision.decision_id) || "",
    expected_intake_id: (item && item.current_intake_id) || "",
    operation_key: operationKey(),
  };
}

function previewItems(review) {
  const server = review && review.adopt_preview;
  if (server && Array.isArray(server.items)) {
    const threshold = server.expected_threshold != null ? server.expected_threshold : review.threshold;
    return { expected_threshold: threshold, items: server.items };
  }
  const threshold = review && review.threshold != null ? review.threshold : 0.6;
  const items = (review && review.items ? review.items : [])
    .filter((item) => {
      const suggestion = item.suggestion;
      if (!suggestion || item.decision || item.needs_recheck) return false;
      if (item.intake_status && item.intake_status !== "received") return false;
      return suggestion.judged_by === "local" && suggestion.confidence >= threshold && suggestion.verdict !== "unsure";
    })
    .map((item) => ({
      order_no: item.order_no,
      intake_id: item.current_intake_id || "",
      ai_run_id: (item.suggestion && item.suggestion.run_id) || "",
      verdict: item.suggestion.verdict,
      expected_decision_id: (item.decision && item.decision.decision_id) || "",
    }));
  return { expected_threshold: threshold, items };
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

function differenceNote(reason) {
  const rows = reason && reason.body && Array.isArray(reason.body.differences) ? reason.body.differences : [];
  const lines = rows.map((row) => {
    const order = row && row.order_no != null ? row.order_no : "?";
    const why = DIFF_REASON[row && row.reason] || "有变化";
    return "第 " + order + " 题：" + why;
  });
  const head = label(reason);
  return lines.length ? head + "。" + lines.join("；") : head;
}
