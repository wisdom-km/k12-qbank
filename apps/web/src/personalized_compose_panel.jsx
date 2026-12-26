import { useState } from "react";
import { getSession } from "./auth.js";
import { studentLabel } from "./student_label.js";
import { btnOutline, btnPrimary, btnText, field, questionCard, segOff, segOn } from "./ui_tone.js";

const MODES = [
  { id: "shared", label: "整班同卷" },
  { id: "mixed", label: "共同 + 个性" },
  { id: "personalized", label: "完全个性" },
];

export function plannedCommonCount(mode, total, commonCount, commonRatio) {
  const count = Number(total);
  if (!Number.isFinite(count) || count < 1) return 0;
  const whole = Math.round(count);
  if (mode === "shared") return whole;
  if (mode === "personalized") return 0;
  if (commonCount !== "" && commonCount !== null && commonCount !== undefined) {
    const explicit = Number(commonCount);
    if (!Number.isFinite(explicit) || explicit < 0) return 0;
    return Math.min(whole, Math.max(0, Math.round(explicit)));
  }
  const ratio = Number(commonRatio);
  if (!Number.isFinite(ratio)) return 0;
  const clamped = Math.min(1, Math.max(0, ratio));
  return Math.min(whole, Math.max(0, Math.round(whole * clamped)));
}

export function PersonalizedComposePanel({
  students,
  initialPicked = [],
  points,
  subjectId,
  call,
  reviewVersionId,
  templateId,
  printBundle,
}) {
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState([]);
  const [mode, setMode] = useState("mixed");
  const [total, setTotal] = useState("3");
  const [commonCount, setCommonCount] = useState("");
  const [commonRatio, setCommonRatio] = useState("");
  const [pointId, setPointId] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const [questionType, setQuestionType] = useState("");
  const [preview, setPreview] = useState(null);
  const [drafts, setDrafts] = useState([]);
  const [pool, setPool] = useState([]);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [issued, setIssued] = useState(null);

  if (!open) {
    return (
      <button type="button" className={btnText + " self-start"} data-testid="personalized-compose-toggle" onClick={() => { setPicked((current) => (current.length ? current : initialPicked.slice())); setOpen(true); }}>
        让系统给每个学生配不同的题
      </button>
    );
  }

  const ratioPreview = plannedCommonCount(mode, total, "", commonRatio);
  const blocked = busy || !drafts.length || drafts.some((row) => !(row.items || []).length);

  function toggleStudent(studentId) {
    setPicked((current) => (
      current.includes(studentId) ? current.filter((item) => item !== studentId) : current.concat([studentId])
    ));
  }

  async function generate() {
    setError("");
    setNote("");
    setBusy(true);
    try {
      const locks = locksFromDrafts(drafts);
      const body = await call("/api/practice/papers/personalized-preview", {
        method: "POST",
        body: JSON.stringify({
          student_ids: picked,
          subject_id: subjectId || "math",
          mode,
          total_per_student: Number(total),
          common_count: commonCount === "" ? null : Number(commonCount),
          common_ratio: commonRatio === "" ? null : Number(commonRatio),
          point_ids: pointId ? [pointId] : [],
          difficulties: difficulty ? [difficulty] : [],
          question_types: questionType.trim() ? [questionType.trim()] : [],
          locked_common_ids: locks.locked_common_ids,
          locked_student_items: locks.locked_student_items,
        }),
      });
      setPreview(body);
      setDrafts((body && body.drafts) || []);
      setPool((body && body.candidate_pool) || []);
      setNote("当前仅为预览，未生成正式试卷");
    } catch (reason) {
      setError((reason && reason.message) || "预览失败");
    } finally {
      setBusy(false);
    }
  }

  function updateDraft(studentId, items) {
    setDrafts((current) => current.map((row) => (
      row.student_id === studentId ? { ...row, items } : row
    )));
    setNote("当前仅为预览，未生成正式试卷");
  }

  function toggleLock(studentId, index) {
    const draft = drafts.find((row) => row.student_id === studentId);
    if (!draft) return;
    const items = draft.items.map((item, itemIndex) => (
      itemIndex === index ? { ...item, locked: !item.locked } : item
    ));
    updateDraft(studentId, items);
  }

  function swapItem(studentId, index, questionId) {
    const draft = drafts.find((row) => row.student_id === studentId);
    const card = pool.find((row) => row.id === questionId);
    if (!draft || !card) return;
    if (draft.items.some((item, itemIndex) => itemIndex !== index && item.question_version_id === questionId)) return;
    const items = draft.items.map((item, itemIndex) => (
      itemIndex === index
        ? {
          ...item,
          question_version_id: card.id,
          stem: card.stem || "",
          question_type: card.type || "",
          difficulty: card.difficulty || "",
          point_ids: card.point_ids || [],
          locked: true,
          reason: "教师从候选池换入",
        }
        : item
    ));
    updateDraft(studentId, items);
  }

  function removeItem(studentId, index) {
    const draft = drafts.find((row) => row.student_id === studentId);
    if (!draft) return;
    updateDraft(studentId, draft.items.filter((_, itemIndex) => itemIndex !== index));
  }

  function moveItem(studentId, index, delta) {
    const draft = drafts.find((row) => row.student_id === studentId);
    if (!draft) return;
    const next = index + delta;
    if (next < 0 || next >= draft.items.length) return;
    const items = draft.items.slice();
    const [row] = items.splice(index, 1);
    items.splice(next, 0, row);
    updateDraft(studentId, items);
  }

  async function confirm(retryBody) {
    const currentSignature = draftSignature(drafts);
    const same = Boolean(issued && issued.signature === currentSignature);
    const payload = retryBody || (same ? issued.body : issuePayload(freshKey()));
    setError("");
    setBusy(true);
    try {
      const body = await call("/api/practice/papers/batch", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const stored = { ...payload, operation_key: (body && body.operation_key) || payload.operation_key };
      setIssued({
        signature: retryBody && issued ? issued.signature : currentSignature,
        body: stored,
        result: body,
      });
    } catch (reason) {
      setError((reason && reason.message) || "发卷失败");
    } finally {
      setBusy(false);
    }
  }

  function issuePayload(operationKey) {
    return {
      operation_key: operationKey,
      student_ids: drafts.map((row) => row.student_id),
      subject_id: subjectId || "math",
      review_version_id: reviewVersionId || "rev-1",
      template_id: templateId || "builtin-default",
      student_items: drafts.map((row) => ({
        student_id: row.student_id,
        items: (row.items || []).map((item) => ({ question_version_id: item.question_version_id })),
      })),
    };
  }

  async function printAll() {
    const ids = paperIds(issued && issued.result);
    if (!ids.length) return;
    if (printBundle) {
      await printBundle(ids);
      return;
    }
    const current = getSession();
    const csrf = current && current.csrf_token ? current.csrf_token : "";
    const response = await fetch("/api/practice/papers/print-bundle", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", Accept: "application/pdf", "X-K12-CSRF": csrf },
      body: JSON.stringify({ paper_ids: ids }),
    });
    if (!response.ok) {
      setError("合并打印失败");
      return;
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    window.open(url, "_blank", "noopener");
  }

  const failed = ((issued && issued.result && issued.result.results) || []).filter((row) => row.status !== "succeeded");

  return (
    <section className={questionCard} aria-label="个性化组题">
      <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
        <h2 className="font-title text-title-lg">给每个学生配不同的题</h2>
        <button type="button" className={btnText} data-testid="personalized-compose-toggle" onClick={() => setOpen(false)}>收起</button>
      </div>
      <fieldset className="m-0 p-0 border-0 grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-x-gutter-sm">
        <legend className="font-title text-title-sm">选择学生（已选 {picked.length}）</legend>
        {students.map((row) => (
          <label key={row.student_id} className="flex items-center gap-gutter-xs min-h-11 font-body text-body-md">
            <input
              type="checkbox"
              data-student-id={row.student_id}
              checked={picked.includes(row.student_id)}
              onChange={() => toggleStudent(row.student_id)}
            />
            {" " + studentLabel(row.student_id, students)}
          </label>
        ))}
      </fieldset>
      <div role="group" aria-label="组题模式" className="self-start flex flex-wrap gap-gutter-xs bg-light-surface-container-high p-gutter-xs rounded-md">
        {MODES.map((item) => (
          <button
            key={item.id}
            type="button"
            className={mode === item.id ? segOn : segOff}
            data-testid={"personalized-mode-" + item.id}
            aria-pressed={mode === item.id}
            onClick={() => setMode(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <label className="font-body text-body-md">
        每生题数
        <input className={field} data-testid="personalized-total" inputMode="numeric" value={total} onChange={(event) => setTotal(event.target.value)} />
      </label>
      {mode === "mixed" ? (
        <div className="flex flex-col gap-gutter-sm">
          <label className="font-body text-body-md">
            共同题数量
            <input className={field} data-testid="personalized-common-count" inputMode="numeric" value={commonCount} onChange={(event) => setCommonCount(event.target.value)} />
          </label>
          <label className="font-body text-body-md">
            共同题比例
            <input className={field} data-testid="personalized-common-ratio" inputMode="decimal" value={commonRatio} onChange={(event) => setCommonRatio(event.target.value)} />
          </label>
          {commonRatio !== "" ? <p data-testid="personalized-ratio-preview">共同题预览取整：{ratioPreview} 题</p> : null}
        </div>
      ) : null}
      <label className="font-body text-body-md">
        知识点
        <select className={field} aria-label="知识点" value={pointId} onChange={(event) => setPointId(event.target.value)}>
          <option value="">不限</option>
          {points.map((point) => (
            <option key={point.point_id} value={point.point_id}>{point.name || point.point_id}</option>
          ))}
        </select>
      </label>
      <label className="font-body text-body-md">
        难度
        <select className={field} aria-label="难度" value={difficulty} onChange={(event) => setDifficulty(event.target.value)}>
          <option value="">不限</option>
          <option value="basic">基础</option>
          <option value="medium">中等</option>
          <option value="hard">拔高</option>
        </select>
      </label>
      <label className="font-body text-body-md">
        题型
        <input className={field} aria-label="题型" value={questionType} onChange={(event) => setQuestionType(event.target.value)} />
      </label>
      <button type="button" className={btnPrimary} data-testid="personalized-preview" disabled={busy || !picked.length} onClick={generate}>
        生成个性化预览
      </button>
      {error ? <p className="font-body text-body-md text-light-error">{error}</p> : null}
      {note ? <p data-testid="personalized-preview-note">{note}</p> : null}
      {preview && (preview.common_items || []).length ? (
        <div>
          <h4 className="font-title text-title-md">共同题</h4>
          {(preview.common_items || []).map((item) => (
            <p key={item.question_version_id}>{item.stem || item.question_version_id}</p>
          ))}
        </div>
      ) : null}
      {drafts.map((draft) => (
        <article key={draft.student_id} className={questionCard} data-student-id={draft.student_id}>
          <h4 className="font-title text-title-md">{studentLabel(draft.student_id, students)}</h4>
          {gapText(draft) ? <p data-testid="personalized-gap">{gapText(draft)}</p> : null}
          {(draft.items || []).map((item, index) => (
            <div key={item.question_version_id + "-" + index} data-question-id={item.question_version_id}>
              <p>{slotLabel(item.slot_kind)} · {item.reason}</p>
              <p>{item.stem || item.question_version_id}</p>
              <select aria-label="换题" className={field} value={item.question_version_id} onChange={(event) => swapItem(draft.student_id, index, event.target.value)}>
                {optionsFor(pool, item).map((row) => (
                  <option key={row.id} value={row.id}>{row.stem || row.id}</option>
                ))}
              </select>
              <button type="button" className={btnText} aria-pressed={Boolean(item.locked)} onClick={() => toggleLock(draft.student_id, index)}>{item.locked ? "解锁" : "锁定"}</button>
              <button type="button" className={btnText} onClick={() => removeItem(draft.student_id, index)}>移除</button>
              <button type="button" className={btnText} onClick={() => moveItem(draft.student_id, index, -1)}>上移</button>
              <button type="button" className={btnText} onClick={() => moveItem(draft.student_id, index, 1)}>下移</button>
            </div>
          ))}
        </article>
      ))}
      <button type="button" className={btnPrimary} data-testid="personalized-confirm" disabled={blocked} onClick={() => confirm(null)}>
        确认并逐人冻结发卷
      </button>
      {failed.length ? (
        <button type="button" className={btnOutline} data-testid="personalized-retry" onClick={() => confirm(issued.body)}>
          仅补发失败学生
        </button>
      ) : null}
      {paperIds(issued && issued.result).length ? (
        <button type="button" className={btnOutline} data-testid="personalized-print" onClick={printAll}>
          合并打印本批全部试卷 PDF
        </button>
      ) : null}
      {issued && issued.result ? (
        <ul>
          {((issued.result && issued.result.results) || []).map((row) => (
            <li key={row.student_id} data-student-id={row.student_id}>{row.status === "succeeded" ? "成功" : "失败"}</li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}

function gapText(draft) {
  const missing = (draft.gaps || []).reduce((sum, gap) => sum + Number(gap.missing_count || 0), 0);
  return missing > 0 ? "缺 " + missing + " 题" : "";
}

function slotLabel(kind) {
  return kind === "common" ? "共同" : "个性";
}

function optionsFor(pool, item) {
  const rows = (pool || []).slice();
  if (!rows.some((row) => row.id === item.question_version_id)) {
    rows.unshift({ id: item.question_version_id, stem: item.stem || item.question_version_id });
  }
  return rows;
}

function locksFromDrafts(drafts) {
  const common = [];
  const personal = {};
  for (const draft of drafts || []) {
    const own = [];
    for (const item of draft.items || []) {
      if (!item.locked) continue;
      if (item.slot_kind === "common") {
        if (!common.includes(item.question_version_id)) common.push(item.question_version_id);
      } else if (!own.includes(item.question_version_id)) {
        own.push(item.question_version_id);
      }
    }
    if (own.length) personal[draft.student_id] = own;
  }
  return { locked_common_ids: common, locked_student_items: personal };
}

function draftSignature(drafts) {
  return JSON.stringify((drafts || []).map((row) => ({
    student_id: row.student_id,
    items: (row.items || []).map((item) => item.question_version_id),
  })));
}

function paperIds(result) {
  const fromPapers = ((result && result.papers) || []).map((row) => row.paper_id).filter(Boolean);
  if (fromPapers.length) return fromPapers;
  return ((result && result.results) || []).filter((row) => row.status === "succeeded" && row.paper_id).map((row) => row.paper_id);
}

function freshKey() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  return "op-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
}
