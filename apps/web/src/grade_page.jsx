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
  return { verdict: "", transcript: "", comment: "" };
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

  function adopt(orderNo) {
    if (!canWrite() || saving) return;
    setSaving(orderNo);
    const targetPaperId = paperId;
    const reqGen = genRef.current;
    call(decisionUrl(targetPaperId, orderNo), {
      method: "PUT",
      body: JSON.stringify(decisionPayload(reviewRef.current, orderNo, { action: "adopt" })),
    })
      .then(() => {
        if (!sameGen(targetPaperId, reqGen)) return null;
        return call("/api/practice/papers/" + targetPaperId + "/review");
      })
      .then((body) => {
        if (!body || !sameGen(targetPaperId, reqGen)) return;
        if (body.paper_id && body.paper_id !== targetPaperId) return;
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

  function openEditor(item, action, verdict = "") {
    const decision = item && item.decision;
    setEditing({ orderNo: item.order_no, action });
    setDraft({
      verdict: verdict || (decision && decision.verdict) || "",
      transcript: (decision && decision.corrected_transcription) || "",
      comment: (decision && decision.comment) || "",
    });
    setNote("");
  }

  function saveEditor(event) {
    event.preventDefault();
    if (!canWrite() || !shownEditing || saving) return;
    if (!shownDraft.verdict) {
      setNote("请先选一个结论再保存");
      return;
    }
    setSaving(shownEditing.orderNo);
    const targetPaperId = paperId;
    const reqGen = genRef.current;
    const editingNow = shownEditing;
    const draftNow = shownDraft;
    call(decisionUrl(targetPaperId, editingNow.orderNo), {
      method: "PUT",
      body: JSON.stringify(
        decisionPayload(reviewRef.current, editingNow.orderNo, {
          action: editingNow.action,
          verdict: draftNow.verdict,
          corrected_transcription: draftNow.transcript,
          comment: draftNow.comment,
        }),
      ),
    })
      .then(() => {
        if (!sameGen(targetPaperId, reqGen)) return null;
        return call("/api/practice/papers/" + targetPaperId + "/review");
      })
      .then((body) => {
        if (!body || !sameGen(targetPaperId, reqGen)) return;
        if (body.paper_id && body.paper_id !== targetPaperId) return;
        applyReview(body, { savedOrder: editingNow.orderNo });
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
  const pending = items.filter((item) => !item.decision);
  const firstPending = pending.length ? pending[0].order_no : 0;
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
    if (event.key === "Enter") {
      if (tag === "BUTTON" || tag === "A" || !shownEditing) return;
      advanceRef.current = true;
      saveEditor(event);
      return;
    }
    const at = items.findIndex((item) => item.order_no === shownSelected);
    const key = event.key.toLowerCase();
    if (key === "j" || key === "k") {
      event.preventDefault();
      moveTo(at < 0 ? pending[0] || items[0] : items[at + (key === "j" ? 1 : -1)]);
      return;
    }
    const item = at < 0 ? pending[0] : items[at];
    if (!item || item.intake_status !== "received") return;
    const usable = Boolean(item.suggestion && !item.stale);
    if (key === "a") {
      if (!usable || item.suggestion.verdict === "unsure" || (item.decision && !item.needs_recheck)) return;
      advanceRef.current = true;
      adopt(item.order_no);
      return;
    }
    const verdict = KEY_VERDICT[key];
    if (!verdict) return;
    event.preventDefault();
    if (at < 0) moveTo(item);
    openEditor(item, usable ? "revise" : "manual", verdict);
  };

  useEffect(() => {
    const onKey = (event) => keysRef.current(event);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // A keyboard save moves on. A click stays, because the pointer is already on the card.
  useEffect(() => {
    if (saving || !advanceRef.current) return;
    advanceRef.current = false;
    const current = items.find((item) => item.order_no === shownSelected);
    if (current && (!current.decision || current.needs_recheck)) return;
    moveTo(items.find((item) => !item.decision || item.needs_recheck));
  }, [saving]);

  return (
    <main className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(340px,420px)] min-h-screen bg-light-surface min-w-0">
      <GradePhotos key={paperId} paperId={paperId} call={call} identity={identity} papers={switchPapers} onSwitch={switchPaper} onLoadMore={onLoadMore} confirmed={shownReview ? shownReview.confirmed : null} total={shownReview ? shownReview.total : null} boxes={overlayBoxes(items, shownSelected)} selectedOrder={shownSelected} onSelectOrder={selectFromPhoto} focusPage={shownFocus} focusTick={focusTick} onPage={rememberPage} />
      <aside className="min-w-0 overflow-x-hidden break-words bg-light-surface border-l border-light-outline-variant p-gutter-lg max-lg:pb-24 flex flex-col justify-between gap-gutter-md">
      <div className="flex flex-col gap-gutter-md">
      <div className="flex flex-col gap-gutter-sm pb-gutter-md border-b border-light-outline-variant">
      <div className="flex items-center justify-between gap-gutter-sm">
        <span className="font-title text-title-lg text-light-on-surface">逐题复核与确认</span>
        {ready && shownReview ? <span className="font-mono text-mono-md text-light-on-surface-variant tabular-nums">已确认 {shownReview.confirmed} / {shownReview.total}</span> : null}
      </div>
      <p className="font-body text-body-md text-light-on-surface-variant">AI 建议只有经老师采用或改判后才算结果</p>
      {ready ? <p className="hidden lg:block font-body text-body-sm text-light-on-surface-variant">快捷键：J / K 下一题、上一题；A 采纳建议；1 对、2 错、3 部分对、4 空白，按回车保存；Esc 取消</p> : null}
      {shownStatus === "loading" ? <p className="font-body text-body-md text-light-on-surface-variant">正在载入纸卷批改内容</p> : null}
      {shownStatus === "error" ? <button type="button" className={btnOutline} onClick={retryLoad}>重试</button> : null}
      {shownNote ? <p className="text-light-error font-body text-body-md">{shownNote}</p> : null}
      {ready && shownReview && shownReview.recheck_count > 0 ? (
        <p className="font-body text-body-md text-light-error">待复核 {shownReview.recheck_count} 题</p>
      ) : null}
      {ready && shownReview && shownReview.done ? <p className="font-label text-label-md text-success">已批完</p> : null}
      {ready && shownReview && shownReview.done && nextPaper ? (
        <button type="button" className={btnPrimary} onClick={() => switchPaper(nextPaper.paper_id)}>批下一份：{studentLabel(nextPaper.student_id, shownRoster.rows, nextPaper.printed_external_id)}</button>
      ) : null}
      {ready ? (
      <button type="button" className="w-full min-h-11 px-gutter-md rounded-md bg-light-surface-container-low border border-light-outline-variant text-light-primary font-label text-label-lg" onClick={askBulk} disabled={bulkBusy}>
        采用全部高把握本机判结果 ({bulkCount} 题)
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
        <div role="dialog" aria-label="确认采用" className="border border-light-primary rounded-md p-gutter-md bg-light-on-primary-container flex flex-col gap-gutter-sm">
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
            loud={!item.decision && (item.order_no === firstPending || Boolean(item.suggestion && item.suggestion.needs_review))}
            editing={shownEditing && shownEditing.orderNo === item.order_no ? shownEditing : null}
            draft={shownDraft}
            saving={Boolean(saving)}
            setDraft={setDraft}
            onAdopt={() => adopt(item.order_no)}
            onRevise={() => openEditor(item, "revise")}
            onManual={() => openEditor(item, "manual")}
            onSave={saveEditor}
            onCancel={() => setEditing(null)}
            selected={shownSelected === item.order_no}
            onLocate={() => locate(item)}
            cropSrc={Number(shownLive.pageNo) === pageOfItem(item) ? shownLive.url : ""}
          />
        ))}
      </ol>
      ) : null}
      </div>
      {ready && shownReview ? (
        <div className="border-t border-light-outline-variant pt-gutter-md flex flex-col gap-gutter-sm" aria-label="按错题生成再练纸卷">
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
      ) : null}
      </aside>
    </main>
  );
}

function GradeCard({ item, loud, editing, draft, saving, setDraft, onAdopt, onRevise, onManual, onSave, onCancel, selected, onLocate, cropSrc }) {
  const suggestion = item.suggestion;
  const photoMissing = item.intake_status !== "received";
  const usable = Boolean(suggestion && !item.stale && suggestion.verdict !== "unsure");
  const canRevise = Boolean(suggestion && !item.stale);
  const recheckActions = item.needs_recheck
    ? recheckButtons({ usable, canRevise, onAdopt, onRevise, onManual, disabled: photoMissing, saving })
    : [];
  const actions = item.decision || item.needs_recheck ? [] : actionButtons({ usable, canRevise, onAdopt, onRevise, onManual, disabled: photoMissing, saving });
  const shell = cardShell(item, loud, selected, editing);
  return (
    <li className={suggestion && suggestion.needs_review ? "needs-review" : ""}>
      <article id={"grade-card-" + item.order_no} data-order-no={item.order_no} data-tone={boxTone(item, selected ? item.order_no : 0)} tabIndex={0} className={shell} onClick={() => onLocate()} onFocus={() => onLocate()}>
        <div className="flex items-start justify-between gap-gutter-sm min-w-0">
          <p className="font-title text-title-md min-w-0 break-words">第 {item.order_no} 题 · {TYPE[item.question_type] || item.question_type}</p>
          {item.needs_recheck ? (
            <span className="inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-warning-container text-on-warning-container font-label text-label-sm whitespace-normal break-words max-w-full text-right">
              依据已换 · 待复核（原判：{VERDICT[item.decision && item.decision.verdict] || "未判"}）
            </span>
          ) : item.decision ? (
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
        {item.needs_recheck ? <p className="font-body text-body-md text-light-error">待复核，请对照新的作答照片后再确认</p> : null}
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
            {photoMissing && !item.decision ? <p>缺作答照片，请先收卷后再批改</p> : null}
          </div>
        )}
        {(item.boxes || []).length ? (
          <button type="button" className="min-h-11 self-start px-gutter-sm font-label text-label-md text-light-primary" onClick={(event) => { event.stopPropagation(); onLocate(); }}>定位到原图</button>
        ) : null}
        <HandwritingCrop src={cropSrc} boxes={item.boxes || []} pageNo={pageOfItem(item)} active={wantsCloseup(item, Boolean(editing))} />
        {item.needs_recheck ? (
          <div className={(recheckActions.length >= 2 ? "grid grid-cols-1 lg:grid-cols-2 gap-gutter-sm" : "flex justify-end") + " min-w-0"}>{recheckActions}</div>
        ) : item.decision ? (
          <div className="flex justify-end">
            {photoMissing ? null : (
              <button type="button" className="min-h-11 px-gutter-sm font-label text-label-md text-light-primary" onClick={canRevise ? onRevise : onManual}>修改</button>
            )}
          </div>
        ) : (
          <div className={(actions.length >= 3 ? "grid grid-cols-1 lg:grid-cols-3 gap-gutter-sm" : "grid grid-cols-1 lg:grid-cols-2 gap-gutter-sm") + " min-w-0"}>{actions}</div>
        )}
        {editing ? (
          <form className="bg-light-surface-container-low rounded-md p-gutter-sm flex flex-col gap-gutter-sm" onSubmit={onSave}>
            <label>
              结论
              <select className={field} aria-label="结论" value={draft.verdict} onChange={(event) => setDraft({ ...draft, verdict: event.target.value })}>
                <option value="" disabled>请选择结论</option>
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
              <button type="submit" className={btnPrimary} disabled={saving}>{editing.action === "manual" ? "保存手评" : "保存改判"}</button>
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

function recheckButtons({ usable, canRevise, onAdopt, onRevise, onManual, disabled, saving }) {
  if (disabled) return [];
  if (usable) {
    return [
      <button key="readopt" type="button" className={actionPrimary} onClick={onAdopt} disabled={saving}>重新采纳</button>,
      <button key="recheck" type="button" className={actionOutline} onClick={canRevise ? onRevise : onManual}>复核/改判</button>,
    ];
  }
  return [
    <button key="recheck" type="button" className={actionPrimary} onClick={canRevise ? onRevise : onManual}>复核确认/修改</button>,
  ];
}

function actionButtons({ usable, canRevise, onAdopt, onRevise, onManual, disabled, saving }) {
  const buttons = [];
  if (usable) {
    buttons.push(<button key="adopt" type="button" className={actionPrimary} onClick={onAdopt} disabled={disabled || saving}>确认采纳</button>);
  }
  if (canRevise) {
    buttons.push(<button key="revise" type="button" className={actionOutline} onClick={onRevise} disabled={disabled}>改判</button>);
  }
  if (!usable || canRevise) {
    buttons.push(<button key="manual" type="button" className={actionOutline} onClick={onManual} disabled={disabled}>手评批注</button>);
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
