# 07　接口、权限与失败语义

左列是基线 backend/bootstrap/routes_*.py 已核路径，右列是验收要求或拟扩展合同。花括号为路径参数。不得把建议的业务字段当成当前已支持参数。动手前先检索实际请求模型、应用用例、前端调用与测试。保持旧调用方可预期，对不安全旧写入明确阻止并提示刷新，不静默放行。

| 已有入口 | 业务合同 |
| --- | --- |
| POST /api/login、GET /api/students | 会话决定主体；名册和新增学生按有效权限。学生自有数据不能从教师名册获全量后前端过滤 |
| POST /api/students、POST /api/students/import | 创建成功返回稳定对象，列表读取失败分开提示。dry_run 预演与正式写入绑定文件内容、导入选项、行计划和名册修订，变化重新预演 |
| GET /api/catalog、GET /api/catalog/books/{book_id}/lessons、GET /api/knowledge/points | 复用筛选和稳定标识，展示标注缺失。写知识点沿用现有 POST、PUT 权限 |
| POST /api/practice/papers/batch、GET /api/practice/papers | 复用学生清单，扩展每人题版顺序、模板、操作标识与意图摘要；返回批次、每人卷号、失败原因、未知和可重试范围。服务端能查原操作结果 |
| POST /api/practice/papers/print-bundle、POST /api/practice/papers/{paper_id}/follow-up | 逐卷鉴权，重印不造卷；再练另建有来源的任务，区分原题与新题 |
| PUT /api/practice/papers/{paper_id}/pages/{page_no}/intake | 现有 located_by、replace 外需明确本次作答、当前页版与替换原因；响应给归属、是否重复、受影响题及复核状态 |
| GET /api/practice/papers/{paper_id}/intake、GET /api/practice/intake/{intake_id}/image | 摘要与原图分别授权；诊断时查到卷页和当前证据，异常不显示为无数据 |
| POST /api/practice/intake/{intake_id}/ai-runs、GET /api/practice/ai-runs/{run_id} | 保持异步，失败可人工处理；重试同一任务不重复计费，变更证据重开建议 |
| GET /api/practice/papers/{paper_id}/review | 返回题序、建议与证据、教师当前修订、可选动作、待核及汇总。批量预览固定可见集合和判定依据 |
| PUT /api/practice/papers/{paper_id}/items/{order_no}/decision | DecisionBody 既有 action、verdict、corrected_transcription、comment。拟增期望修订、依赖证据、操作标识及分值，返回新修订或冲突差异 |
| POST /api/practice/papers/{paper_id}/decisions/adopt-confident | 校验教师实际看过的题、影像、run、判定、阈值和结论修订，不允许写入时重选扩大；变化整组拒绝 |
| GET /api/practice/analytics/class、GET /api/practice/students/{student_id}/history | 限定有权范围，含有效样本、覆盖和排除原因；分页有稳定顺序。返回失败不复用其他班缓存 |
| POST /api/practice/students/{student_id}/exam-scores、PUT /api/practice/students/{student_id}/report-review | 录入来源和分母、教师评价存档。保存评语、发布报告分别授权 |
| GET /api/practice/students/{student_id}/report、GET /api/practice/students/{student_id}/report.pdf | 教师动态视图与学生可读发布版区分，下载按同一证据版本再次鉴权 |
| POST /api/practice/students/{student_id}/report/shares、POST /api/public/shares/{token}/unlock、POST /api/practice/shares/{share_id}/revoke | 旧链过渡时处理范围、到期、撤销、待核和更正；不新增家长登录 |

N01（2026-12-27）补充：

- `GET /api/practice/teaching/agenda?from=&to=` 返回老师自己的课次日程，最多 31 天，超出时拒绝。
- `GET /api/practice/teaching/sessions/{id}` 多返回 `attendance`。
- 改密时旧密码输错返回 400 `current_password_wrong`，会话保留。401 只表示未登录或会话失效。改密成功后撤销该账号的其他会话，只保留当前会话。
- 批量出卷逐人保存进度。中途中断后用同一 `operation_key` 重试，已出的卷沿用，不再出一张。
- 判定已保存但错题没更新时，用同一 `operation_key` 重试会补上，且不重复计数。
- 查看照片、批改、采纳和发起识别，每次都查当前授权。撤销后返回拒绝，不因为是出卷老师而放行。
- 待批角标和 `intake_filter=to_grade` 用同一口径：收到照片且还有题没确认。

N02（2026-12-27）补充：

- `POST /api/admin/grants/handover` 可选 `move_open_papers`，默认 `true`，多返回 `papers_moved`。授权和没批完的卷同时移交，或都不移交。`POST /api/admin/grants/handover/preview` 只返回 `open_papers`，不写入。
- 判定和错题在同一个事务里保存。失败时两者都不落库，用同一请求重试即可。
- 出订正卷和验证卷可选 `operation_key`。同一个键只出一张卷，内容不同返回 409 `batch_intent_conflict`。
- 错题被别人改过时返回 409 `mistake_changed`。读取错题不产生写入。
- 删除没用过的订正卷或验证卷后，错题记一条 `paper_withdrawn` 并回到上一步。
- 错题列表多返回 `status_counts`。学生错题多返回 `options`。
- `GET /api/student/mistakes/{mistake_id}/image` 只给本人、老师已打开照片开关、且照片没有归档的情况，其余一律 404。
- 学生可以调用 `POST /api/account/password` 改自己的密码。
- `GET /api/admin/student-accounts` 列出已有登录的学生，只有 `student_id`、`username`、`status`。
- `POST /api/admin/student-accounts/batch` 收 `student_ids`（1 到 50 个，不重复）和 `mode`（`issue` 或 `reset`）。每名学生返回一行：`issued` 或 `reset` 带 `username` 和 `password`，`skipped` 带 `reason`。明文密码只在这一次响应里出现。两个接口都只给管理员。
- `GET /api/admin/upkeep` 返回上次备份时间、距今天数、备份时测得的剩余空间，以及 `remind_backup` 和 `low_space`。只给管理员。
- `GET /api/setup` 返回出第一份卷之前还差什么：`students`、`questions`、`ready_questions`、`has_paper`，管理员另有 `teachers` 和 `students_with_teacher`。只有数量。老师只数自己的学生和学科，学生不能调用。
- `GET /api/session` 的 `must_change_secret` 为 `true` 时，除登录状态、退出和改密码外，其他接口都返回 `password_change_required`。
- 同一地址每分钟最多输错 20 次密码。成功登录和已被拦下的尝试不计数。
- 没有 `Content-Length` 的超限请求返回 413。
- 投影断网时自动重试两次，仍失败才回到安全封面并写明原因。401、403 和 409 不重试。

## 新能力先约定用例，再决定是否新增路由

| 用例 | 输入 → 输出 | 拒绝或降级 |
| --- | --- | --- |
| 个性组题 | 授权学生集合、知识点、方法、难度、共同题比例、锁定项 → 每人草案、理由、候选缺口 | 无标签只手选；不写正式卷 |
| 学生今日任务 | 本人会话、日期、分页 → 可见任务、时间、来源与剩余 | 不收代查他人的身份参数 |
| 复习反馈和自主提交 | 任务版、题或卡版、反馈或作答、操作标识 → 到期或待核状态 | 过期或已变更返回冲突，不能直写掌握 |
| 备课和演示 | 课次、资源版本、步骤 → 教师私有预览或公开演示内容 | 两类投影数据分开，断线先重试两次，再回安全封面 |
| 错题和掌握确认 | 范围、证据版本、教师动作 → 来源链、待验证、新结论 | 权限变化或样本变化重审 |
| 报告发布与读取 | 学生、期间、确认内容和证据版 → 固定版号及受控下载 | 未发布、撤权、暂停均不可对外读取 |
| 知识库与卡片 CRUD（M04 拟定合同，非当前已实现路由） | 树形节点、排序、停用或合并、版本发布 → 新版本，以及受影响的题目数、教案数与在途复习卡数 | 防环失败则拒绝。被引用知识点禁止物理硬删。越权不发布 |
| 知识包双向导入导出（M04 拟定合同，非当前已实现路由） | 知识包与 `dry_run` → 绑定令牌和 Diff；零报错后再入库。按学科或册次导出同构 Zip | 预演与正式内容不一致则拒绝。干跑不写库 |
| 知识库 OCR / AI 草稿人工核验（M04 拟定合同，非当前已实现路由） | 原图切片与识别草稿 → `pending_review` 草稿箱。人工选择关联已有节点或新建，核准后才为 `approved` | AI 与 OCR 不得自动覆盖已核准标准库。未核准不进入学生可读 |

## 授权负例

教师仅在有效授课学生及学科内操作；管理员按授权管理账号、配置、内容与清理，无隐含全学科教师权。学生账号只有本人已开放记录和允许的自练；公共展示只见公开步骤；历史外链只读指定有效发布内容。逐一验证列表、详情、统计分母、导出、图片、文件、批量中夹入无权项、两标签换号和授权撤销后的旧页面。二维码、文件名、分享链接均不能替代主体授权。

沿用现有 code、message、request_id 错误结构。未登录去登录，未授权不回显别人的资料；陈旧版本返回可重新读取的冲突，业务不合格指出可纠正项；超时先对账，成功后读取失败仅刷新。对外状态码与错误名以仓库契约测试为准。
