import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Icon } from "./icons.jsx";
import { btnOutline, btnPrimary, card } from "./ui_tone.js";

export function GrowthPanel({ report, scope, onScope, termKey, onTerm }) {
  const terms = report && Array.isArray(report.available_terms) ? report.available_terms : [];
  const priors = report && Array.isArray(report.prerequisites) ? report.prerequisites : [];
  const weak = report && Array.isArray(report.weak_points) ? report.weak_points : [];
  return (
    <section className={scope === "all" ? card : "min-w-0"} aria-label="成长档案范围">
      <div className="grid grid-cols-2 gap-gutter-sm lg:flex lg:flex-wrap lg:items-center">
        <button type="button" className={(scope === "term" ? btnPrimary : btnOutline) + " h-11 min-h-11 w-full lg:w-auto"} aria-pressed={scope === "term"} onClick={() => onScope("term")}><Icon name="timeline" />单学期</button>
        <button type="button" className={(scope === "all" ? btnPrimary : btnOutline) + " h-11 min-h-11 w-full lg:w-auto"} aria-pressed={scope === "all"} onClick={() => onScope("all")}><Icon name="heartbeat" />全周期</button>
        {scope === "term" ? (
          <select className="col-span-2 lg:col-span-1 h-11 min-h-11 w-full lg:w-auto min-w-0 lg:min-w-[9.5rem] px-gutter-sm rounded bg-light-surface-container-low border border-light-outline-variant font-body text-body-md text-light-on-surface" name="term-key" aria-label="选择学期" value={termKey} onChange={(event) => onTerm(event.target.value)}>
            <option value="">当前学期</option>
            {terms.filter((row) => row.term_key).map((row) => <option key={row.term_key} value={row.term_key}>{row.label}</option>)}
          </select>
        ) : <p className="col-span-2 lg:col-span-1 font-body text-body-md text-light-on-surface-variant">全周期把小学到高中的已确认轨迹放在同一条时间轴上。</p>}
      </div>
      {scope === "all" ? (
        <div className="flex flex-col gap-gutter-sm">
          <h2 className="font-title text-title-md">高频薄弱知识点</h2>
          {weak.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">暂无反复薄弱知识点。</p> : (
            <ul className="list-none p-0 m-0">
              {weak.map((row) => <li key={row.point_id} className="font-body text-body-md">{row.name} · 失分 {row.misses} 次</li>)}
            </ul>
          )}
          <h2 className="font-title text-title-md">跨学段前置知识溯源</h2>
          {priors.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant">暂无跨学段前置建议</p> : (
            <ul className="list-none p-0 m-0 flex flex-col gap-gutter-xs">
              {priors.map((row) => (
                <li key={row.point_id + row.prerequisite_id} className="p-gutter-sm rounded bg-light-surface-container-low">
                  <p className="font-body text-body-md">{row.hint}</p>
                  <p className="font-label text-label-md text-light-on-surface-variant">掌握率 {row.mastery}%</p>
                  <Link className="font-label text-label-md text-light-primary" to={"/?focus=" + encodeURIComponent((row.wrong_question_ids || []).join(","))}>去题库补基</Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : null}
    </section>
  );
}

export function PdfExportDialog({ open, onClose, onSave }) {
  const [includeName, setIncludeName] = useState(false);
  useEffect(() => {
    if (open) setIncludeName(false);
  }, [open]);
  if (!open) return null;
  return (
    <div className="border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-sm bg-light-surface-container-lowest" role="dialog" aria-label="导出 PDF">
      <h2 className="font-title text-title-md"><Icon name="pdf" />导出学习报告</h2>
      <label className="inline-flex items-center gap-gutter-xs font-body text-body-md">
        <input type="checkbox" name="include-name" checked={includeName} onChange={(event) => setIncludeName(event.target.checked)} />
        打印学生姓名（仅用于面向本生家长沟通）
      </label>
      <div className="flex flex-wrap gap-gutter-sm">
        <button type="button" className={btnPrimary} onClick={() => onSave(includeName)}>确认下载</button>
        <button type="button" className={btnOutline} onClick={onClose}>取消</button>
      </div>
    </div>
  );
}
