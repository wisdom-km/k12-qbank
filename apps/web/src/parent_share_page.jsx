import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Icon } from "./icons.jsx";
import { AbilityRadar, ScoreTrend } from "./report_charts.jsx";
import { btnPrimary } from "./ui_tone.js";

const STATUS_COPY = {
  not_found: "链接不存在",
  expired: "这份链接已过期",
  revoked: "这份链接已撤销",
  locked: "访问码已锁定，请 15 分钟后再试",
};

async function readPublic(path, options) {
  const response = await fetch(path, {
    credentials: "omit",
    ...options,
    headers: {
      Accept: "application/json",
      ...((options && options.headers) || {}),
    },
  });
  const text = await response.text();
  let body = {};
  try {
    body = text ? JSON.parse(text) : {};
  } catch {
    body = {};
  }
  return { ok: response.ok, status: response.status, body };
}

export function ParentSharePage() {
  const { token = "" } = useParams();
  const [meta, setMeta] = useState(null);
  const [report, setReport] = useState(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [offline, setOffline] = useState(false);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let live = true;
    readPublic("/api/public/shares/" + encodeURIComponent(token) + "/meta").then((result) => {
      if (!live) return;
      if (result.status >= 500) {
        setOffline(true);
        return;
      }
      setMeta(result.body || { status: "not_found", needs_passcode: false });
    }).catch(() => {
      if (live) setOffline(true);
    });
    return () => {
      live = false;
    };
  }, [token, tick]);

  async function unlock(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await readPublic("/api/public/shares/" + encodeURIComponent(token) + "/unlock", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ passcode: code }),
      });
      if (!result.ok) {
        setError(result.body.message || "访问码不正确");
        if (result.body.code === "share_locked") {
          setMeta((current) => ({ ...(current || {}), status: "locked", needs_passcode: false }));
        }
        if (result.body.code === "share_unavailable") {
          setMeta((current) => ({ ...(current || {}), status: "expired", needs_passcode: false }));
        }
        return;
      }
      setReport(result.body);
    } catch {
      setError("网络不通，请稍后再试");
    } finally {
      setBusy(false);
    }
  }

  const brand = report ? report.brand : meta || {};
  const status = meta && meta.status ? meta.status : "not_found";

  return (
    <div className="min-h-screen overflow-x-hidden bg-light-surface text-light-on-surface">
      <main className="mx-auto w-full max-w-lg px-gutter-md py-gutter-lg flex flex-col gap-gutter-lg">
        <header className="flex flex-col items-center text-center gap-gutter-sm">
          {brand.logo_url ? <img src={brand.logo_url} alt="" className="h-14 w-14 rounded-lg object-cover" /> : (
            <span className="inline-flex items-center justify-center w-14 h-14 rounded-lg bg-light-primary text-light-on-primary" aria-hidden="true"><Icon name="report" /></span>
          )}
          <p className="font-title text-title-lg">{brand.org_name || ""}</p>
          {brand.org_slogan ? <p className="font-body text-body-md text-light-on-surface-variant">{brand.org_slogan}</p> : null}
        </header>
        {report ? <ReportCard report={report} /> : (
          <section className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-lg flex flex-col items-center gap-gutter-md text-center shadow-sm">
            <h1 className="font-headline text-headline-lg">家长成长报告查看</h1>
            {!meta && offline ? (
              <div role="alert" className="flex flex-col items-center gap-gutter-md">
                <p className="font-body text-body-md">报告没有打开，请检查网络</p>
                <button type="button" className={btnPrimary} onClick={() => { setOffline(false); setTick((value) => value + 1); }}>重新打开</button>
              </div>
            ) : !meta ? (
              <p role="status" className="font-body text-body-md">正在打开</p>
            ) : status !== "valid" ? (
              <p role="status" className="w-full flex items-start gap-gutter-sm text-left rounded-lg border-l-4 border-light-error bg-light-error-container p-gutter-md font-body text-body-md">
                <Icon name={status === "locked" ? "lock" : "alert"} />
                <span>{STATUS_COPY[status] || "这份链接已失效"}</span>
              </p>
            ) : (
              <form className="w-full flex flex-col items-center gap-gutter-md" onSubmit={unlock}>
                <div className="w-full">
                  <p className="font-label text-label-md text-left mb-gutter-sm">4 位访问码</p>
                  <div className="relative">
                    <input
                      name="passcode"
                      aria-label="4 位访问码"
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      maxLength={4}
                      className="peer absolute inset-0 w-full opacity-0"
                      value={code}
                      onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, 4))}
                    />
                    <div className="grid grid-cols-4 gap-gutter-sm pointer-events-none rounded-lg peer-focus:outline peer-focus:outline-2 peer-focus:outline-offset-4 peer-focus:outline-light-primary" aria-hidden="true">
                      {[0, 1, 2, 3].map((index) => (
                        <span key={index} className="h-14 rounded-lg border border-light-outline-variant bg-light-surface-container-low flex items-center justify-center font-mono text-title-lg tabular-nums">{code[index] || ""}</span>
                      ))}
                    </div>
                  </div>
                </div>
                <button type="submit" className={btnPrimary + " min-h-12 w-full"} disabled={busy || code.length !== 4}>
                  {busy ? "正在打开" : "解锁"}
                </button>
                {error ? (
                  <p role="alert" className="w-full flex items-start gap-gutter-sm text-left rounded-lg border-l-4 border-light-error bg-light-error-container p-gutter-md font-body text-body-md text-light-error">
                    <Icon name="alert" />
                    <span>{error}</span>
                  </p>
                ) : null}
              </form>
            )}
          </section>
        )}
        <p className="text-center font-label text-label-sm text-light-on-surface-variant">由光束科技有限公司提供技术支持 · 本页面仅供家长只读查看</p>
      </main>
    </div>
  );
}

function ReportCard({ report }) {
  const summary = report.summary || {};
  const review = report.review || {};
  const delta = summary.delta;
  const deltaText = delta === null || delta === undefined ? "—" : (Number(delta) > 0 ? "+" : "") + Number(delta).toFixed(1);
  return (
    <article className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-lg flex flex-col gap-gutter-lg shadow-sm">
      <header className="flex flex-col gap-gutter-xs rounded-lg bg-light-surface-container-low p-gutter-md">
        <h1 className="font-headline text-headline-lg">{report.student_label}</h1>
        <p className="font-body text-body-md text-light-on-surface-variant">{report.subject_name} · {report.period_label}</p>
      </header>
      <section className="grid grid-cols-3 gap-gutter-sm text-center">
        <Metric icon="check" label="已确认" value={summary.confirmed_items === null || summary.confirmed_items === undefined ? "—" : String(summary.confirmed_items)} />
        <Metric icon="heartbeat" label="正确率" value={summary.avg_paper_rate === null || summary.avg_paper_rate === undefined ? "暂无有效数据" : Number(summary.avg_paper_rate).toFixed(1) + "%"} />
        <Metric icon="timeline" label="较首次变化" value={deltaText} />
      </section>
      {report.recheck_notice ? <p className="font-body text-body-md text-light-on-surface" role="status">{report.recheck_notice}</p> : null}
      <section className="w-full max-w-full overflow-hidden bg-light-surface-container-low rounded-lg p-gutter-md">
        <ScoreTrend points={report.trajectory || []} empty="老师还没有录入成绩" />
        {(report.trajectory || []).some((row) => row.source === "paper") ? null : <p className="font-body text-body-md text-light-on-surface-variant">暂无已批完纸卷成绩</p>}
      </section>
      <section className="w-full max-w-full overflow-hidden bg-light-surface-container-low rounded-lg p-gutter-md flex items-center justify-center">
        <AbilityRadar dimensions={report.abilities || []} />
      </section>
      <Comment title="优势亮点" text={review.strengths} tone="good" icon="check" />
      <Comment title="薄弱环节" text={review.weaknesses} tone="weak" icon="alert" />
      <Comment title="改进建议" text={review.suggestions} tone="next" icon="edit" />
      {(report.weak_points || []).map((row) => (
        <section key={String(row.name)} className="p-gutter-md rounded-lg border-l-4 border-light-error bg-warning-container/40">
          <h2 className="font-title text-title-md">薄弱知识点</h2>
          <p className="font-body text-body-md">{row.name}</p>
        </section>
      ))}
      {(report.prerequisites || []).map((row) => (
        <section key={String(row.prerequisite_name) + String(row.point_name)} className="p-gutter-md rounded-lg border-l-4 border-light-primary bg-light-surface-container-low">
          <h2 className="font-title text-title-md">前置提醒</h2>
          <p className="font-body text-body-md">{row.hint || row.prerequisite_name}</p>
        </section>
      ))}
    </article>
  );
}

function Metric({ icon, label, value }) {
  return (
    <div className="min-w-0 p-gutter-sm rounded-lg bg-light-surface-container-low flex flex-col items-center gap-gutter-xs">
      <span className="inline-flex items-center justify-center w-8 h-8 rounded-full bg-light-primary text-light-on-primary" aria-hidden="true"><Icon name={icon} /></span>
      <p className="font-label text-label-sm text-light-on-surface-variant">{label}</p>
      <p className="font-title text-title-md tabular-nums break-words">{value}</p>
    </div>
  );
}

function Comment({ title, text, tone, icon }) {
  const edge = tone === "good" ? "border-l-4 border-success" : tone === "weak" ? "border-l-4 border-light-error" : "border-l-4 border-light-primary";
  return (
    <section className={edge + " rounded-lg bg-light-surface-container-low p-gutter-md flex flex-col gap-gutter-xs"}>
      <h2 className="font-title text-title-md inline-flex items-center gap-gutter-xs"><Icon name={icon} />{title}</h2>
      <p className="font-body text-body-md">{text || "老师尚未保存这段评语。"}</p>
    </section>
  );
}
