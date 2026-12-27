/** Admin draft box. Left crop, right structured review. Teachers never mount this. */

import { useEffect, useState } from "react";
import { call, getSession } from "./auth.js";
import { CropViewer } from "./knowledge_crop_viewer.jsx";
import { knowledgeError } from "./knowledge_labels.js";
import { MathRichText } from "./math_rich_text.jsx";
import { btnDangerOutline, btnOutline, btnPrimary, card, field } from "./ui_tone.js";

export function KnowledgeReviewWorkbench({ subjectId, items, points, methods, onChanged }) {
  const [selectedId, setSelectedId] = useState("");
  const [composer, setComposer] = useState(false);
  const [error, setError] = useState("");
  const rows = Array.isArray(items) ? items : [];
  const current = rows.find((item) => item.card && item.card.card_id === selectedId) || rows[0] || null;

  useEffect(() => {
    if (!rows.length) {
      setSelectedId("");
      return;
    }
    if (!rows.some((item) => item.card && item.card.card_id === selectedId)) {
      setSelectedId(rows[0].card.card_id);
    }
  }, [rows, selectedId]);

  return (
    <div className="min-w-0 max-w-full overflow-x-hidden flex flex-col gap-gutter-md" data-review-workbench="1">
      <div className="flex flex-wrap gap-gutter-sm items-center">
        <h2 className="font-title text-title-md m-0">待核验草稿</h2>
        <button type="button" className={btnOutline} onClick={() => setComposer((open) => !open)}>+ 录入 OCR / AI 草稿</button>
      </div>
      {error ? <p className="font-body text-body-md text-light-error m-0" role="alert">{error}</p> : null}
      {composer ? (
        <DraftForm
          subjectId={subjectId}
          onClose={() => setComposer(false)}
          onDone={() => {
            setComposer(false);
            setError("");
            onChanged();
          }}
          onError={setError}
        />
      ) : null}
      <div className="flex gap-gutter-xs overflow-x-auto min-w-0 pb-1" data-review-queue="1">
        {rows.map((item) => {
          const card = item.card;
          const pending = item.pending_version || {};
          const on = current && current.card.card_id === card.card_id;
          return (
            <button
              key={card.card_id}
              type="button"
              data-review-card={card.card_id}
              className={(on ? "border-light-primary " : "border-light-outline-variant ") + "min-w-0 max-w-full shrink-0 rounded-lg border bg-light-surface-container-lowest px-gutter-sm py-gutter-xs text-left"}
              onClick={() => setSelectedId(card.card_id)}
            >
              <span className="block font-label text-label-lg truncate">{pending.title || card.title}</span>
              <span className="block font-label text-label-sm text-light-on-surface-variant">
                {originLabel(card.origin)} · {percent(pending.confidence)} · {pending.has_crop_image ? "含原图切片" : "无原图切片"}
              </span>
            </button>
          );
        })}
        {rows.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant m-0">当前学科没有待核验草稿</p> : null}
      </div>
      {current ? (
        <ReviewPane item={current} subjectId={subjectId} points={points} methods={methods} onChanged={onChanged} onError={setError} />
      ) : null}
    </div>
  );
}

function ReviewPane({ item, subjectId, points, methods, onChanged, onError }) {
  const card = item.card;
  const pending = item.pending_version || {};
  const active = item.active_version;
  const [title, setTitle] = useState(pending.title || "");
  const [sections, setSections] = useState(copySections(pending.sections));
  const [book, setBook] = useState(pending.source_book || "");
  const [page, setPage] = useState(pending.source_page || "");
  const [pointIds, setPointIds] = useState(card.point_ids || []);
  const [methodId, setMethodId] = useState(card.method_id || "");
  const [contentDirty, setContentDirty] = useState(false);
  const [bindingDirty, setBindingDirty] = useState(false);
  const [reason, setReason] = useState("");
  const [creating, setCreating] = useState(false);
  const [pointDraft, setPointDraft] = useState({ id: "", name: "", parent: "" });
  const key = card.card_id + ":" + String(pending.version_no) + ":" + (card.point_ids || []).join(",");

  useEffect(() => {
    setTitle(pending.title || "");
    setSections(copySections(pending.sections));
    setBook(pending.source_book || "");
    setPage(pending.source_page || "");
    setPointIds(card.point_ids || []);
    setMethodId(card.method_id || "");
    setContentDirty(false);
    setBindingDirty(false);
    setCreating(false);
    setReason("");
  }, [key]);

  function markContent(update) {
    update();
    setContentDirty(true);
  }

  async function persistBinding(nextPoints, nextMethod) {
    await call("/api/knowledge/cards/" + encodeURIComponent(card.card_id) + "/binding", {
      method: "PUT",
      body: JSON.stringify({ point_ids: nextPoints, method_id: nextMethod }),
    });
  }

  async function linkPoint(pointId) {
    onError("");
    const next = pointIds.includes(pointId) ? pointIds : pointIds.concat(pointId);
    setPointIds(next);
    setBindingDirty(true);
    try {
      await persistBinding(next, methodId);
      onChanged();
    } catch (caught) {
      onError(knowledgeError(caught));
    }
  }

  async function createAndLink(event) {
    event.preventDefault();
    onError("");
    try {
      await call("/api/knowledge/points", {
        method: "POST",
        body: JSON.stringify({
          point_id: pointDraft.id.trim(),
          subject_id: subjectId,
          name: pointDraft.name.trim(),
          grade_band: "junior",
          parent_id: pointDraft.parent.trim(),
          prerequisite_ids: [],
          chapter_name: "",
        }),
      });
      const next = pointIds.includes(pointDraft.id.trim()) ? pointIds : pointIds.concat(pointDraft.id.trim());
      setPointIds(next);
      await persistBinding(next, methodId);
      setCreating(false);
      setPointDraft({ id: "", name: "", parent: "" });
      onChanged();
    } catch (caught) {
      onError(knowledgeError(caught));
    }
  }

  async function saveRevision() {
    const saved = await call("/api/knowledge/cards/" + encodeURIComponent(card.card_id) + "/versions", {
      method: "POST",
      body: JSON.stringify({
        title: title.trim(),
        sections,
        source_book: book,
        source_page: page,
        is_major_revision: false,
        ocr_crop_file_id: pending.ocr_crop_file_id || "",
        confidence: pending.confidence === undefined ? null : pending.confidence,
        uncertainty_reason: pending.uncertainty_reason || "",
      }),
    });
    const latest = saved.latest_version || saved.pending_version || {};
    return latest.version_no || pending.version_no;
  }

  async function keepPending() {
    onError("");
    try {
      if (contentDirty) await saveRevision();
      if (bindingDirty) await persistBinding(pointIds, methodId);
      onChanged();
    } catch (caught) {
      onError(knowledgeError(caught));
    }
  }

  async function approve() {
    onError("");
    try {
      let versionNo = pending.version_no;
      if (contentDirty) versionNo = await saveRevision();
      if (bindingDirty) await persistBinding(pointIds, methodId);
      await call(
        "/api/knowledge/cards/" + encodeURIComponent(card.card_id) + "/versions/" + versionNo + "/approve",
        { method: "POST", body: "{}" },
      );
      onChanged();
    } catch (caught) {
      onError(knowledgeError(caught));
    }
  }

  async function reject() {
    onError("");
    try {
      await call(
        "/api/knowledge/cards/" + encodeURIComponent(card.card_id) + "/versions/" + pending.version_no + "/reject",
        { method: "POST", body: JSON.stringify({ reason }) },
      );
      onChanged();
    } catch (caught) {
      onError(knowledgeError(caught));
    }
  }

  const matches = item.similar_points || [];
  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-gutter-md min-w-0" data-review-pane={card.card_id}>
      <CropViewer cardId={card.card_id} versionNo={pending.version_no} hasCrop={Boolean(pending.has_crop_image || pending.ocr_crop_file_id)} />
      <div className="min-w-0 flex flex-col gap-gutter-md">
        <div className={card}>
          <p className="font-body text-body-md m-0">来源 {originLabel(card.origin)} · 置信度 {percent(pending.confidence)}</p>
          {pending.uncertainty_reason ? (
            <p className="font-body text-body-md text-light-error m-0" data-uncertainty="1">不确定原因：{pending.uncertainty_reason}</p>
          ) : null}
          <p className="font-body text-body-md text-light-on-surface-variant m-0">
            来源书目 {pending.source_book || "未填"} · 页码 {pending.source_page || "未填"}
          </p>
          {card.active_version_no > 0 ? (
            <p className="font-body text-body-md m-0" data-published-guard="1">
              当前已发布为 v{card.active_version_no}，核验退回或暂存不会影响已发布版本
            </p>
          ) : null}
          {active ? <p className="font-label text-label-sm text-light-on-surface-variant m-0">已发布标题 {active.title}</p> : null}
        </div>
        <div className={card} data-similar-points="1">
          <h3 className="font-title text-title-md m-0">同名或相似知识点</h3>
          {matches.length ? matches.map((point) => (
            <div key={point.point_id} className="flex flex-wrap items-center gap-gutter-sm min-w-0" data-similar-point={point.point_id}>
              <span className="font-body text-body-md min-w-0">{point.name} · {point.match_kind === "exact" ? "同名" : "相似"}{point.chapter_name ? " · " + point.chapter_name : ""}</span>
              <button type="button" className={btnOutline} onClick={() => linkPoint(point.point_id)}>关联此知识点</button>
            </div>
          )) : (
            <p className="font-body text-body-md text-light-on-surface-variant m-0" data-similar-empty="1">当前标题未匹配到已有知识点，可直接新建并关联</p>
          )}
          <button type="button" className={btnOutline} onClick={() => setCreating((open) => !open)}>新建知识点并关联</button>
          {creating ? (
            <form className="flex flex-col gap-gutter-xs" onSubmit={createAndLink}>
              <input className={field} name="review-point-id" value={pointDraft.id} placeholder="知识点编号" onChange={(event) => setPointDraft({ ...pointDraft, id: event.target.value })} />
              <input className={field} name="review-point-name" value={pointDraft.name} placeholder="知识点名称" onChange={(event) => setPointDraft({ ...pointDraft, name: event.target.value })} />
              <input className={field} name="review-point-parent" value={pointDraft.parent} placeholder="父级编号，可空" onChange={(event) => setPointDraft({ ...pointDraft, parent: event.target.value })} />
              <button type="submit" className={btnPrimary}>创建并关联</button>
            </form>
          ) : null}
        </div>
        <label className="font-label text-label-md">标题
          <input className={field} name="review-title" value={title} onChange={(event) => markContent(() => setTitle(event.target.value))} />
        </label>
        {sections.map((section, index) => (
          <label key={index} className="font-label text-label-md">分块正文
            <textarea className={field} name={"review-body-" + index} rows={6} value={section.body} onChange={(event) => markContent(() => {
              const next = sections.slice();
              next[index] = { ...section, body: event.target.value };
              setSections(next);
            })} />
          </label>
        ))}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm">
          <label className="font-label text-label-md">书目
            <input className={field} name="review-book" value={book} onChange={(event) => markContent(() => setBook(event.target.value))} />
          </label>
          <label className="font-label text-label-md">页码
            <input className={field} name="review-page" value={page} onChange={(event) => markContent(() => setPage(event.target.value))} />
          </label>
        </div>
        <label className="font-label text-label-md">绑定知识点
          <select className={field} name="review-points" multiple value={pointIds} onChange={(event) => {
            const next = [...event.target.selectedOptions].map((option) => option.value);
            setPointIds(next);
            setBindingDirty(true);
          }}>
            {(points || []).map((point) => <option key={point.point_id} value={point.point_id}>{point.name}</option>)}
          </select>
        </label>
        <label className="font-label text-label-md">解题方法
          <select className={field} name="review-method" value={methodId} onChange={(event) => { setMethodId(event.target.value); setBindingDirty(true); }}>
            <option value="">不绑定方法</option>
            {(methods || []).map((method) => <option key={method.method_id} value={method.method_id}>{method.display_name}</option>)}
          </select>
        </label>
        <div className="min-w-0 overflow-x-hidden" data-review-preview="1">
          <MathRichText text={previewText(sections)} />
        </div>
        <div className="flex flex-wrap gap-gutter-sm">
          <button type="button" className={btnPrimary} onClick={approve}>核准并发布</button>
          <button type="button" className={btnOutline} onClick={keepPending}>保存修改（保留待核验）</button>
        </div>
        <label className="font-label text-label-md">退回原因
          <input className={field} name="review-reject-reason" value={reason} onChange={(event) => setReason(event.target.value)} />
        </label>
        <button type="button" className={btnDangerOutline} onClick={reject}>退回草稿</button>
      </div>
    </div>
  );
}

function DraftForm({ subjectId, onClose, onDone, onError }) {
  const [origin, setOrigin] = useState("ocr");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [confidence, setConfidence] = useState("0.42");
  const [uncertainty, setUncertainty] = useState("");
  const [book, setBook] = useState("");
  const [page, setPage] = useState("");
  const [file, setFile] = useState(null);

  async function submit(event) {
    event.preventDefault();
    onError("");
    try {
      let fileId = "";
      if (file) fileId = await uploadCrop(file);
      const score = confidence.trim() === "" ? null : Number(confidence);
      await call("/api/knowledge/cards", {
        method: "POST",
        body: JSON.stringify({
          card_id: "ocr-" + Date.now().toString(36),
          card_type: "concept",
          subject_id: subjectId,
          title: title.trim(),
          scope: "org_standard",
          origin,
          status: "pending_review",
          sections: [{ heading: "识别正文", body }],
          source_book: book,
          source_page: page,
          ocr_crop_file_id: fileId,
          confidence: Number.isFinite(score) ? score : null,
          uncertainty_reason: uncertainty,
        }),
      });
      onDone();
    } catch (caught) {
      onError(knowledgeError(caught));
    }
  }

  return (
    <form className={card} onSubmit={submit} data-review-composer="1">
      <label className="font-label text-label-md">来源
        <select className={field} name="draft-origin" value={origin} onChange={(event) => setOrigin(event.target.value)}>
          <option value="ocr">OCR 识别</option>
          <option value="ai_draft">AI 草稿</option>
        </select>
      </label>
      <label className="font-label text-label-md">识别标题
        <input className={field} name="draft-title" value={title} onChange={(event) => setTitle(event.target.value)} />
      </label>
      <label className="font-label text-label-md">分块正文
        <textarea className={field} name="draft-body" rows={5} value={body} onChange={(event) => setBody(event.target.value)} />
      </label>
      <label className="font-label text-label-md">置信度 0 到 1
        <input className={field} name="draft-confidence" value={confidence} onChange={(event) => setConfidence(event.target.value)} />
      </label>
      <label className="font-label text-label-md">不确定原因
        <input className={field} name="draft-uncertainty" value={uncertainty} onChange={(event) => setUncertainty(event.target.value)} />
      </label>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm">
        <label className="font-label text-label-md">书目
          <input className={field} name="draft-book" value={book} onChange={(event) => setBook(event.target.value)} />
        </label>
        <label className="font-label text-label-md">页码
          <input className={field} name="draft-page" value={page} onChange={(event) => setPage(event.target.value)} />
        </label>
      </div>
      <label className="font-label text-label-md">原图切片 PNG 或 JPEG
        <input className={field} name="draft-crop" type="file" accept="image/png,image/jpeg" onChange={(event) => setFile(event.target.files && event.target.files[0] ? event.target.files[0] : null)} />
      </label>
      <div className="flex flex-wrap gap-gutter-sm">
        <button type="submit" className={btnPrimary}>保存为待核验草稿</button>
        <button type="button" className={btnOutline} onClick={onClose}>取消</button>
      </div>
    </form>
  );
}

async function uploadCrop(file) {
  const data = new FormData();
  data.append("file", file);
  const headers = { Accept: "application/json" };
  const session = getSession();
  if (session && session.csrf_token) headers["X-K12-CSRF"] = session.csrf_token;
  const response = await fetch("/api/knowledge/crop-images", {
    method: "POST",
    credentials: "same-origin",
    headers,
    body: data,
  });
  const text = await response.text();
  const payload = text ? JSON.parse(text) : {};
  if (!response.ok) {
    const error = new Error(payload.message || "上传失败");
    error.code = payload.code || "refused";
    throw error;
  }
  return payload.file_id || "";
}

function originLabel(origin) {
  if (origin === "ocr") return "OCR 识别";
  if (origin === "ai_draft") return "AI 草稿";
  return "教师建议";
}

function percent(value) {
  if (value === null || value === undefined || value === "") return "未给出";
  const number = Number(value);
  if (!Number.isFinite(number)) return "未给出";
  return Math.round(number * 100) + "%";
}

function copySections(rows) {
  const list = Array.isArray(rows) ? rows : [];
  if (!list.length) return [{ heading: "识别正文", body: "" }];
  return list.map((row) => ({ heading: row.heading || "", body: row.body || "" }));
}

function previewText(sections) {
  return sections.map((section) => {
    const heading = section.heading ? "## " + section.heading + "\n" : "";
    return heading + (section.body || "");
  }).join("\n\n");
}
