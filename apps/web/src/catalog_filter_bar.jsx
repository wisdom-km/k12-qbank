import { Icon } from "./icons.jsx";
import { DIFFICULTY_OPTIONS, TYPE_OPTIONS, difficultyLabel, pointChips, typeLabel } from "./catalog_search.js";
import { btnOutline, field } from "./ui_tone.js";

export function CatalogFilterBar({
  points,
  chapters,
  pointId,
  chapter,
  questionType,
  difficulty,
  onPoint,
  onChapter,
  onType,
  onDifficulty,
  onReset,
}) {
  const active = Boolean(pointId || chapter || questionType || difficulty);
  return (
    <div className="flex flex-col gap-gutter-xs min-w-0 max-w-full">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-gutter-xs min-w-0">
        <label className="min-w-0">
          <span className="sr-only">知识点</span>
          <select className={field} name="catalog-point" aria-label="知识点" value={pointId} onChange={(event) => onPoint(event.target.value)}>
            <option value="">全部知识点</option>
            {(points || []).map((point) => (
              <option key={point.point_id} value={point.point_id}>{point.name}</option>
            ))}
          </select>
        </label>
        <label className="min-w-0">
          <span className="sr-only">章节</span>
          <select className={field} name="catalog-chapter" aria-label="章节" value={chapter} onChange={(event) => onChapter(event.target.value)}>
            <option value="">全部章节</option>
            {(chapters || []).map((title) => (
              <option key={title} value={title}>{title}</option>
            ))}
          </select>
        </label>
        <label className="min-w-0">
          <span className="sr-only">题型</span>
          <select className={field} name="catalog-type" aria-label="题型" value={questionType} onChange={(event) => onType(event.target.value)}>
            {TYPE_OPTIONS.map((option) => (
              <option key={option.label} value={option.value}>{option.label}</option>
            ))}
          </select>
        </label>
        <label className="min-w-0">
          <span className="sr-only">难度</span>
          <select className={field} name="catalog-difficulty" aria-label="难度" value={difficulty} onChange={(event) => onDifficulty(event.target.value)}>
            {DIFFICULTY_OPTIONS.map((option) => (
              <option key={option.label} value={option.value}>{option.label}</option>
            ))}
          </select>
        </label>
      </div>
      {active ? (
        <div className="flex flex-wrap items-center gap-gutter-sm min-w-0">
          {pointId ? <p className="font-label text-label-sm text-light-on-surface-variant m-0">按知识点检索仅展示已标该知识点的已核准题目</p> : null}
          <button type="button" className={btnOutline} onClick={onReset}>重置筛选</button>
        </div>
      ) : null}
    </div>
  );
}

export function QuestionMarks({ row, points }) {
  const kind = typeLabel(row);
  const level = difficultyLabel(row && row.difficulty);
  const tags = pointChips(row && row.point_ids, points);
  if (!kind && !level && tags.shown.length === 0) return null;
  return (
    <span className="inline-flex flex-wrap items-center gap-1 min-w-0">
      {kind ? <span className="font-label text-label-sm text-light-on-surface-variant">{kind}</span> : null}
      {level ? <span className="px-gutter-xs py-0.5 rounded-full bg-light-secondary-container font-label text-label-sm">{level}</span> : null}
      {tags.shown.map((name) => (
        <span key={name} className="inline-flex items-center px-gutter-xs py-0.5 rounded-full bg-light-surface-container font-label text-label-sm">
          <Icon name="tag" />{name}
        </span>
      ))}
      {tags.extra > 0 ? <span className="font-label text-label-sm text-light-on-surface-variant">+{tags.extra}</span> : null}
    </span>
  );
}
