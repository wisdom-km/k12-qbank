/** Rules of starting a lesson from its content. No requests and no React here. */

/** The course value of a lesson taught without a class. */
export const SOLO = "solo";
export const ALL_POINTS = "points";
const STEP_LIMIT = 30;

/** One entry per textbook volume, so two editions of the same grade stay apart. */
export function booksOf(nodes) {
  const books = new Map();
  (nodes || []).forEach((node) => {
    if (!node.point_ids.length) return;
    const key = JSON.stringify([node.edition, node.volume]);
    if (!books.has(key)) books.set(key, [node.edition, node.volume].filter(Boolean).join(" ") || "未命名教材");
  });
  return Array.from(books, ([key, label]) => ({ key, label }));
}

/** Chapters with their lessons. Without a textbook, the points themselves are grouped by chapter name. */
export function chaptersOf(content, source, query) {
  const points = new Map((content.points || []).map((row) => [row.point_id, row]));
  const needle = (query || "").trim();
  const groups = new Map();
  const add = (chapter, unit) => {
    const shown = unit.points.filter((row) => row && (!needle || (row.name + chapter + unit.title).includes(needle)));
    if (!shown.length) return;
    if (!groups.has(chapter)) groups.set(chapter, []);
    groups.get(chapter).push({ ...unit, points: shown });
  };
  if (source === ALL_POINTS) {
    (content.points || []).forEach((row) => {
      const chapter = row.chapter_name || "其他";
      const units = groups.get(chapter);
      if (units && units.length) {
        if (!needle || (row.name + chapter).includes(needle)) units[0].points.push(row);
      } else add(chapter, { id: "chapter-" + chapter, title: "", points: [row] });
    });
  } else {
    const nodes = new Map((content.nodes || []).map((node) => [node.node_id, node]));
    (content.nodes || []).forEach((node) => {
      if (JSON.stringify([node.edition, node.volume]) !== source || !node.point_ids.length) return;
      const path = pathOf(node, nodes);
      const at = path.findIndex((item) => item.node_type === "chapter");
      const chapter = at >= 0 ? path[at] : path[0];
      const rest = path.slice(path.indexOf(chapter) + 1).map((item) => item.title);
      add(chapter.title, { id: node.node_id, title: rest.join(" · "), points: node.point_ids.map((id) => points.get(id)) });
    });
  }
  return Array.from(groups, ([title, units]) => ({ title, units }));
}

function pathOf(node, nodes) {
  const path = [];
  const seen = new Set();
  for (let at = node; at && !seen.has(at.node_id); at = nodes.get(at.parent_id)) {
    seen.add(at.node_id);
    path.unshift(at);
  }
  return path;
}

export function togglePoints(picked, ids, limit) {
  if (ids.every((id) => picked.includes(id))) return picked.filter((id) => !ids.includes(id));
  return Array.from(new Set(picked.concat(ids))).slice(0, limit);
}

/** "course:x" and "student:x" are the select values. Empty means the lesson is for nobody in particular. */
export function audienceBody(value) {
  const [kind, ...rest] = (value || "").split(":");
  const id = rest.join(":");
  if (kind === "course") return { course_id: id, student_ids: [] };
  if (kind === "student") return { course_id: "", student_ids: [id] };
  return { course_id: "", student_ids: [] };
}

/**
 * After the teacher has edited the steps, a new pick only adds its own steps.
 * What was removed or reordered by hand stays that way.
 */
export function mergeSteps(current, drafted, { edited, before, after }) {
  if (!edited) return drafted;
  const kept = current.filter((step) => !step.point_id || after.includes(step.point_id));
  const taken = new Set(kept.map(stepKey));
  const fresh = drafted.filter((step) => !before.includes(step.point_id) && !taken.has(stepKey(step)));
  return kept.concat(fresh).slice(0, STEP_LIMIT);
}

export function stepKey(step) {
  return step.key || [step.step_type, step.card_id || step.question_version_id || step.widget || step.point_id].join(":");
}

export function moveStep(steps, index, by) {
  const next = steps.slice();
  const [taken] = next.splice(index, 1);
  next.splice(index + by, 0, taken);
  return next;
}

export function stepsBody(steps) {
  return steps.map((step) => ({
    step_type: step.step_type,
    title: (step.title || "").trim() || "讲解",
    card_id: step.card_id || "",
    question_version_id: step.question_version_id || "",
    widget: step.widget || "",
    public_body: step.public_body || "",
  }));
}

export function isFull(steps) {
  return steps.length >= STEP_LIMIT;
}

export function lackText(row) {
  const names = row.lacks.map((item) => (item === "card" ? "知识卡" : "例题"));
  return "「" + row.name + "」还没有" + names.join("和");
}
