/** Issue, hand-out, and confirm actions shared by the page and the overlap test. */

import { orderedIssueItems } from "./basket_order.js";
import {
  acceptLoad,
  acceptResponse,
  canHandOut,
  cleared,
  confirmPayload,
  confirmReady,
  patchHandOutList,
  retryBody,
  startSwitch,
  takeHandOut,
} from "./confirm_gate.js";

export function layoutIssueText(errorCode, error) {
  if (errorCode !== "item_too_long" && errorCode !== "layout_invalid") return "";
  return error || "";
}

export function createPaperActions(io) {
  const generation = { current: 0 };
  const paperNow = { current: null };
  const issuingNow = { current: false };
  const handed = new Set();

  function rememberPaper(next) {
    paperNow.current = next;
    io.setPaper(next);
  }

  function setIssuing(value) {
    issuingNow.current = value;
    io.setIssuing(value);
  }

  function beginSwitch() {
    const token = startSwitch(generation.current);
    generation.current = token;
    const blank = cleared();
    setIssuing(false);
    io.setAttempt(blank.attempt);
    io.setConfirmation(blank.confirmation);
    io.setSavedPayload(blank.payload);
    return token;
  }

  async function run(action) {
    io.setError("");
    io.setErrorCode("");
    io.setMessage("");
    try {
      await action();
    } catch (reason) {
      const code = (reason && reason.code) || "";
      const text = (reason && reason.message) || "";
      io.setErrorCode(code);
      io.setError(text);
    }
  }

  function finishDraft(phase) {
    if (typeof io.onIssueFinished === "function") io.onIssueFinished(phase);
  }

  function noteHanded(paper) {
    if (paper && paper.paper_id && paper.status === "已发放") handed.add(paper.paper_id);
  }

  function writePapers(incoming) {
    io.setPapers((rows) => {
      const keep = new Set(handed);
      for (const row of rows || []) {
        if (row && row.paper_id && row.status === "已发放") keep.add(row.paper_id);
      }
      return (incoming || []).map((row) => (row && keep.has(row.paper_id) ? { ...row, status: "已发放" } : row));
    });
  }

  async function load() {
    const nextSession = await io.call("/api/session");
    const listed = await io.call("/api/catalog");
    const items = listed && listed.items ? listed.items : [];
    const preferred = pickQuestion(items, nextSession.question_version_id);
    const nextItem = await io.call("/api/catalog/" + preferred);
    const nextPapers = await io.call("/api/practice/papers");
    io.setSession(nextSession);
    if (io.setItems) io.setItems(items);
    io.setItem(nextItem);
    writePapers(nextPapers.papers);
    const studentId = io.get().studentId;
    if (!nextSession.student_ids.includes(studentId) && nextSession.student_ids[0]) {
      io.setStudentId(nextSession.student_ids[0]);
    }
  }

  function issue() {
    if (issuingNow.current) return undefined;
    const snap = io.get();
    const picked = selectedIds(snap);
    if (picked.length >= 2) return issueMany(picked);
    const token = beginSwitch();
    setIssuing(true);
    return run(async () => {
      const live = io.get();
      const studentId = picked.length === 1 ? picked[0] : live.studentId;
      try {
        const opened = await io.call("/api/practice/papers", {
          method: "POST",
          body: JSON.stringify(issueBody(live, io.reviewVersionId, studentId)),
        });
        const posted = acceptResponse(token, generation.current, opened);
        if (!posted.apply || !posted.body) {
          noteLateIssue(opened);
          return;
        }
        rememberPaper(posted.body);
        finishDraft("single");
        if (legacyOff(io.get())) {
          const applied = acceptLoad(token, generation.current, null);
          if (applied.apply) io.setAttempt(null);
        } else {
          const nextAttempt = await io.call("/api/practice/papers/" + posted.body.paper_id + "/attempt");
          const applied = acceptLoad(token, generation.current, nextAttempt);
          if (applied.apply) io.setAttempt(applied.attempt);
        }
        const nextPapers = await io.call("/api/practice/papers");
        const listed = acceptResponse(token, generation.current, nextPapers);
        if (!listed.apply || !listed.body) return;
        writePapers(listed.body.papers);
        io.setMessage(posted.body.status === "可打印" ? "已出卷，可以打开 PDF" : "已出卷，仍待渲染");
      } finally {
        if (generation.current === token) setIssuing(false);
      }
    });
  }

  /** The teacher moved on while the server was issuing. The paper exists, so it must show in the list. */
  function noteLateIssue(paper) {
    if (!paper || !paper.paper_id) return;
    io.setPapers((rows) => ((rows || []).some((row) => row && row.paper_id === paper.paper_id) ? rows : [paper, ...(rows || [])]));
  }

  function issueMany(studentIds) {
    if (issuingNow.current) return undefined;
    const token = beginSwitch();
    setIssuing(true);
    return run(async () => {
      const snap = io.get();
      const ids = studentIds.slice();
      const intent = batchIntent(snap, ids);
      const reuse = snap.batchOperationKey && snap.batchIntent === intent && snap.batchPhase !== "done";
      const key = reuse ? snap.batchOperationKey : freshKey();
      io.setBatchOperationKey(key);
      io.setBatchIntent(intent);
      io.setBatchStudentIds(ids);
      const body = batchBody(snap, io.reviewVersionId, ids);
      body.operation_key = key;
      try {
        let opened;
        try {
          opened = await io.call("/api/practice/papers/batch", {
            method: "POST",
            body: JSON.stringify(body),
          });
        } catch (reason) {
          if (unknownResult(reason)) {
            io.setBatchPhase("unknown");
            io.setError("");
            io.setErrorCode("");
            io.setMessage("结果待查（请勿直接重建新批次）");
            return;
          }
          throw reason;
        }
        const posted = acceptResponse(token, generation.current, opened);
        if (!posted.apply || !posted.body) return;
        showBatch(posted.body);
        try {
          const nextPapers = await io.call("/api/practice/papers");
          const listed = acceptResponse(token, generation.current, nextPapers);
          if (listed.apply && listed.body) writePapers(listed.body.papers);
        } catch (reason) {
          if (!unknownResult(reason)) throw reason;
        }
      } finally {
        if (generation.current === token) setIssuing(false);
      }
    });
  }

  function queryBatch() {
    const key = io.get().batchOperationKey;
    if (!key) return;
    return run(async () => {
      const body = await io.call("/api/practice/papers/batch/" + encodeURIComponent(key));
      showBatch(body || {});
    });
  }

  function retryFailed() {
    const snap = io.get();
    const ids = Array.isArray(snap.batchStudentIds) && snap.batchStudentIds.length
      ? snap.batchStudentIds.slice()
      : selectedIds(snap);
    return issueMany(ids);
  }

  function showBatch(body) {
    const rows = Array.isArray(body.papers) ? body.papers : [];
    io.setBatchPapers(rows);
    if (rows[0]) rememberPaper(rows[0]);
    const succeeded = Number(body.succeeded_count != null ? body.succeeded_count : rows.length);
    const failed = Number(body.failed_count || 0);
    const status = body.status || (failed ? "partial_failed" : "completed");
    if (status === "completed" && failed === 0) {
      io.setBatchPhase("done");
      io.setMessage("已批量出卷 " + String(body.count != null ? body.count : rows.length) + " 份");
      finishDraft("done");
      return;
    }
    io.setBatchPhase("partial");
    io.setMessage("成功 " + String(succeeded) + " 份、失败 " + String(failed) + " 份");
  }

  function handOutAll() {
    const snap = io.get();
    const rows = (snap.batchPapers || []).filter((row) => row && row.status === "可打印");
    if (!rows.length) return;
    return run(async () => {
      let done = 0;
      let failed = null;
      for (const row of rows) {
        try {
          const next = await io.call("/api/practice/papers/" + row.paper_id + "/handout", {
            method: "POST",
            body: "{}",
          });
          noteHanded(next);
          done += 1;
        } catch (reason) {
          failed = reason;
        }
      }
      const nextPapers = await io.call("/api/practice/papers");
      writePapers(nextPapers.papers || []);
      const listed = nextPapers.papers || [];
      io.setBatchPapers((current) =>
        (current || []).map((row) => {
          const found = listed.find((item) => item && item.paper_id === row.paper_id) || row;
          if (found && handed.has(found.paper_id)) return { ...found, status: "已发放" };
          return found;
        }),
      );
      io.setMessage("已正式发放 " + done + " / " + rows.length + " 份");
      if (failed) throw failed;
    });
  }

  function handOut() {
    const snap = io.get();
    if (!canHandOut(snap.paper, issuingNow.current)) return;
    const token = generation.current;
    const source = snap.paper;
    const view = {
      paper: source,
      attempt: snap.attempt,
      confirmation: snap.confirmation,
      payload: snap.savedPayload,
      message: snap.message,
      error: snap.error,
      errorCode: snap.errorCode,
    };
    const liveId = () => (paperNow.current ? paperNow.current.paper_id : "");
    return run(async () => {
      try {
        const next = await io.call("/api/practice/papers/" + source.paper_id + "/handout", {
          method: "POST",
          body: "{}",
        });
        const taken = takeHandOut(view, token, generation.current, { paper: next }, liveId());
        if (!taken.apply) {
          noteHanded(next);
          io.setPapers((rows) => patchHandOutList(rows, next));
          return;
        }
        rememberPaper(taken.view.paper);
        noteHanded(taken.view.paper);
        const nextPapers = await io.call("/api/practice/papers");
        const listed = acceptResponse(token, generation.current, nextPapers);
        if (!listed.apply || !listed.body) return;
        writePapers(listed.body.papers);
        io.setMessage(taken.view.message);
        io.setError("");
        io.setErrorCode("");
      } catch (reason) {
        const taken = takeHandOut(
          view,
          token,
          generation.current,
          { error: { code: reason.code || "", message: reason.message || "" } },
          liveId(),
        );
        if (!taken.apply) return;
        io.setErrorCode(taken.view.errorCode);
        io.setError(taken.view.error);
        io.setMessage("");
      }
    });
  }

  function selectQuestion(questionVersionId) {
    const token = beginSwitch();
    rememberPaper(null);
    return run(async () => {
      const nextItem = await io.call("/api/catalog/" + questionVersionId);
      const applied = acceptResponse(token, generation.current, nextItem);
      if (!applied.apply || !applied.body) return;
      io.setItem(applied.body);
      io.setMessage("已打开 " + questionVersionId);
    });
  }

  function choosePaper(row) {
    const token = beginSwitch();
    rememberPaper(row);
    return run(async () => {
      if (legacyOff(io.get())) {
        const applied = acceptLoad(token, generation.current, null);
        if (!applied.apply) return;
        io.setAttempt(null);
        io.setMessage("已打开卷 #" + String(row.paper_id || "").slice(0, 8));
        return;
      }
      try {
        const nextAttempt = await io.call("/api/practice/papers/" + row.paper_id + "/attempt");
        const applied = acceptLoad(token, generation.current, nextAttempt);
        if (!applied.apply) return;
        io.setAttempt(applied.attempt);
        io.setMessage("已打开卷 " + row.paper_id);
      } catch (reason) {
        const applied = acceptLoad(token, generation.current, null);
        if (!applied.apply) return;
        io.setAttempt(null);
        throw reason;
      }
    });
  }

  function confirm() {
    if (issuingNow.current) return;
    const snap = io.get();
    if (!confirmReady(snap.paper, snap.attempt)) return;
    const token = generation.current;
    const payload = confirmPayload(
      snap.paper,
      snap.attempt,
      snap.session.actor_teacher_id,
      snap.decision,
      snap.operationKey,
    );
    return run(async () => {
      const result = await io.call("/api/practice/confirmations", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const applied = acceptResponse(token, generation.current, { confirmation: result, payload });
      if (!applied.apply || !applied.body) return;
      io.setSavedPayload(applied.body.payload);
      io.setConfirmation(applied.body.confirmation);
      io.setMessage("确认号 " + result.confirmation_id + "，正式记录 " + result.count + " 条");
    });
  }

  function retry() {
    const snap = io.get();
    const payload = retryBody(snap.savedPayload, null);
    if (!payload) return;
    const token = generation.current;
    return run(async () => {
      const result = await io.call("/api/practice/confirmations", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const applied = acceptResponse(token, generation.current, { confirmation: result, payload });
      if (!applied.apply || !applied.body) return;
      io.setConfirmation(applied.body.confirmation);
      io.setMessage("确认号 " + result.confirmation_id + "，正式记录 " + result.count + " 条");
    });
  }

  return { load, issue, handOut, handOutAll, choosePaper, selectQuestion, confirm, retry, queryBatch, retryFailed };
}

function freshKey() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  return "op-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
}

function unknownResult(reason) {
  if (!reason || reason.status) return !reason;
  if (reason.code === "network") return true;
  const text = String(reason.message || "");
  return reason.name === "TypeError" || text === "Failed to fetch" || text.indexOf("NetworkError") >= 0;
}

function batchIntent(snap, studentIds) {
  const chosen = (snap.chosen || []).slice().join(",");
  const subject = snap.item && snap.item.subject_id ? snap.item.subject_id : "";
  const question = chosen || (snap.item && snap.item.question_version_id ? snap.item.question_version_id : "");
  return [studentIds.join("\n"), subject, question, snap.templateId || "", snap.paperTitle || ""].join("\u0001");
}

function selectedIds(snap) {
  return Array.isArray(snap.selectedStudentIds) ? snap.selectedStudentIds.filter(Boolean) : [];
}

function legacyOff(snap) {
  return Boolean(snap && snap.session && snap.session.legacy_confirm_enabled === false);
}

function issueBody(snap, reviewVersionId, studentId) {
  const chosen = snap.chosen || [];
  const body = {
    teacher_id: snap.session.actor_teacher_id,
    student_id: studentId || snap.studentId,
    subject_id: snap.item.subject_id,
    question_version_id: snap.item.question_version_id,
    review_version_id: reviewVersionId,
    template_id: snap.templateId || "builtin-default",
    paper_title: snap.paperTitle || "",
  };
  if (chosen.length >= 2) {
    body.items = orderedIssueItems(chosen);
    body.question_version_id = chosen[0];
    const first = (snap.items || []).find((row) => row.question_version_id === chosen[0]);
    if (first && first.subject_id) body.subject_id = first.subject_id;
  } else if (chosen.length === 1) {
    body.question_version_id = chosen[0];
  }
  return body;
}

function batchBody(snap, reviewVersionId, studentIds) {
  const body = issueBody(snap, reviewVersionId, studentIds[0]);
  delete body.student_id;
  body.student_ids = studentIds;
  body.paper_title = snap.paperTitle || "";
  return body;
}

function pickQuestion(items, preferred) {
  const ids = items.map((row) => row && row.question_version_id).filter(Boolean);
  if (ids.includes(preferred)) return preferred;
  if (ids.length > 0) return ids[0];
  return preferred;
}
