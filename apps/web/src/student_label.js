/** Teacher-facing student text. Paper PDFs and outbound AI stay nameless. */

export function studentLabel(studentId, rows, printed) {
  const row = (rows || []).find((item) => item && item.student_id === studentId);
  const external = String(printed || (row && row.external_id) || "").trim();
  const name = String((row && row.name) || "").trim();
  const number = external || String(studentId || "");
  if (name) return number + " · " + name;
  if (external) return external;
  return String(studentId || "");
}

export function namedNumber(studentId, rows) {
  const row = (rows || []).find((item) => item && item.student_id === studentId);
  if (!row) return "";
  const external = String(row.external_id || "").trim();
  const name = String(row.name || "").trim();
  if (external && name) return external + " · " + name;
  if (external) return external;
  if (name) return name;
  return "";
}

export function filterItems(items, query, status, type) {
  const needle = String(query || "").trim();
  return (items || []).filter((row) => {
    const ready = Boolean(row.question_approved && row.answer_approved && !row.retired);
    if (status === "ready" && !ready) return false;
    if (status === "pending" && ready) return false;
    const kind = String(row.type || row.question_type || "");
    if (type && kind !== type) return false;
    if (!needle) return true;
    return String(row.stem || "").includes(needle) || String(row.question_version_id || "").includes(needle);
  });
}

export function questionTypes(items) {
  const found = [];
  for (const row of items || []) {
    const kind = String((row && (row.type || row.question_type)) || "").trim();
    if (kind && !found.includes(kind)) found.push(kind);
  }
  return found;
}
