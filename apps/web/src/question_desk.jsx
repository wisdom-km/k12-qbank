import { useEffect, useState } from "react";
import { call } from "./auth.js";
import { DIFFICULTY_CHOICES, difficultyLabel } from "./catalog_search.js";
import { Icon } from "./icons.jsx";
import { formatMathText } from "./math_text.js";
import { btnOutline, btnPrimary, btnText, btnTextDanger, field } from "./ui_tone.js";

export function QuestionDesk({ item, onPublish, onChanged, onPointCreated }) {
  const [detail, setDetail] = useState(item);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(null);
  const [points, setPoints] = useState([]);
  const [picked, setPicked] = useState([]);
  const [confirming, setConfirming] = useState("");
  const [sourceOpen, setSourceOpen] = useState(false);
  const [error, setError] = useState("");
  const [creatingPoint, setCreatingPoint] = useState(false);
  const [pointName, setPointName] = useState("");
  const [pointChapter, setPointChapter] = useState("");

  useEffect(() => {
    setDetail(item || null);
    setEditing(false);
    setConfirming("");
    if (!item || !item.question_version_id) return undefined;
    let live = true;
    call("/api/catalog/" + item.question_version_id)
      .then((body) => {
        if (!live || !body) return;
        setDetail(body);
        setPicked(Array.isArray(body.point_ids) ? body.point_ids : []);
      })
      .catch(() => {
        if (live) setDetail(item);
      });
    call("/api/knowledge/points?subject_id=" + encodeURIComponent(item.subject_id || ""))
      .then((body) => {
        if (live) setPoints((body && body.points) || []);
      })
      .catch(() => {
        if (live) setPoints([]);
      });
    return () => {
      live = false;
    };
  }, [item]);

  if (!detail) {
    return <p className="font-body text-body-md text-light-on-surface-variant">点一道待核验的题，在这里看完整题干和答案。</p>;
  }

  const stem = editing && draft ? draft.stem : detail.stem || "";
  const answer = editing && draft ? draft.answer : detail.answer_text || "";
  const options = editing && draft ? draft.options : detail.options || [];
  const lesson = detail.lesson && detail.lesson.lesson_title ? detail.lesson.lesson_title : "";
  const image = detail.source_image_url || "";
  const ability = (detail.abilities || []).find((option) => option.key === detail.ability_key);

  function beginEdit() {
    const lines = Array.isArray(detail.options) && detail.options.length
      ? detail.options.map((line) => String(line).replace(/^[A-Z]\.\s*/, ""))
      : [""];
    setDraft({
      stem: detail.stem || "",
      answer: detail.answer_text || "",
      options: lines,
      difficulty: detail.difficulty || "",
      ability: detail.ability_key || "",
    });
    setPicked(Array.isArray(detail.point_ids) ? detail.point_ids : []);
    setEditing(true);
    setError("");
  }

  async function save() {
    setError("");
    const next = await call("/api/catalog/" + detail.question_version_id + "/revise", {
      method: "PUT",
      body: JSON.stringify({
        stem: draft.stem,
        answer_text: draft.answer,
        options: draft.options.map((line) => line.trim()).filter(Boolean),
        point_ids: picked,
        difficulty: draft.difficulty || "",
        ability_key: draft.ability || "",
      }),
    });
    setDetail(next);
    setEditing(false);
    if (onChanged) onChanged(next, detail.question_version_id);
  }

  async function createPoint() {
    const name = pointName.trim();
    if (!name) {
      setError("请填写知识点名称");
      return;
    }
    const saved = await call("/api/knowledge/points", {
      method: "POST",
      body: JSON.stringify({
        point_id: "kp-" + Date.now().toString(36),
        subject_id: detail.subject_id || "",
        name,
        chapter_name: pointChapter.trim(),
      }),
    });
    setPoints((rows) => rows.concat(saved));
    setPicked((ids) => (ids.includes(saved.point_id) ? ids : ids.concat(saved.point_id)));
    if (onPointCreated) onPointCreated(saved);
    setPointName("");
    setPointChapter("");
    setCreatingPoint(false);
  }

  async function flip(action) {
    setError("");
    const path = "/api/catalog/" + detail.question_version_id + "/" + action;
    const next = await call(path, { method: "POST", body: "{}" });
    setDetail(next);
    setConfirming("");
    if (onChanged) onChanged(next, detail.question_version_id);
  }

  function togglePoint(pointId) {
    setPicked((current) => (current.includes(pointId) ? current.filter((id) => id !== pointId) : current.concat(pointId)));
  }

  return (
    <article className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-sm">
      <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
        <h2 className="font-title text-title-md">原题核验</h2>
        <div className="flex flex-wrap gap-gutter-xs">
          <button type="button" className={btnText} onClick={beginEdit}><Icon name="edit" />编辑题目</button>
          {detail.retired ? (
            <button type="button" className={btnText} onClick={() => setConfirming("restore")}><Icon name="restore" />恢复启用</button>
          ) : (
            <button type="button" className={btnTextDanger} onClick={() => setConfirming("retire")}><Icon name="archive" />停用此题</button>
          )}
        </div>
      </div>
      {error ? <p className="font-body text-body-md text-light-error" role="alert">{error}</p> : null}
      {editing && draft ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-gutter-sm">
          <div className="flex flex-col gap-gutter-xs">
            <label className="font-label text-label-md">题干<textarea className={field} name="revise-stem" rows={4} value={draft.stem} onChange={(event) => setDraft({ ...draft, stem: event.target.value })} /></label>
            <label className="font-label text-label-md">选项（每行一项）<textarea className={field} name="revise-options" rows={3} value={draft.options.join("\n")} onChange={(event) => setDraft({ ...draft, options: event.target.value.split("\n") })} /></label>
            <label className="font-label text-label-md">标准答案<textarea className={field} name="revise-answer" rows={2} value={draft.answer} onChange={(event) => setDraft({ ...draft, answer: event.target.value })} /></label>
            <label className="font-label text-label-md">题目难度
              <select className={field} name="revise-difficulty" aria-label="题目难度" value={draft.difficulty || ""} onChange={(event) => setDraft({ ...draft, difficulty: event.target.value })}>
                {DIFFICULTY_CHOICES.map((option) => (
                  <option key={option.label} value={option.value}>{option.label}</option>
                ))}
              </select>
            </label>
            {(detail.abilities || []).length ? (
              <label className="font-label text-label-md">主要能力
                <select className={field} name="revise-ability" aria-label="主要能力" value={draft.ability || ""} onChange={(event) => setDraft({ ...draft, ability: event.target.value })}>
                  <option value="">还没标</option>
                  {detail.abilities.map((option) => <option key={option.key} value={option.key}>{option.label}</option>)}
                </select>
              </label>
            ) : null}
            <div className="flex flex-wrap gap-gutter-xs">
              {points.map((point) => (
                <label key={point.point_id} className="inline-flex items-center gap-gutter-xs min-h-11 font-label text-label-sm">
                  <input type="checkbox" checked={picked.includes(point.point_id)} onChange={() => togglePoint(point.point_id)} />
                  <Icon name="tag" />{point.name}
                </label>
              ))}
            </div>
            {points.length === 0 || creatingPoint ? (
              <div className="flex flex-col gap-gutter-xs min-w-0">
                <label className="font-label text-label-md">新建知识点
                  <input className={field} name="new-point-name" aria-label="知识点名称" placeholder="名称" value={pointName} onChange={(event) => setPointName(event.target.value)} />
                </label>
                <label className="font-label text-label-md">所属章节
                  <input className={field} name="new-point-chapter" aria-label="知识点所属章节" placeholder="章节" value={pointChapter} onChange={(event) => setPointChapter(event.target.value)} />
                </label>
                <button type="button" className={btnOutline} onClick={() => createPoint().catch((reason) => setError(reason.message || "新建失败"))}>保存知识点</button>
              </div>
            ) : (
              <button type="button" className={btnOutline} onClick={() => setCreatingPoint(true)}><Icon name="plus" />新建知识点</button>
            )}
            <div className="flex flex-wrap gap-gutter-xs">
              <button type="button" className={btnPrimary} onClick={() => save().catch((reason) => setError(reason.message || "保存失败"))}>保存</button>
              <button type="button" className={btnOutline} onClick={() => setEditing(false)}>取消</button>
            </div>
          </div>
          <div className="flex flex-col gap-gutter-xs">
            <p className="font-label text-label-sm text-light-on-surface-variant">实时预览</p>
            <p className="formula font-body text-body-md">{formatMathText(draft.stem)}</p>
            <p className="formula font-body text-body-md">{formatMathText(draft.answer)}</p>
          </div>
        </div>
      ) : (
        <>
          <div>
            <p className="font-label text-label-sm text-light-on-surface-variant">题干</p>
            <p className="formula font-body text-body-md">{formatMathText(stem)}</p>
          </div>
          {options.length > 0 ? (
            <ul className="list-none p-0 m-0 flex flex-col gap-gutter-xs">
              {options.map((line) => <li key={line} className="formula font-body text-body-md">{formatMathText(line)}</li>)}
            </ul>
          ) : null}
          <div>
            <p className="font-label text-label-sm text-light-on-surface-variant">答案</p>
            <p className="formula font-body text-body-md">{formatMathText(answer)}</p>
          </div>
          {lesson ? <p className="font-label text-label-md text-light-on-surface-variant">课时 {lesson}</p> : null}
          {difficultyLabel(detail.difficulty) ? <p className="font-label text-label-md">难度 {difficultyLabel(detail.difficulty)}</p> : null}
          {ability ? <p className="font-label text-label-md">主要能力 {ability.label}</p> : null}
          <div className="flex flex-wrap gap-gutter-xs">
            {(detail.point_ids || []).map((pointId) => {
              const found = points.find((point) => point.point_id === pointId);
              const label = found && found.name ? found.name : pointId;
              return <span key={pointId} className="px-gutter-xs py-0.5 rounded-full bg-light-secondary-container font-label text-label-sm"><Icon name="tag" />{label}</span>;
            })}
          </div>
          {image ? (
            <div>
              <button type="button" className={btnOutline} onClick={() => setSourceOpen((open) => !open)}><Icon name="photo" />原书页图</button>
              {sourceOpen ? <img src={image} alt="原书页图" className="mt-gutter-xs max-w-full rounded border border-light-outline-variant" /> : null}
            </div>
          ) : null}
        </>
      )}
      <div className="flex flex-wrap items-center gap-gutter-sm">
        <span className={detail.question_approved ? "px-gutter-xs py-0.5 rounded-full bg-success-container text-on-success-container font-label text-label-sm" : "px-gutter-xs py-0.5 rounded-full bg-light-secondary-container font-label text-label-sm"}>题目{detail.question_approved ? "已核验" : "未核验"}</span>
        <span className={detail.answer_approved ? "px-gutter-xs py-0.5 rounded-full bg-success-container text-on-success-container font-label text-label-sm" : "px-gutter-xs py-0.5 rounded-full bg-light-secondary-container font-label text-label-sm"}>答案{detail.answer_approved ? "已核验" : "未核验"}</span>
        <span className={detail.retired ? "px-gutter-xs py-0.5 rounded-full bg-light-secondary-container font-label text-label-sm" : "px-gutter-xs py-0.5 rounded-full bg-success-container text-on-success-container font-label text-label-sm"}>{detail.retired ? "已停用" : "未停用"}</span>
      </div>
      <button type="button" className={detail.question_approved && detail.answer_approved || detail.retired ? btnOutline : btnPrimary} onClick={onPublish} disabled={(detail.question_approved && detail.answer_approved) || detail.retired}>核准并发布</button>
      {confirming ? (
        <div className="border border-light-outline-variant rounded p-gutter-sm flex flex-col gap-gutter-xs" role="dialog" aria-label="确认停用或恢复">
          <p className="font-body text-body-md">{confirming === "retire" ? "停用后此题移出可出卷范围。已发出的历史卷保持不变。" : "恢复后此题可以再次出卷。历史卷保持不变。"}</p>
          <div className="flex gap-gutter-xs">
            <button type="button" className={btnPrimary} onClick={() => flip(confirming).catch((reason) => setError(reason.message || "操作失败"))}>确认</button>
            <button type="button" className={btnOutline} onClick={() => setConfirming("")}>取消</button>
          </div>
        </div>
      ) : null}
    </article>
  );
}
