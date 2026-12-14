import { useRef, useState } from "react";
import { getSession } from "./auth.js";
import { PACK_KINDS, knowledgeError } from "./knowledge_labels.js";
import { btnOutline, btnPrimary, card, field } from "./ui_tone.js";

function freshKey() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  return "op-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
}

export function KnowledgePackDesk({ subjectId, csrfToken, onImported }) {
  const [frozen, setFrozen] = useState(null);
  const [fileName, setFileName] = useState("");
  const [includeRetired, setIncludeRetired] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const genRef = useRef(0);

  function takeFile(next) {
    const generation = genRef.current + 1;
    genRef.current = generation;
    setFrozen(null);
    setError("");
    setNotice("");
    setFileName(next && next.name ? next.name : "");
    if (!next) return;
    const operationKey = freshKey();
    setBusy(true);
    void previewFile(next, generation, operationKey);
  }

  async function previewFile(next, generation, operationKey) {
    try {
      const body = await postPack(next, { dryRun: 1, publish: 0, operationKey, csrfToken });
      if (genRef.current !== generation) return;
      setFrozen({
        file: next,
        valid: body.valid === true,
        errors: Array.isArray(body.errors) ? body.errors : [],
        diff: body.diff || {},
        preview_token: body.preview_token || "",
        pack_sha256: body.pack_sha256 || "",
        knowledge_revision: body.knowledge_revision || "",
        plan_digest: body.plan_digest || "",
        operationKey,
      });
    } catch (reason) {
      if (genRef.current !== generation) return;
      setFrozen(null);
      setError(knowledgeError(reason));
    } finally {
      if (genRef.current === generation) setBusy(false);
    }
  }

  async function download() {
    setError("");
    const query = "subject_id=" + encodeURIComponent(subjectId) + (includeRetired ? "&include_retired=1" : "");
    const response = await fetch("/api/admin/knowledge/pack/export?" + query, { credentials: "same-origin" });
    if (!response.ok) {
      setError("导出失败");
      return;
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    const named = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") || "");
    link.href = url;
    link.download = named ? named[1] : "knowledge-pack.zip";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  async function commit(publish) {
    if (!frozen || frozen.valid !== true || busy) return;
    const generation = genRef.current;
    setBusy(true);
    setError("");
    try {
      await postPack(frozen.file, {
        dryRun: 0,
        publish,
        operationKey: frozen.operationKey,
        csrfToken,
        binding: frozen,
      });
      if (genRef.current !== generation) return;
      setFrozen(null);
      setFileName("");
      setNotice(publish ? "已导入并发布当前学科知识包" : "已导入为草稿");
      if (onImported) onImported();
    } catch (reason) {
      if (genRef.current !== generation) return;
      if (reason && reason.code === "pack_preview_changed") {
        setFrozen(null);
        setFileName("");
        setError(knowledgeError(reason));
      } else {
        setError(knowledgeError(reason));
      }
    } finally {
      if (genRef.current === generation) setBusy(false);
    }
  }

  const canWrite = Boolean(frozen && frozen.valid === true && frozen.file && frozen.preview_token && !busy);

  return (
    <section className={card} data-preview-token={frozen && frozen.preview_token ? frozen.preview_token : ""}>
      <h2 className="font-headline text-headline-md m-0">双向知识包</h2>
      <p className="font-body text-body-md text-light-on-surface-variant m-0">先预演，确认无误后再落库。预演通过后绑定的文件和令牌不会跟着后到的旧结果改变。</p>
      <label className="inline-flex items-center gap-gutter-xs font-label text-label-md">
        <input name="include-retired" type="checkbox" checked={includeRetired} onChange={(event) => setIncludeRetired(event.target.checked)} />
        导出时包含已停用项
      </label>
      <button type="button" className={btnOutline} onClick={() => download().catch(() => setError("导出失败"))}>导出当前学科知识包 (.zip)</button>
      <label className="font-label text-label-md">选择知识包
        <input
          className={field}
          name="knowledge-pack"
          type="file"
          accept=".zip,application/zip"
          onChange={(event) => {
            const picked = event.target.files && event.target.files[0];
            takeFile(picked || null);
          }}
        />
      </label>
      {fileName ? <p className="font-label text-label-md m-0">已选择 {fileName}</p> : null}
      {busy ? <p className="font-label text-label-md m-0">正在预演…</p> : null}
      {frozen ? (
        <div className="flex flex-col gap-gutter-sm">
          <p className="font-body text-body-md m-0">{frozen.valid ? "预演通过" : "预演未通过"}</p>
          {frozen.errors.length ? (
            <ul className="list-disc pl-5 m-0">
              {frozen.errors.map((item) => <li key={String(item)} className="font-body text-body-md text-light-error">{String(item)}</li>)}
            </ul>
          ) : null}
          <table>
            <thead>
              <tr>
                <th>对象</th>
                <th>新建</th>
                <th>更新</th>
                <th>未变</th>
              </tr>
            </thead>
            <tbody>
              {PACK_KINDS.map(([key, label]) => {
                const row = frozen.diff[key] || {};
                return (
                  <tr key={key}>
                    <td>{label}</td>
                    <td>{Number(row.create) || 0}</td>
                    <td>{Number(row.update) || 0}</td>
                    <td>{Number(row.unchanged) || 0}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <div className="flex flex-wrap gap-gutter-sm">
            <button type="button" className={btnOutline} disabled={!canWrite} onClick={() => commit(0)}>导入为草稿 (publish=0)</button>
            <button type="button" className={btnPrimary} disabled={!canWrite} onClick={() => commit(1)}>导入并发布 (publish=1)</button>
          </div>
        </div>
      ) : null}
      {notice ? <p className="font-body text-body-md m-0" role="status">{notice}</p> : null}
      {error ? <p className="font-body text-body-md text-light-error m-0" role="alert">{error}</p> : null}
    </section>
  );
}

async function postPack(file, options) {
  const data = new FormData();
  data.append("file", file, file.name || "knowledge.zip");
  if (options.binding) {
    data.append("preview_token", String(options.binding.preview_token || ""));
    data.append("expected_pack_sha256", String(options.binding.pack_sha256 || ""));
    data.append("expected_knowledge_revision", String(options.binding.knowledge_revision || ""));
    data.append("expected_plan_digest", String(options.binding.plan_digest || ""));
  }
  if (options.operationKey) data.append("operation_key", options.operationKey);
  data.append("dry_run", String(options.dryRun));
  data.append("publish", String(options.publish));
  const headers = {};
  const session = getSession();
  const token = options.csrfToken || (session && session.csrf_token) || "";
  if (token) headers["X-K12-CSRF"] = token;
  const response = await fetch(
    "/api/admin/knowledge/pack/import?dry_run=" + options.dryRun + "&publish=" + options.publish,
    { method: "POST", credentials: "same-origin", headers, body: data },
  );
  const text = await response.text();
  let body = {};
  try {
    body = text ? JSON.parse(text) : {};
  } catch {
    body = {};
  }
  if (!response.ok) {
    const error = new Error(body.message || "导入失败");
    error.code = body.code || "";
    error.status = response.status;
    error.body = body;
    throw error;
  }
  return body;
}
