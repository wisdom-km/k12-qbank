export const ACTION_LABELS = {
  login: "登录",
  logout: "退出登录",
  admin_read_committed: "查看审计",
  ai_connection_tested: "测试 AI 连通",
  ai_slot_updated: "更新 AI 槽位",
  ai_slot_tested: "测试 AI 槽位",
  ai_slot_read: "查看 AI 槽位",
  create_student: "创建学生",
  update_student: "修改学生",
  archive_student: "归档学生",
  issue_student_account: "发放学生账号",
  reset_student_password: "重置学生密码",
  set_student_account_status: "停用或恢复学生账号",
  papers_reassigned: "移交没批完的卷",
  question_published: "发布题目",
  question_revised: "修订题目",
  question_tagged: "标注题目",
  grant_teacher: "授权老师",
  revoke_grant: "撤销授权",
  create_teacher: "创建老师",
  reset_teacher_password: "重置密码",
  change_own_password: "修改密码",
  session_revoked: "吊销会话",
  disable_user: "停用",
  enable_user: "启用",
  bootstrap_admin: "初始化管理员",
  publication_published: "发布",
  publication_retired: "撤回发布",
  publication_asset_attached: "挂上资源",
  publication_asset_removed: "卸下资源",
  follow_up_paper_issued: "再出一份练习",
  paper_deleted: "删除空卷",
  teacher_decision_saved: "保存老师结论",
  branding_updated: "更新机构品牌",
  branding_logo_updated: "更新机构 Logo",
  branding_logo_cleared: "清除机构 Logo",
};

export const SUBJECTS = [
  ["math", "数学"],
  ["chinese", "语文"],
  ["english", "英语"],
  ["physics", "物理"],
  ["chemistry", "化学"],
  ["biology", "生物"],
  ["geography", "地理"],
];

export function actionLabel(code) {
  return ACTION_LABELS[code] || "其他操作";
}

export function studentOption(row) {
  const gradeClass = [row.grade, row.class_name].filter((part) => String(part || "").trim()).join("/");
  return [row.external_id, row.name, gradeClass].filter((part) => String(part || "").trim()).join(" · ");
}
