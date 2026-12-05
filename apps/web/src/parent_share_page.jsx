import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { AbilityRadar, ScoreTrend } from "./report_charts.jsx";
import { btnPrimary } from "./ui_tone.js";

const passcodeField =
  "w-full px-gutter-sm py-gutter-sm rounded bg-light-surface-container-low border border-light-outline-variant font-mono text-body-md text-center tracking-widest text-light-on-surface";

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

  useEffect(() => {
    let live = true;
    readPublic("/api/public/shares/" + encodeURIComponent(token) + "/meta").then((result) => {
      if (!live) return;
      setMeta(result.body || { status: "not_found", needs_passcode: false });
    });
    return () => {
      live = false;
    };
  }, [token]);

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
    } finally {
      setBusy(false);
    }
  }

  const brand = report ? report.brand : meta || {};
  const status = meta && meta.status ? meta.status : "not_found";

  return (
    <div className="min-h-screen overflow-x-hidden bg-light-surface text-light-on-surface">
      <main className="mx-auto w-full max-w-lg px-gutter-md py-gutter-lg flex flex-col gap-gutter-md">
        <header className="flex flex-col items-center text-center gap-gutter-xs">
          {brand.logo_url ? <img src={brand.logo_url} alt="" className="h-12 w-auto max-w-full" /> : null}
          <p className="font-title text-title-lg">{brand.org_name || ""}</p>
          {brand.org_slogan ? <p className="font-body text-body-md text-light-on-surface-variant">{brand.org_slogan}</p> : null}
        </header>
        {report ? <ReportCard report={report} /> : (
          <section className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-lg flex flex-col items-center gap-gutter-md text-center">
            <h1 className="font-headline text-headline-lg">家长成长报告查看</h1>
            {!meta ? (
              <p role="status" className="font-body text-body-md">正在打开</p>
            ) : status !== "valid" ? (
              <p role="status" className="font-body text-body-md">{STATUS_COPY[status] || "这份链接已失效"}</p>
            ) : (
              <form className="w-full flex flex-col items-center gap-gutter-sm" onSubmit={unlock}>
                <label className="w-full font-label text-label-md text-left">
                  4 位访问码
                  <input
                    name="passcode"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={4}
                    className={passcodeField}
                    value={code}
                    onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, 4))}
                  />
                </label>
                <button type="submit" className={btnPrimary} disabled={busy || code.length !== 4}>
                  {busy ? "正在打开" : "解锁"}
                </button>
                {error ? <p role="alert" className="font-body text-body-md text-light-error">{error}</p> : null}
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
  const deltaText = delta === null || delta === undefined ? "较首次 —" : "较首次 " + (Number(delta) > 0 ? "+" : "") + Number(delta).toFixed(1);
  return (
    <article className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-md">
      <header className="flex flex-col gap-gutter-xs">
        <h1 className="font-headline text-headline-lg">{report.student_label}</h1>
        <p className="font-body text-body-md text-light-on-surface-variant">{report.subject_name} · {report.period_label}</p>
      </header>
      <section className="grid grid-cols-3 gap-gutter-xs text-center">
        <Metric label="已确认" value={summary.confirmed_items === null || summary.confirmed_items === undefined ? "—" : String(summary.confirmed_items)} />
        <Metric label="正确率" value={summary.avg_paper_rate === null || summary.avg_paper_rate === undefined ? "—" : Number(summary.avg_paper_rate).toFixed(1) + "%"} />
        <Metric label="变化" value={deltaText} />
      </section>
      <section className="w-full bg-light-surface-container-low rounded-md p-gutter-sm">
        <ScoreTrend points={report.trajectory || []} />
      </section>
      <section className="w-full bg-light-surface-container-low rounded-md p-gutter-sm flex items-center justify-center">
        <AbilityRadar dimensions={report.abilities || []} />
      </section>
      <Comment title="老师评语 · 优势" text={review.strengths} />
      <Comment title="老师评语 · 薄弱" text={review.weaknesses} />
      <Comment title="老师建议" text={review.suggestions} />
      {(report.weak_points || []).map((row) => (
        <section key={String(row.name)} className="p-gutter-sm rounded bg-warning-container/50 border border-light-outline-variant">
          <h2 className="font-label text-label-md">薄弱知识点</h2>
          <p className="font-body text-body-md">{row.name}</p>
        </section>
      ))}
      {(report.prerequisites || []).map((row) => (
        <section key={String(row.prerequisite_name) + String(row.point_name)} className="p-gutter-sm rounded bg-light-surface-container-low border border-light-outline-variant">
          <h2 className="font-label text-label-md">前置提醒</h2>
          <p className="font-body text-body-md">{row.hint || row.prerequisite_name}</p>
        </section>
      ))}
    </article>
  );
}

function Metric({ label, value }) {
  return (
    <div className="min-w-0 p-gutter-xs rounded bg-light-surface-container-low">
      <p className="font-label text-label-sm text-light-on-surface-variant">{label}</p>
      <p className="font-title text-title-md tabular-nums break-words">{value}</p>
    </div>
  );
}

function Comment({ title, text }) {
  return (
    <section className="flex flex-col gap-gutter-xs">
      <h2 className="font-label text-label-md text-light-primary">{title}</h2>
      <p className="font-body text-body-md">{text || "老师尚未保存这段评语。"}</p>
    </section>
  );
}
