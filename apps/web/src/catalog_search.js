/** Catalog filter labels and the query string sent to GET /api/catalog. */

export const TYPE_OPTIONS = [
  { value: "", label: "全部题型" },
  { value: "single_choice", label: "单选" },
  { value: "multiple_choice", label: "多选" },
  { value: "fill_blank", label: "填空" },
  { value: "solution", label: "解答" },
  { value: "composite", label: "综合" },
];

export const DIFFICULTY_OPTIONS = [
  { value: "", label: "全部难度" },
  { value: "basic", label: "基础" },
  { value: "medium", label: "中等" },
  { value: "hard", label: "拔高" },
];

export const DIFFICULTY_CHOICES = [
  { value: "", label: "未标注" },
  { value: "basic", label: "基础" },
  { value: "medium", label: "中等" },
  { value: "hard", label: "拔高" },
];

const TYPE_LABEL = {
  single_choice: "单选",
  multiple_choice: "多选",
  fill_blank: "填空",
  solution: "解答",
  composite: "综合",
};

const DIFFICULTY_LABEL = {
  basic: "基础",
  medium: "中等",
  hard: "拔高",
};

export function inferQuestionType(stem) {
  const text = String(stem || "");
  if (!text.trim()) return "";
  if (text.includes("综合")) return "composite";
  if (text.includes("多选")) return "multiple_choice";
  if (text.includes("填空") || text.includes("____") || text.includes("＿")) return "fill_blank";
  if (text.includes("解答") || text.includes("证明")) return "solution";
  if (text.includes("单选") || /(?:^|\n)\s*[A-D][.、．]/.test(text)) return "single_choice";
  return "";
}

export function typeLabel(row) {
  const stored = String((row && (row.type || row.question_type)) || "").trim();
  if (TYPE_LABEL[stored]) return TYPE_LABEL[stored];
  if (stored) return stored;
  return TYPE_LABEL[inferQuestionType(row && row.stem)] || "";
}

export function difficultyLabel(value) {
  return DIFFICULTY_LABEL[String(value || "")] || "";
}

export function chapterOptions(items) {
  const found = [];
  for (const row of items || []) {
    const title = String((row && row.chapter_title) || "").trim();
    if (title && !found.includes(title)) found.push(title);
  }
  return found;
}

export function filtersActive(filters) {
  return Boolean(filters && (filters.pointId || filters.chapter || filters.questionType || filters.difficulty));
}

export function catalogQuery(filters) {
  const params = new URLSearchParams();
  if (filters.pointId) params.set("point_id", filters.pointId);
  if (filters.chapter) params.set("chapter", filters.chapter);
  if (filters.questionType) params.set("question_type", filters.questionType);
  if (filters.difficulty) params.set("difficulty", filters.difficulty);
  const text = params.toString();
  return text ? "/api/catalog?" + text : "/api/catalog";
}

export function pointChips(pointIds, points, limit = 2) {
  const ids = Array.isArray(pointIds) ? pointIds : [];
  const names = ids.map((id) => {
    const found = (points || []).find((row) => row && row.point_id === id);
    return found && found.name ? found.name : String(id);
  });
  return { shown: names.slice(0, limit), extra: Math.max(0, names.length - limit) };
}
