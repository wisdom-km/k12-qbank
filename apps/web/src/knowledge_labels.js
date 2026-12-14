export const CARD_TYPES = [
  ["", "全部类型"],
  ["concept", "概念"],
  ["formula", "公式"],
  ["method", "方法"],
  ["confusion", "易错"],
  ["example", "例题"],
];

export const CARD_SCOPES = [
  ["", "全部作用域"],
  ["org_standard", "机构标准"],
  ["teacher_private", "个人备课"],
];

export const NODE_TYPES = [
  ["edition", "版本"],
  ["volume", "册次"],
  ["chapter", "章"],
  ["section", "节"],
  ["lesson", "课时"],
];

export const GRADE_BANDS = [
  ["primary", "小学"],
  ["junior", "初中"],
  ["senior", "高中"],
];

const STATUS_LABEL = {
  approved: "已核准",
  draft: "草稿",
  retired: "已停用",
  pending_review: "待审核",
};

export function statusLabel(status) {
  return STATUS_LABEL[status] || status || "草稿";
}

export function typeLabel(type) {
  const found = CARD_TYPES.find((row) => row[0] === type);
  return found ? found[1] : type || "";
}

export function nodeTypeLabel(type) {
  const found = NODE_TYPES.find((row) => row[0] === type);
  return found ? found[1] : type || "";
}

export function knowledgeError(error) {
  const code = error && error.code;
  if (code === "knowledge_cycle_detected") return "目录成环，已拒绝保存。请调整父级或先修，避免指向自己或形成回路。";
  if (code === "referenced") return "仍被题目、课时、卡片或下级知识点引用，不能删除。请改为停用或合并。";
  if (code === "pack_preview_changed") return "知识包或库内容已变化，旧预演已作废。请重新预演后再导入。";
  if (code === "permission_denied") return "没有权限执行这个操作。";
  if (code === "not_found") return "没有找到对应记录。";
  return (error && error.message) || "操作失败";
}

export function forest(rows, idKey, parentKey) {
  const ids = new Set(rows.map((row) => row[idKey]));
  const buckets = new Map();
  for (const row of rows) {
    const parent = row[parentKey] && ids.has(row[parentKey]) ? row[parentKey] : "";
    if (!buckets.has(parent)) buckets.set(parent, []);
    buckets.get(parent).push(row);
  }
  for (const list of buckets.values()) {
    list.sort((left, right) => {
      const order = (Number(left.sort_order) || 0) - (Number(right.sort_order) || 0);
      if (order) return order;
      const name = String(left.name || left.title || left[idKey]).localeCompare(
        String(right.name || right.title || right[idKey]),
        "zh",
      );
      if (name) return name;
      return String(left[idKey]).localeCompare(String(right[idKey]), "zh");
    });
  }
  function walk(parent) {
    return (buckets.get(parent) || []).map((row) => ({ row, children: walk(row[idKey]) }));
  }
  return walk("");
}

export function filterForest(nodes, query, labelOf) {
  const needle = String(query || "").trim().toLowerCase();
  if (!needle) return nodes;
  function keep(node) {
    const children = node.children.map(keep).filter(Boolean);
    const label = String(labelOf(node.row) || "").toLowerCase();
    if (label.includes(needle) || children.length) return { row: node.row, children };
    return null;
  }
  return nodes.map(keep).filter(Boolean);
}

export const PACK_KINDS = [
  ["points", "知识点"],
  ["methods", "解题方法"],
  ["textbook_nodes", "教材目录"],
  ["cards", "知识卡片"],
  ["question_tags", "题目标签"],
];
