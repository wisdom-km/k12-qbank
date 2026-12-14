import { useRef, useState } from "react";
import { getSession } from "./auth.js";
import { Icon } from "./icons.jsx";
import { btnOutline, btnPrimary, card } from "./ui_tone.js";

const CHANGED = "文件内容或名册已变化，请重新预演后再确认写入";

function freshKey() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  return "op-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
}

export function RosterImportCard({ onImported }) {
  const [preview, setPreview] = useState(null);
  const [file, setFile] = useState(null);
  const [fileName, setFileName] = useState("");
  const [operationKey, setOperationKey] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const genRef = useRef(0);

  function takeFile(next) {
    const generation = genRef.current + 1;
    genRef.current = generation;
    setPreview(null);
    setError("");
    setBusy(Boolean(next));
    setFile(next || null);
    setFileName(next && next.name ? next.name : "");
    const key = next ? freshKey() : "";
    setOperationKey(key);
    if (next) void previewFile(next, generation);
  }

  async function download(format) {
    setError("");
    const response = await fetch("/api/students/import/template?format=" + format, { credentials: "same-origin" });
    if (!response.ok) {
      setError("模板下载失败");
      return;
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = format === "csv" ? "roster-template.csv" : "roster-template.xlsx";
    link.click();
    URL.revokeObjectURL(url);
  }

  async function previewFile(next, generation) {
    try {
      const body = await postFile(next, 1, null, "");
      if (genRef.current !== generation) return;
      setPreview(body);
    } catch (reason) {
      if (genRef.current !== generation) return;
      setPreview(null);
      setError((reason && reason.message) || "预演失败");
    } finally {
      if (genRef.current === generation) setBusy(false);
    }
  }

  async function commit() {
    if (!file || !preview || busy) return;
    const generation = genRef.current;
    setBusy(true);
    setError("");
    try {
      const body = await postFile(file, 0, preview, operationKey);
      if (genRef.current !== generation) return;
      setPreview(body);
      if (onImported) onImported();
    } catch (reason) {
      if (genRef.current !== generation) return;
      if (reason && reason.code === "import_preview_changed") {
        setPreview(null);
        setFile(null);
        setError(CHANGED);
      } else {
        setError((reason && reason.message) || "写入失败");
      }
    } finally {
      if (genRef.current === generation) setBusy(false);
    }
  }

  const errors = preview && Array.isArray(preview.errors) ? preview.errors : [];
  const bound = Boolean(
    preview
    && preview.preview_token
    && preview.file_sha256
    && preview.plan_digest
    && preview.roster_revision
    && file,
  );
  const canWrite = bound && errors.length === 0 && preview.total_rows > 0 && !preview.applied;

  return (
    <section className={card}>
      <h2 className="font-headline text-headline-md inline-flex items-center gap-2"><Icon name="spreadsheet" />批量导入名册（Excel / CSV）</h2>
      <p className="font-body text-body-md text-light-on-surface-variant">先下载模板，预演不写库。零报错后再确认写入。单文件不超过 2 MB。</p>
      <div className="flex flex-wrap gap-gutter-sm">
        <button type="button" className={btnOutline} onClick={() => download("xlsx").catch(() => setError("模板下载失败"))}>下载 Excel 模板</button>
        <button type="button" className={btnOutline} onClick={() => download("csv").catch(() => setError("模板下载失败"))}>下载 CSV 模板</button>
      </div>
      <label
        className="rounded border border-dashed border-light-outline-variant p-gutter-md font-label text-label-md text-light-on-surface-variant inline-flex flex-col items-center justify-center gap-2 cursor-pointer"
        onDragOver={(event) => event.preventDefault()}
        onDrop={(event) => {
          event.preventDefault();
          const dropped = event.dataTransfer.files && event.dataTransfer.files[0];
          takeFile(dropped || null);
        }}
      >
        <input
          className="sr-only"
          name="roster-file"
          type="file"
          accept=".xlsx,.csv,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          onChange={(event) => {
            const picked = event.target.files && event.target.files[0];
            takeFile(picked || null);
          }}
        />
        {fileName ? "已选择 " + fileName : "将 Excel 或 CSV 拖到这里，或点击选择"}
      </label>
      {busy ? <p className="font-label text-label-md">正在读取…</p> : null}
      {error ? <p className="font-body text-body-md text-light-error" role="alert">{error}</p> : null}
      {preview ? (
        <div className="flex flex-col gap-gutter-xs">
          <p className="font-body text-body-md">共 {preview.total_rows} 行，新建 {(preview.to_create || []).length}，更新或复学 {(preview.to_reactivate_or_update || []).length}，报错 {errors.length}</p>
          <ul className="list-none p-0 m-0">
            {(preview.to_create || []).map((row) => <li key={"c" + row.row} className="font-label text-label-md">第 {row.row} 行新建 {row.name}</li>)}
            {(preview.to_reactivate_or_update || []).map((row) => <li key={"u" + row.row} className="font-label text-label-md">第 {row.row} 行{row.action === "reactivate" ? "复学" : "更新"} {row.name}</li>)}
            {errors.map((row) => <li key={"e" + row.row + row.column} className="font-body text-body-md text-light-error">第 {row.row} 行 {row.column}：{row.message}</li>)}
          </ul>
          <button type="button" className={btnPrimary} disabled={!canWrite || busy} onClick={commit}>确认写入数据库</button>
          {preview.applied ? <p className="font-label text-label-md">已写入。新建 {preview.created || 0}，更新 {preview.updated || 0}，复学 {preview.reactivated || 0}。</p> : null}
        </div>
      ) : null}
    </section>
  );
}

async function postFile(file, dryRun, binding, operationKey) {
  const data = new FormData();
  data.append("file", file, file.name);
  if (binding) {
    data.append("preview_token", String(binding.preview_token || ""));
    data.append("expected_file_sha256", String(binding.file_sha256 || ""));
    data.append("expected_plan_digest", String(binding.plan_digest || ""));
    data.append("expected_roster_revision", String(binding.roster_revision || ""));
  }
  if (operationKey) data.append("operation_key", operationKey);
  const headers = {};
  const session = getSession();
  if (session && session.csrf_token) headers["X-K12-CSRF"] = session.csrf_token;
  const response = await fetch("/api/students/import?dry_run=" + dryRun, {
    method: "POST",
    credentials: "same-origin",
    headers,
    body: data,
  });
  const text = await response.text();
  let body = {};
  try {
    body = text ? JSON.parse(text) : {};
  } catch {
    body = {};
  }
  if (!response.ok) {
    const message = body.message || (body.errors && body.errors[0] && body.errors[0].message) || "导入失败";
    const error = new Error(message);
    error.body = body;
    error.code = body.code || "";
    error.status = response.status;
    throw error;
  }
  return body;
}
