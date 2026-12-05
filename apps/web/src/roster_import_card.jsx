import { useState } from "react";
import { getSession } from "./auth.js";
import { Icon } from "./icons.jsx";
import { btnOutline, btnPrimary, card } from "./ui_tone.js";

export function RosterImportCard({ onImported }) {
  const [preview, setPreview] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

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

  async function previewFile(file) {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const body = await postFile(file, 1);
      setPreview(body);
    } catch (reason) {
      setPreview(null);
      setError(reason.message || "预演失败");
    } finally {
      setBusy(false);
    }
  }

  async function commit(file) {
    setBusy(true);
    setError("");
    try {
      const body = await postFile(file, 0);
      setPreview(body);
      if (onImported) onImported();
    } catch (reason) {
      setError(reason.message || "写入失败");
    } finally {
      setBusy(false);
    }
  }

  const errors = preview && Array.isArray(preview.errors) ? preview.errors : [];
  const canWrite = preview && errors.length === 0 && preview.total_rows > 0 && !preview.applied;

  return (
    <section className={card}>
      <h2 className="font-headline text-headline-md"><Icon name="spreadsheet" />批量导入名册（Excel / CSV）</h2>
      <p className="font-body text-body-md text-light-on-surface-variant">先下载模板，预演不写库。零报错后再确认写入。单文件不超过 2 MB。</p>
      <div className="flex flex-wrap gap-gutter-sm">
        <button type="button" className={btnOutline} onClick={() => download("xlsx").catch(() => setError("模板下载失败"))}>下载 Excel 模板</button>
        <button type="button" className={btnOutline} onClick={() => download("csv").catch(() => setError("模板下载失败"))}>下载 CSV 模板</button>
      </div>
      <label className="font-label text-label-md">
        选择或拖入文件
        <input
          className="block mt-gutter-xs"
          name="roster-file"
          type="file"
          accept=".xlsx,.csv,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          onChange={(event) => {
            const file = event.target.files && event.target.files[0];
            event.target.form && event.target.form.reset && null;
            previewFile(file);
            event.target.setAttribute("data-file-name", file ? file.name : "");
            event.target.fileRef = file;
          }}
        />
      </label>
      <div
        className="rounded border border-dashed border-light-outline-variant p-gutter-sm font-label text-label-md text-light-on-surface-variant"
        onDragOver={(event) => event.preventDefault()}
        onDrop={(event) => {
          event.preventDefault();
          const file = event.dataTransfer.files && event.dataTransfer.files[0];
          const input = event.currentTarget.parentElement.querySelector("input[name=roster-file]");
          if (input) input.fileRef = file;
          previewFile(file);
        }}
      >
        将 Excel 或 CSV 拖到这里
      </div>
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
          <button
            type="button"
            className={btnPrimary}
            disabled={!canWrite || busy}
            onClick={() => {
              const input = document.querySelector("input[name=roster-file]");
              const file = input && (input.fileRef || (input.files && input.files[0]));
              if (file) commit(file);
            }}
          >
            确认写入数据库
          </button>
          {preview.applied ? <p className="font-label text-label-md">已写入。新建 {preview.created || 0}，更新 {preview.updated || 0}，复学 {preview.reactivated || 0}。</p> : null}
        </div>
      ) : null}
    </section>
  );
}

async function postFile(file, dryRun) {
  const data = new FormData();
  data.append("file", file, file.name);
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
    throw error;
  }
  return body;
}
