import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { call } from "./auth.js";
import { GRADE_BANDS, knowledgeError, statusLabel } from "./knowledge_labels.js";
import { btnDangerOutline, btnOutline, btnPrimary, card, field } from "./ui_tone.js";

const EMPTY_IMPACT = {
  question_count: 0,
  textbook_lesson_count: 0,
  card_count: 0,
  child_point_count: 0,
  dependent_point_count: 0,
};

export function PointPanel({ point, points, subjectId, admin, onChanged }) {
  const [name, setName] = useState(point.name || "");
  const [chapter, setChapter] = useState(point.chapter_name || "");
  const [grade, setGrade] = useState(point.grade_band || "junior");
  const [parentId, setParentId] = useState(point.parent_id || "");
  const [priors, setPriors] = useState(point.prerequisite_ids || []);
  const [impact, setImpact] = useState(EMPTY_IMPACT);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [armed, setArmed] = useState(false);
  const [target, setTarget] = useState("");

  useEffect(() => {
    setName(point.name || "");
    setChapter(point.chapter_name || "");
    setGrade(point.grade_band || "junior");
    setParentId(point.parent_id || "");
    setPriors(point.prerequisite_ids || []);
    setError("");
    setNotice("");
    setArmed(false);
    setTarget("");
    let live = true;
    call("/api/knowledge/points/" + encodeURIComponent(point.point_id) + "/impact")
      .then((body) => {
        if (live) setImpact(body || EMPTY_IMPACT);
      })
      .catch((reason) => {
        if (live) setError(knowledgeError(reason));
      });
    return () => {
      live = false;
    };
  }, [point]);

  async function save(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    try {
      await call("/api/knowledge/points/" + encodeURIComponent(point.point_id), {
        method: "PUT",
        body: JSON.stringify({
          point_id: point.point_id,
          subject_id: subjectId,
          name,
          grade_band: grade,
          parent_id: parentId,
          prerequisite_ids: priors,
          chapter_name: chapter,
        }),
      });
      setNotice("已保存知识点");
      onChanged();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  async function retire() {
    setError("");
    try {
      await call("/api/knowledge/points/" + encodeURIComponent(point.point_id) + "/retire", { method: "POST", body: "{}" });
      setNotice("已停用知识点");
      onChanged();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  async function merge() {
    if (!armed) {
      setArmed(true);
      return;
    }
    setError("");
    try {
      await call("/api/knowledge/points/" + encodeURIComponent(point.point_id) + "/merge", {
        method: "POST",
        body: JSON.stringify({ target_point_id: target }),
      });
      setNotice("已合并知识点");
      setArmed(false);
      onChanged();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  async function remove() {
    setError("");
    try {
      await call("/api/knowledge/points/" + encodeURIComponent(point.point_id), { method: "DELETE" });
      setNotice("已删除知识点");
      onChanged();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  const others = points.filter((row) => row.point_id !== point.point_id);

  return (
    <section className={card}>
      <div className="flex flex-wrap items-start justify-between gap-gutter-sm">
        <div className="min-w-0">
          <h2 className="font-headline text-headline-md m-0">{point.name}</h2>
          <p className="font-label text-label-md text-light-on-surface-variant m-0">
            {statusLabel(point.status)} · 版本 {point.current_version || 1}
            {point.chapter_name ? " · " + point.chapter_name : ""}
          </p>
          {point.parent_id ? <p className="font-body text-body-md m-0">父级 {point.parent_id}</p> : <p className="font-body text-body-md m-0">根知识点</p>}
          {point.prerequisite_ids && point.prerequisite_ids.length ? (
            <p className="font-body text-body-md m-0">先修 {point.prerequisite_ids.join("、")}</p>
          ) : null}
          {point.merged_into_id ? <p className="font-body text-body-md m-0">合并去向 {point.merged_into_id}</p> : null}
        </div>
        <Link className={btnOutline} to={"/?point_id=" + encodeURIComponent(point.point_id)}>去题库查看关联题</Link>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-gutter-sm">
        <Impact label="关联题目数" value={impact.question_count} />
        <Impact label="教材课时数" value={impact.textbook_lesson_count} />
        <Impact label="知识卡片数" value={impact.card_count} />
        <Impact label="子知识点数" value={impact.child_point_count} />
        <Impact label="后继先修依赖数" value={impact.dependent_point_count} />
      </div>
      {admin ? (
        <form className="flex flex-col gap-gutter-sm" onSubmit={save}>
          <label className="font-label text-label-md">名称
            <input className={field} name="point-name" value={name} onChange={(event) => setName(event.target.value)} />
          </label>
          <label className="font-label text-label-md">章节
            <input className={field} name="point-chapter" value={chapter} onChange={(event) => setChapter(event.target.value)} />
          </label>
          <label className="font-label text-label-md">学段
            <select className={field} name="point-grade" value={grade} onChange={(event) => setGrade(event.target.value)}>
              {GRADE_BANDS.map((row) => <option key={row[0]} value={row[0]}>{row[1]}</option>)}
            </select>
          </label>
          <label className="font-label text-label-md">父级
            <select className={field} name="point-parent" value={parentId} onChange={(event) => setParentId(event.target.value)}>
              <option value="">无</option>
              {points.map((row) => <option key={row.point_id} value={row.point_id}>{row.name}</option>)}
            </select>
          </label>
          <label className="font-label text-label-md">先修
            <select
              className={field}
              name="point-priors"
              multiple
              value={priors}
              onChange={(event) => setPriors([...event.target.selectedOptions].map((option) => option.value))}
            >
              {others.map((row) => <option key={row.point_id} value={row.point_id}>{row.name}</option>)}
            </select>
          </label>
          <div className="flex flex-wrap gap-gutter-sm">
            <button type="submit" className={btnPrimary}>保存知识点</button>
            <button type="button" className={btnOutline} onClick={retire}>停用知识点</button>
            <button type="button" className={btnDangerOutline} onClick={remove}>删除知识点</button>
          </div>
          <div className="flex flex-wrap items-end gap-gutter-sm">
            <label className="font-label text-label-md min-w-0 flex-1">合并目标
              <select className={field} name="merge-target" value={target} onChange={(event) => { setTarget(event.target.value); setArmed(false); }}>
                <option value="">选择同学科知识点</option>
                {others.map((row) => <option key={row.point_id} value={row.point_id}>{row.name}</option>)}
              </select>
            </label>
            <button type="button" className={btnOutline} disabled={!target} onClick={merge}>{armed ? "确认合并" : "准备合并"}</button>
          </div>
          {armed ? <p className="font-body text-body-md m-0">再次确认后才会合并。当前知识点将停用，并指向所选目标。影响透视已显示在上方。</p> : null}
        </form>
      ) : null}
      {notice ? <p className="font-body text-body-md m-0" role="status">{notice}</p> : null}
      {error ? <p className="font-body text-body-md text-light-error m-0" role="alert">{error}</p> : null}
    </section>
  );
}

function Impact({ label, value }) {
  return (
    <p className="m-0 font-label text-label-md">
      <span className="block text-light-on-surface-variant">{label}</span>
      <span className="font-headline text-headline-md tabular-nums">{Number(value) || 0}</span>
    </p>
  );
}
