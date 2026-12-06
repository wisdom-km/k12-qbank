import { useEffect, useRef, useState } from "react";
import { call } from "./auth.js";
import { btnOutline, field } from "./ui_tone.js";

export function AiAccuracyPanel() {
  const generation = useRef(0);
  const [choice, setChoice] = useState("");
  const [busy, setBusy] = useState(false);
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    void load("");
  }, []);

  async function load(next) {
    const ticket = generation.current + 1;
    generation.current = ticket;
    setBusy(true);
    setError(null);
    const query = next ? "?" + next : "";
    try {
      const body = await call("/api/admin/ai/accuracy" + query);
      if (generation.current !== ticket) return;
      setReport(body);
    } catch (reason) {
      if (generation.current !== ticket) return;
      setError(reason);
    } finally {
      if (generation.current === ticket) setBusy(false);
    }
  }

  function onModel(event) {
    const next = event.target.value;
    setChoice(next);
    void load(next);
  }

  const models = (report && report.available_models) || [];

  return (
    <section className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-lg flex flex-col gap-gutter-md">
      <h2>识别率对账</h2>
      <div className="flex flex-wrap items-end gap-gutter-sm">
        <label className="min-w-[12rem] flex-1">
          模型
          <select className={field} name="accuracy-model" value={choice} onChange={onModel} disabled={busy}>
            <option value="">全部</option>
            {models.map((row) => {
              const query = "provider=" + encodeURIComponent(row.provider) + "&model=" + encodeURIComponent(row.model);
              return (
                <option key={query} value={query}>
                  {row.provider} / {row.model}
                </option>
              );
            })}
          </select>
        </label>
        <button type="button" className={btnOutline} onClick={() => load(choice)} disabled={busy}>
          {busy ? "正在读取…" : "刷新对账"}
        </button>
      </div>
      {error && (
        <p className="error">
          {error.code}：{error.message}
          {error.request_id ? " " + error.request_id : ""}
        </p>
      )}
      {report && <Report report={report} />}
    </section>
  );
}

function Report({ report }) {
  if (isEmpty(report)) {
    return (
      <p className="note">
        暂无已完成对账的 AI 识别记录。当前阈值 {shown(report.current_threshold)}。
      </p>
    );
  }
  const runs = report.runs || {};
  const items = report.items || {};
  const external = runs.external_match || {};
  const page = runs.page_match || {};
  const judged = items.by_judged_by || {};
  const failed = runs.failed_by_code || {};
  return (
    <div>
      <p className="note">当前阈值 {shown(report.current_threshold)}</p>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-gutter-sm">
        <article className="bg-light-surface-container-low rounded-lg p-gutter-md">
          <p className="font-label text-label-sm text-light-on-surface-variant">总体一致率</p>
          <p className="font-headline text-headline-md tabular-nums">{shown(items.agreement_rate)}</p>
        </article>
        <article className="bg-light-surface-container-low rounded-lg p-gutter-md">
          <p className="font-label text-label-sm text-light-on-surface-variant">已批改</p>
          <p className="font-headline text-headline-md tabular-nums">{items.decided_total}</p>
        </article>
        <article className="bg-light-surface-container-low rounded-lg p-gutter-md">
          <p className="font-label text-label-sm text-light-on-surface-variant">关联 AI</p>
          <p className="font-headline text-headline-md tabular-nums">{items.linked_ai}</p>
        </article>
        <article className="bg-light-surface-container-low rounded-lg p-gutter-md">
          <p className="font-label text-label-sm text-light-on-surface-variant">Token 消耗</p>
          <p className="font-headline text-headline-md tabular-nums">{runs.input_tokens} / {runs.output_tokens}</p>
        </article>
      </div>
      <h3>运行</h3>
      <p>
        成功 {runs.succeeded}，失败 {runs.failed}，进行中 {runs.active}
      </p>
      {Object.keys(failed).length > 0 && (
        <p>
          失败原因{" "}
          {Object.entries(failed)
            .map(([code, count]) => code + " " + count)
            .join("，")}
        </p>
      )}
      <p>
        学号匹配：一致 {external.matched}，不一致 {external.mismatched}，未读到 {external.missing}
      </p>
      <p>
        页码匹配：一致 {page.matched}，不一致 {page.mismatched}，未读到 {page.missing}
      </p>
      <p>
        输入 token {runs.input_tokens}，输出 token {runs.output_tokens}
      </p>
      <h3>对账</h3>
      <p>
        已批改 {items.decided_total}，关联 AI {items.linked_ai}，未关联 {items.unlinked_manual}，总体一致率 {shown(items.agreement_rate)}
      </p>
      <p>本地判分：{judgeLine(judged.local)}</p>
      <p>模型判分：{judgeLine(judged.model)}</p>
      <h3>阈值测算</h3>
      <div className="report-scroll">
        <table>
          <thead>
            <tr>
              <th>阈值</th>
              <th>高把握题数</th>
              <th>覆盖率</th>
              <th>高把握一致率</th>
              <th>高把握误判</th>
              <th>需老师复核</th>
            </tr>
          </thead>
          <tbody>
            {(report.thresholds || []).map((row) => (
              <tr key={String(row.threshold)}>
                <td>{shown(row.threshold)}</td>
                <td>{row.confident_count}</td>
                <td>{shown(row.coverage_rate)}</td>
                <td>{shown(row.confident_accuracy)}</td>
                <td className="hint">{row.false_confident}</td>
                <td>{row.review_needed_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SampleBand report={report} />
      <TypeTable report={report} />
      <p className="font-body text-body-md text-light-on-surface-variant">{thresholdAdvice(report)}</p>
    </div>
  );
}

function SampleBand({ report }) {
  const sample = report.sample_status;
  if (!sample) return null;
  const pages = Number(sample.real_pages) || 0;
  const width = Math.max(0, Math.min(100, Math.round((pages / 50) * 100)));
  return (
    <div className="flex flex-col gap-gutter-xs">
      <h3>#103 真实样张</h3>
      <p className="font-body text-body-md">{sample.label}</p>
      <div className="h-2 rounded-full bg-light-surface-container-high" role="progressbar" aria-label="#103 真实样张进度" aria-valuemin={0} aria-valuemax={50} aria-valuenow={pages}>
        <div className="h-2 rounded-full bg-light-primary" style={{ width: width + "%" }} />
      </div>
      <p className="font-label text-label-sm text-light-on-surface-variant">目标 20–50 页。真实模型已确认 {pages} 页、{sample.real_items} 题。模拟运行 {sample.mock_pages} 页不计入。</p>
    </div>
  );
}

const TYPE_LABEL = {
  single_choice: "单选",
  multiple_choice: "多选",
  fill_blank: "填空",
  solution: "解答",
  composite: "综合",
};

function TypeTable({ report }) {
  const rows = report.by_type || [];
  if (!rows.length) return null;
  return (
    <div className="flex flex-col gap-gutter-xs">
      <h3>按题型</h3>
      <div className="report-scroll">
        <table>
          <thead>
            <tr>
              <th>题型</th>
              <th>建议数</th>
              <th>已确认</th>
              <th>匹配</th>
              <th>准确率</th>
              <th>高把握误判</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.question_type}>
                <td>{TYPE_LABEL[row.question_type] || row.question_type}</td>
                <td>{row.suggested}</td>
                <td>{row.confirmed}</td>
                <td>{row.matched}</td>
                <td>{shown(row.accuracy)}</td>
                <td className="hint">{row.false_confident}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function thresholdAdvice(report) {
  const current = Number(report.current_threshold);
  const row = (report.thresholds || []).find((item) => Number(item.threshold) === current);
  const bad = row ? Number(row.false_confident) || 0 : 0;
  const sample = report.sample_status;
  const pending = sample && sample.state === "pending_validation";
  if (bad > 0) {
    return "当前阈值有 " + bad + " 道高把握误判。可以把阈值调高，让这些题回到老师复核。" + (pending ? "真实样张还不够，先不要下结论。" : "");
  }
  if (pending) return "当前阈值下没有高把握误判。真实样张还不够，先不要下结论。";
  return "当前阈值下没有高把握误判。";
}

function isEmpty(report) {
  const runs = report.runs || {};
  const items = report.items || {};
  return (runs.total || 0) === 0 && (items.decided_total || 0) === 0;
}

function judgeLine(row) {
  if (!row) return "—";
  return "题数 " + row.total + "，可判定 " + row.decisive + "，一致 " + row.agreed + "，不一致 " + row.disagreed + "，一致率 " + shown(row.agreement_rate);
}

function shown(value) {
  if (value === null || value === undefined) return "—";
  return String(value);
}
