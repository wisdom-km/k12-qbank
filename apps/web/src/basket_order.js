/** Reorder the chosen question ids. Issue sends this same order. */

export function moveUp(ids, id) {
  const index = (ids || []).indexOf(id);
  if (index <= 0) return (ids || []).slice();
  const next = ids.slice();
  const [item] = next.splice(index, 1);
  next.splice(index - 1, 0, item);
  return next;
}

export function moveDown(ids, id) {
  const index = (ids || []).indexOf(id);
  if (index < 0 || index >= ids.length - 1) return (ids || []).slice();
  const next = ids.slice();
  const [item] = next.splice(index, 1);
  next.splice(index + 1, 0, item);
  return next;
}

export function pinTop(ids, id) {
  const index = (ids || []).indexOf(id);
  if (index <= 0) return (ids || []).slice();
  return [id].concat(ids.filter((item) => item !== id));
}

export function orderedIssueItems(chosen) {
  return (chosen || []).map((id) => ({ question_version_id: id }));
}

export function stemPreview(row, id) {
  const stem = String((row && row.stem) || "").replace(/\s+/g, " ").trim();
  if (!stem) return String(id || "");
  return stem.length > 28 ? stem.slice(0, 28) + "…" : stem;
}
