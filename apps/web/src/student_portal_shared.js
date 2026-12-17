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
  ["today", "今日学习"],
  ["knowledge", "知识学习"],
  ["practice", "我的练习"],
  ["mistakes", "我的错题"],
  ["growth", "我的成长"],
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
