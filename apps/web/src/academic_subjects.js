/** Enabled subjects from GET /api/institution/academic. One successful read is reused. */

import { call } from "./auth.js";

export const ALL_SUBJECTS = [
  { id: "math", label: "数学" },
  { id: "chinese", label: "语文" },
  { id: "english", label: "英语" },
  { id: "physics", label: "物理" },
  { id: "chemistry", label: "化学" },
  { id: "biology", label: "生物" },
  { id: "geography", label: "地理" },
];

export const GRADE_LABELS = {
  1: "一年级",
  2: "二年级",
  3: "三年级",
  4: "四年级",
  5: "五年级",
  6: "六年级",
  7: "七年级",
  8: "八年级",
  9: "九年级",
  10: "高一",
  11: "高二",
  12: "高三",
};

let cached = null;
let inflight = null;

export function invalidateAcademicCache() {
  cached = null;
  inflight = null;
}

export function isoToday() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return now.getFullYear() + "-" + month + "-" + day;
}

export function gradeChoices(maxGrade) {
  const cap = maxGrade === 6 || maxGrade === 9 || maxGrade === 12 ? maxGrade : 12;
  const rows = [];
  for (let code = 1; code <= cap; code += 1) {
    rows.push({ code, label: GRADE_LABELS[code] || String(code) });
  }
  return rows;
}

export function subjectIdsOf(row) {
  if (row && Array.isArray(row.subject_ids) && row.subject_ids.length) return row.subject_ids.map(String);
  if (row && row.subject_id) return [String(row.subject_id)];
  return [];
}

export function subjectLabel(id, subjects) {
  const found = (subjects || ALL_SUBJECTS).find((row) => row.id === id);
  return found ? found.label : String(id || "");
}

export function pairsFrom(body) {
  const rows = body && Array.isArray(body.enabled_subjects) ? body.enabled_subjects : [];
  const pairs = [];
  rows.forEach((row) => {
    if (typeof row === "string" && row) {
      pairs.push({ id: row, label: subjectLabel(row, ALL_SUBJECTS) });
      return;
    }
    if (row && row.id) pairs.push({ id: String(row.id), label: String(row.label || subjectLabel(row.id, ALL_SUBJECTS)) });
  });
  return pairs;
}

export function maxGradeOf(body) {
  const code = Number(body && body.max_grade_code);
  if (code === 6 || code === 9 || code === 12) return code;
  return 12;
}

export async function loadAcademic() {
  if (cached) return cached;
  if (!inflight) {
    inflight = call("/api/institution/academic")
      .then((body) => {
        cached = body && typeof body === "object" ? body : {};
        return cached;
      })
      .catch((reason) => {
        inflight = null;
        throw reason;
      });
  }
  return inflight;
}

export async function loadEnabledSubjects() {
  try {
    const body = await loadAcademic();
    const rows = pairsFrom(body);
    if (rows.length) return rows;
  } catch (reason) {
    void reason;
  }
  return ALL_SUBJECTS.map((row) => ({ ...row }));
}
