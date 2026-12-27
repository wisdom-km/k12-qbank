/** Student page helpers. Tabs may call only /api/student. */

import { call } from "./auth.js";

export const STUDENT_SUBJECTS = [
  ["math", "数学"],
  ["chinese", "语文"],
  ["english", "英语"],
  ["physics", "物理"],
  ["chemistry", "化学"],
  ["biology", "生物"],
  ["geography", "地理"],
];

export const STUDENT_ENTRIES = [
  ["today", "今天", "home"],
  ["mistakes", "错题", "alert"],
  ["knowledge", "知识", "book"],
  ["growth", "成长", "report"],
];

export function studentCall(path, options) {
  const clean = String(path || "");
  if (clean !== "/api/student" && !clean.startsWith("/api/student/")) {
    return Promise.reject(Object.assign(new Error("学生页只读学生接口"), { code: "refused" }));
  }
  return call(clean, options);
}

export function subjectQuery(subjectId, path) {
  return path + "?subject_id=" + encodeURIComponent(subjectId);
}
