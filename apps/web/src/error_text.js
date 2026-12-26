/** Server codes in the teacher's words. A Chinese message from the server always wins. */

const TEXT = {
  unauthenticated: "登录已失效，请重新登录",
  invalid_credentials: "账号或密码不正确",
  current_password_wrong: "当前密码不正确，请重新输入",
  permission_denied: "没有权限做这件事",
  unauthorized: "没有这名学生或这个学科的授权",
  csrf: "页面停留太久，请刷新后再试",
  password_change_required: "请先修改初始密码",
  account_locked: "登录失败次数过多，账号已临时锁定，请稍后再试",
  ip_throttled: "登录尝试过于频繁，请稍后再试",
  weak_password: "密码太简单，请加长",
  username_taken: "这个账号名已被使用",
  external_id_taken: "这个学号已被使用",
  already_granted: "已经授权过了",
  not_granted: "还没有这项授权",
  last_admin: "至少要保留一名管理员",
  validation_failed: "填写的内容不符合要求，请检查后再试",
  bad_order: "题目顺序有误，请刷新后再试",
  not_found: "没有找到对应的内容，可能已被删除",
  snapshot_not_found: "没有找到这道题的核准版本",
  paper_not_found: "没有找到这份纸卷",
  file_missing: "文件不在了，请重新生成或上传",
  conflict: "内容已被更新，请刷新后再试",
  payload_too_large: "文件太大，请压缩后再上传",
  too_large: "照片太大，请降低清晰度后再上传",
  not_image: "只能上传 JPG 或 PNG 照片",
  page_out_of_range: "这份卷没有这一页",
  qr_mismatch: "二维码和所选纸卷不一致",
  page_already_received: "这一页已经收过照片",
  intake_ownership_conflict: "这张照片已归属其他试卷或页面，请核对归属",
  intake_photo_required: "还没有收到这一页的作答照片",
  file_purpose_conflict: "这张照片已用于其他用途",
  paper_in_use: "已收卷或已有批改记录的卷不能删除",
  ai_run_in_progress: "正在识别，请稍候",
  ai_daily_limit: "今天的 AI 识别次数已用完，可以先手评",
  model_output_invalid: "AI 返回的内容不可用，请重试或手评",
  text_slot_unconfigured: "还没有配置 AI 文本服务，请联系管理员",
  config_key_missing: "服务器还没有配置加密密钥，请联系管理员",
  not_approved: "题目或答案还没有核准，不能出卷",
  question_not_approved: "题目还没有核准，不能出卷",
  answer_not_approved: "答案还没有核准，不能出卷",
  no_active_publication: "题目还没有发布，不能出卷",
  retired: "题目已经停用",
  formula_unsupported: "有公式暂不支持排版",
  formula_unstructured: "有公式还没有拆开，请先整理题干",
  formula_too_wide: "有公式比一行宽，请先调整",
  item_too_long: "有题目放不进一页",
  pdf_font_missing: "服务器缺少中文字体，暂时不能生成 PDF",
  layout_invalid: "版式参数有误，请检查版式模板",
  subject_mismatch: "题目不属于这个学科",
  not_printable: "这份卷还不能打印或发放",
  cannot_adopt_unsure: "不确定的建议不能采用，请手评",
  suggestion_stale: "照片已经换过，请重新识别或手评",
  suggestion_required: "当前没有 AI 建议，请手评",
  decision_conflict: "这份结论已经更新，请刷新后再改",
  evidence_changed: "原图已更换，请刷新后再复核",
  mistake_changed: "这道错题刚刚有新的变化，请刷新后再保存",
  batch_intent_conflict: "这次批量操作已经提交过，请刷新后查看结果",
  no_retry_items: "暂无可再练的已确认错题",
  invalid_verdict: "请选择对、错、部分对或空白",
  note_too_long: "文字太长，请精简",
  share_unavailable: "这个分享链接已失效",
  share_locked: "访问码输错次数过多，请稍后再试",
  passcode_rejected: "访问码不正确",
  referenced: "正在被使用，不能删除",
  store_failed: "服务器保存失败，请稍后再试",
  network: "无法连接到服务，请检查网络或本地证书后重试",
};

const CHINESE = /[\u4e00-\u9fff]/;

export function errorText(code, message, status = 0) {
  const raw = String(message || "").trim();
  if (CHINESE.test(raw)) return raw;
  if (TEXT[code]) return TEXT[code];
  if (status >= 500) return "服务器暂时出错，请稍后再试";
  return "操作没有完成，请刷新后再试";
}

export function reasonText(reason, fallback = "操作没有完成，请刷新后再试") {
  if (!reason) return fallback;
  if (!reason.code && !CHINESE.test(String(reason.message || ""))) return fallback;
  return errorText(reason.code, reason.message, reason.status);
}
