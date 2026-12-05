import { useEffect, useState } from "react";
import { call } from "./auth.js";
import { ALL_SUBJECTS, invalidateAcademicCache } from "./academic_subjects.js";

const FIELD = "px-gutter-sm py-gutter-xs rounded bg-light-surface-container-low border border-light-outline-variant font-body text-body-md text-light-on-surface";
const PRIMARY = "px-gutter-md py-gutter-xs rounded bg-light-primary text-light-on-primary font-label text-label-md whitespace-nowrap disabled:opacity-50";
const STAGES = [
  [6, "小学"],
  [9, "初中"],
  [12, "高中"],
];

export function AcademicPanel() {
  const [loaded, setLoaded] = useState(null);
  const [enabled, setEnabled] = useState([]);
  const [maxGrade, setMaxGrade] = useState(12);
  const [springDate, setSpringDate] = useState("");
  const [fallDate, setFallDate] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    call("/api/institution/academic")
      .then((body) => {
        if (!live) return;
        applyBody(body, setLoaded, setEnabled, setMaxGrade, setSpringDate, setFallDate);
        setError("");
      })
      .catch((reason) => {
        if (live) setError(reason && reason.message ? reason.message : "学段与校历没有载入");
      });
    return () => {
      live = false;
    };
  }, []);

  function toggle(id) {
    setNotice("");
    setEnabled((current) => {
      const has = current.includes(id);
      if (has && current.length === 1) {
        setError("至少保留一个学科");
        return current;
      }
      setError("");
      const next = has ? current.filter((item) => item !== id) : current.concat(id);
      return orderSubjects(next);
    });
  }

  async function save() {
    if (!loaded || enabled.length < 1 || busy) return;
    setBusy(true);
    setNotice("");
    setError("");
    const year = loaded.year;
    const spring = springDate || loaded.spring_on || "";
    const fall = fallDate || loaded.fall_on || "";
    const overrides = {};
    Object.entries(loaded.term_overrides || {}).forEach(([key, value]) => {
      if (typeof value === "string" && value.trim()) overrides[key] = value.trim().slice(0, 10);
    });
    if (year && spring) overrides[String(year) + "-spring"] = String(spring).slice(0, 10);
    if (year && fall) overrides[String(year) + "-fall"] = String(fall).slice(0, 10);
    try {
      const body = await call("/api/admin/institution/academic", {
        method: "PUT",
        body: JSON.stringify({
          enabled_subjects: enabled,
          max_grade_code: Number(maxGrade),
          term_overrides: overrides,
        }),
      });
      invalidateAcademicCache();
      applyBody(body, setLoaded, setEnabled, setMaxGrade, setSpringDate, setFallDate);
      setNotice("学段与校历已保存");
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "保存失败");
    } finally {
      setBusy(false);
    }
  }

  const term = (loaded && loaded.term) || {};

  return (
    <section role="region" aria-label="学段与校历设置" className="flex flex-col gap-gutter-sm pt-gutter-sm border-t border-light-outline-variant">
      <span className="font-title text-title-md text-light-on-surface">学段与校历设置</span>
      {!loaded && !error ? <p className="font-body text-body-md text-light-on-surface-variant">正在读取学段与校历</p> : null}
      {loaded ? (
        <>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm font-body text-body-md text-light-on-surface">
            <div><dt className="font-label text-label-md text-light-on-surface-variant">年份</dt><dd>{loaded.year}</dd></div>
            <div><dt className="font-label text-label-md text-light-on-surface-variant">当前学期</dt><dd>{term.term_label || "—"}</dd></div>
            <div><dt className="font-label text-label-md text-light-on-surface-variant">春季默认开学</dt><dd>{loaded.spring_default || "—"}</dd></div>
            <div><dt className="font-label text-label-md text-light-on-surface-variant">秋季默认开学</dt><dd>{loaded.fall_default || "—"}</dd></div>
            <div><dt className="font-label text-label-md text-light-on-surface-variant">今年春季开学</dt><dd>{loaded.spring_on || "—"}</dd></div>
            <div><dt className="font-label text-label-md text-light-on-surface-variant">今年秋季开学</dt><dd>{loaded.fall_on || "—"}</dd></div>
          </dl>
          <fieldset className="flex flex-wrap gap-gutter-sm border-0 p-0 m-0">
            <legend className="font-label text-label-md text-light-on-surface-variant">开设学科</legend>
            {ALL_SUBJECTS.map((row) => (
              <label key={row.id} className="inline-flex items-center gap-gutter-xs font-label text-label-md text-light-on-surface">
                <input type="checkbox" aria-label={"开设学科 " + row.label} checked={enabled.includes(row.id)} onChange={() => toggle(row.id)} />
                {row.label}
              </label>
            ))}
          </fieldset>
          <fieldset className="flex flex-wrap gap-gutter-sm border-0 p-0 m-0">
            <legend className="font-label text-label-md text-light-on-surface-variant">最高学段</legend>
            {STAGES.map(([code, label]) => (
              <label key={code} className="inline-flex items-center gap-gutter-xs font-label text-label-md text-light-on-surface">
                <input type="radio" name="max-grade-code" aria-label={"最高学段 " + label} checked={Number(maxGrade) === code} onChange={() => setMaxGrade(code)} />
                {label}
              </label>
            ))}
          </fieldset>
          <div className="flex flex-wrap items-end gap-gutter-sm">
            <label className="font-label text-label-md text-light-on-surface">
              春季开学日期
              <input type="date" aria-label="春季开学日期" className={FIELD} value={springDate} onChange={(event) => setSpringDate(event.target.value)} />
            </label>
            <label className="font-label text-label-md text-light-on-surface">
              秋季开学日期
              <input type="date" aria-label="秋季开学日期" className={FIELD} value={fallDate} onChange={(event) => setFallDate(event.target.value)} />
            </label>
            <button type="button" className={PRIMARY} disabled={busy || enabled.length < 1} onClick={save}>保存学段与校历</button>
          </div>
        </>
      ) : null}
      {notice ? <p className="font-body text-body-md text-success" role="status">{notice}</p> : null}
      {error ? <p className="font-body text-body-md text-light-error" role="status">{error}</p> : null}
    </section>
  );
}

function applyBody(body, setLoaded, setEnabled, setMaxGrade, setSpringDate, setFallDate) {
  const next = body && typeof body === "object" ? body : {};
  setLoaded(next);
  setEnabled(orderSubjects(readIds(next)));
  const code = Number(next.max_grade_code);
  setMaxGrade(code === 6 || code === 9 || code === 12 ? code : 12);
  setSpringDate(next.spring_on || "");
  setFallDate(next.fall_on || "");
}

function readIds(body) {
  const rows = Array.isArray(body.enabled_subjects) ? body.enabled_subjects : [];
  return rows.map((row) => (typeof row === "string" ? row : row && row.id)).filter(Boolean);
}

function orderSubjects(ids) {
  const known = ALL_SUBJECTS.map((row) => row.id);
  return known.filter((id) => ids.includes(id)).concat(ids.filter((id) => !known.includes(id)));
}
