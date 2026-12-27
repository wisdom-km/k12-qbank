/** Rules of the batch tagging desk. No requests and no React here. */

export const PAGE = 30;

export function isComplete(row) {
  return Boolean(row && row.point_ids && row.point_ids.length && row.difficulty && row.ability_key);
}

export function labelsOf(row, draft) {
  const from = draft || row;
  return { point_ids: from.point_ids || [], difficulty: from.difficulty || "", ability_key: from.ability_key || "" };
}

export function sameLabels(left, right) {
  return left.difficulty === right.difficulty
    && left.ability_key === right.ability_key
    && left.point_ids.length === right.point_ids.length
    && left.point_ids.every((id, index) => id === right.point_ids[index]);
}

/** A suggestion only fills blanks. What a teacher already chose stays. */
export function fillBlanks(current, suggestion) {
  return {
    point_ids: current.point_ids.length ? current.point_ids : suggestion.point_ids || [],
    difficulty: current.difficulty || suggestion.difficulty || "",
    ability_key: current.ability_key || suggestion.ability_key || "",
  };
}

export function addPoint(current, pointId, limit) {
  if (!pointId || current.point_ids.includes(pointId) || current.point_ids.length >= limit) return current;
  return { ...current, point_ids: current.point_ids.concat(pointId) };
}

export function visibleRows(items, { onlyOpen, query, lesson }) {
  const needle = (query || "").trim();
  return (items || []).filter((row) => {
    if (onlyOpen && isComplete(row)) return false;
    if (lesson && lessonName(row) !== lesson) return false;
    return !needle || ((row.stem || "") + " " + row.question_version_id).includes(needle);
  });
}

export function lessonName(row) {
  return row && row.lesson_title ? "课时 " + row.lesson_order + " " + row.lesson_title : "未归类";
}

export function chunks(ids, size) {
  const rows = [];
  for (let start = 0; start < ids.length; start += size) rows.push(ids.slice(start, start + size));
  return rows;
}

export function pointGroups(points) {
  const groups = new Map();
  (points || []).forEach((point) => {
    const name = point.chapter_name || "其他";
    if (!groups.has(name)) groups.set(name, []);
    groups.get(name).push(point);
  });
  return Array.from(groups, ([name, rows]) => ({ name, rows }));
}
