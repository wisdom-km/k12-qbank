/** Same-tab compose draft. The key is the signed-in account. Logout clears every draft. */

const PREFIX = "k12.compose.draft.";
const OWNER = PREFIX + "owner";

export function draftStorageKey(userId) {
  return PREFIX + "user." + String(userId || "");
}

export function readComposeDraft(storage, userId) {
  if (!storage || !userId) return null;
  const raw = storage.getItem(draftStorageKey(userId));
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return null;
    return {
      chosen: stringList(parsed.chosen),
      selectedStudentIds: stringList(parsed.selectedStudentIds),
      paperTitle: typeof parsed.paperTitle === "string" ? parsed.paperTitle : "",
      templateId: typeof parsed.templateId === "string" ? parsed.templateId : "",
    };
  } catch (reason) {
    void reason;
    return null;
  }
}

export function saveComposeDraft(storage, userId, draft) {
  if (!storage || !userId) return;
  storage.setItem(OWNER, String(userId));
  storage.setItem(
    draftStorageKey(userId),
    JSON.stringify({
      chosen: stringList(draft && draft.chosen),
      selectedStudentIds: stringList(draft && draft.selectedStudentIds),
      paperTitle: draft && typeof draft.paperTitle === "string" ? draft.paperTitle : "",
      templateId: draft && typeof draft.templateId === "string" ? draft.templateId : "",
    }),
  );
}

export function clearComposeDraft(storage, userId) {
  if (!storage || !userId) return;
  storage.removeItem(draftStorageKey(userId));
  if (storage.getItem(OWNER) === String(userId)) storage.removeItem(OWNER);
}

export function clearComposeDrafts(storage) {
  if (!storage) return;
  const keys = [];
  for (let index = 0; index < storage.length; index += 1) {
    const key = storage.key(index);
    if (key && key.startsWith(PREFIX)) keys.push(key);
  }
  for (const key of keys) storage.removeItem(key);
}

export function adoptDraftOwner(storage, userId) {
  if (!storage || !userId) return;
  const owner = storage.getItem(OWNER);
  if (owner && owner !== String(userId)) clearComposeDrafts(storage);
  storage.setItem(OWNER, String(userId));
}

export function hasComposeDraft(storage) {
  if (!storage) return false;
  for (let index = 0; index < storage.length; index += 1) {
    const key = storage.key(index);
    if (key && key.startsWith(PREFIX + "user.")) return true;
  }
  return false;
}

export function questionStillIssuable(row) {
  return Boolean(row && row.question_approved && row.answer_approved && !row.retired && row.question_version_id);
}

export function visibleDraftStudents(session, rows) {
  const ids = session && Array.isArray(session.student_ids) ? session.student_ids : [];
  return ids.filter((id) => {
    const row = (rows || []).find((item) => item && item.student_id === id);
    if (!row) return true;
    return row.status !== "archived";
  });
}

export function filterComposeDraft(stored, items, visibleStudentIds) {
  const allowed = new Set((items || []).filter(questionStillIssuable).map((row) => String(row.question_version_id)));
  const students = new Set((visibleStudentIds || []).map((id) => String(id)));
  const chosen = [];
  let droppedQuestions = 0;
  for (const id of (stored && stored.chosen) || []) {
    if (allowed.has(String(id))) chosen.push(String(id));
    else droppedQuestions += 1;
  }
  const selectedStudentIds = [];
  let droppedStudents = 0;
  for (const id of (stored && stored.selectedStudentIds) || []) {
    if (students.has(String(id))) selectedStudentIds.push(String(id));
    else droppedStudents += 1;
  }
  const parts = [];
  if (droppedQuestions) parts.push("已去掉 " + droppedQuestions + " 道停用、未核准或当前目录中没有的题目");
  if (droppedStudents) parts.push("已去掉 " + droppedStudents + " 名不在当前可见名单里的学生");
  return {
    chosen,
    selectedStudentIds,
    paperTitle: stored && stored.paperTitle ? stored.paperTitle : "",
    templateId: stored && stored.templateId ? stored.templateId : "",
    note: parts.length ? parts.join("，") + "。" : "",
  };
}

function stringList(value) {
  if (!Array.isArray(value)) return [];
  return value.map((item) => String(item || "")).filter(Boolean);
}
