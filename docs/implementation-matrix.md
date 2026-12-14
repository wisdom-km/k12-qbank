# 实现矩阵

日期：2026-12-04。下面按日保留过程。当前状态以本节末的表为准。六行是 ADR 0004 的六个切片。只记仓库里已经有的实现。

identity 与审计的迁移是 `backend/identity/migrations/V001__init.sql`。`K12_ENV` 默认 development。development 且 `K12_PG_DSN` 为空时进程仍用内存。production 没有连接串就退出。规范化题目表和答案表的迁移是 `backend/catalog/migrations/V004__questions_answers.sql`。子表迁移是 `backend/catalog/migrations/V005__catalog_subtables.sql`。内存适配器不是持久适配器。`MemoryFiles` 只在进程内存里放字节，不是磁盘或对象存储。一个端口要同时有内存实现和至少一个持久实现，并且契约测试两边都跑，才算真接缝。

2026-11-18 的决定：真实库只用 PostgreSQL，不做 SQLite 过渡。identity 和审计是第一次有行要写的表。题目表和答案表仍没有行，不建。这是 2026-11-18 当天的决定。2026-11-19 的 V004 已建这两张表。同一天晚些时候，这两行的内存适配器和 PostgreSQL 适配器已经接上。没有 `K12_PG_DSN` 时，现有合成检查不连接数据库。HTTP 上的出卷老师来自会话 cookie。practice 仍只调用 Authorizer，不导入 identity。网页路由是 `/login`、`/`、`/admin` 和 `/account`。未登录打开受保护页会去 `/login`。`K12_OPENAPI` 默认关闭。只有值为 1 时进程才打开 `/docs` 和 `/openapi.json`。`K12_ENV=production` 时不加载合成账号。

日志的 `StdoutLogger` 在组合根，不属于这六个切片。审计写入是独立的一行，不是第七个切片。`FileLog` 按日写 `runtime-YYYYMMDD.jsonl`，单文件超过 50MB 再切，并写 `log_rotation`。标准输出始终打开。

M-14：`GET /api/admin/errors` 只读近 24 小时的 ERROR。`K12_ERROR_WEBHOOK_URL` 为空时不向外发送。地址非空时异步 POST time、request_id、module、event、outcome，超时 2 秒，最多重试 1 次，失败只打一条 WARN。外部接收方仍未对接，M-14 仍未通过。每个响应默认带 Content-Security-Policy 和 Permissions-Policy。`K12_SECURITY_HEADERS=0` 关闭这两项。

2026-11-18：ADR 0032 到 0038 的代码已接上。ADR 0039 的六张表和适配器已接上。2026-11-18 当日，题目规范化表尚未建。见 2026-11-19 段。`/health` 仍只表示进程还在。`/health/ready` 才检查数据库和迁移。

2026-11-19：V004 建 `questions` 和 `answers`。两边都核准时插入一行，已有 `question_id` 不覆盖。2026-11-19 当日，子表尚未建。见 2026-11-20 段。

2026-11-20：V005 建 `question_option`、`sub_question`、`question_asset`、`answer_part`、`answer_asset`。核准快照带真实题型时写入题目行和答案行，不再写 `unresolved`。已有 `question_id` 不覆盖。`figure_geometry` 和 `answer_decision` 仍未建。同一天，knowledge 的内存端口已接。知识点表和解题方法表仍未建。

2026-11-21：V006 建 `practice_item`。多题卷按 `order_no` 冻结。`papers.question_version_id` 仍保留，写入时抄传入序列的第一条。适用答案不新增 catalog 端口，沿用核准快照上绑定的 `answer_version_id`。

2026-11-21：V007 建 `publication`。双方都核准且未 retired 的 approval 补一条 active。`layout_template_id` 仍无读写。2026-11-21 当日，retire 路由和 `publication_asset` 尚未做。见 2026-11-22 与 2026-11-23 段。

2026-11-22：HTTP 出卷传入 `publications`。端口 `retire_by_binding` 已落地，只在真正撤销时写审计。端口不校验 admin 角色。issue #66 已由 PR #68 关闭。管理员路由第一句是 `admin_only`。

2026-11-22：管理员路由 `POST /api/admin/publications/retire` 与 `POST /api/admin/publications/publish`。路由第一句是 `admin_only`。显式 publish 从 approvals 读 `subject_id`，`layout_template_id` 去空白后写入，空则 NULL。`publication_id` 为 `pub-{q}-{a}-{seq}`。只在真正 published 时写 `publication_published`。端口仍不校验角色。2026-11-22 当日，`publication_asset` 尚未做。issue #66 已关闭。资产见下一段 V008。

2026-11-23：`Publications.list_page` 与 `GET /api/admin/publications`。过滤、offset、limit 都可选。`status` 只有 `active` 和 `retired`。排序只按 `publication_id`。端口不看角色，路由第一句是 `admin_only`。成功读取不写审计。列出发布记录的当日，`publication_asset` 尚未做。同日稍后的 V008 已建该表。

2026-11-23：V008 建 `publication_asset`。端口 `attach_asset`、`remove_asset`、`list_assets`。管理员路由是 `POST`、`DELETE`、`GET /api/admin/publications/{publication_id}/assets`。路由第一句是 `admin_only`。真正挂上写 `publication_asset_attached`，真正卸下写 `publication_asset_removed`。列出资产不写审计。字节上传仍未做。迁移锁仍由运行器持有，不写进 SQL 文件。

2026-11-23：V009 用部分唯一索引 `publication_one_active` 换下 `publication_binding_unique`。同一绑定可以有多条 `retired`，至多一条 `active`。retire 审计的 `target_id` 来自 `UPDATE … RETURNING publication_id`。

2026-11-24：V011 给 `papers` 增加 `qr_printed` 和 `printed_external_id`，给 `practice_item` 增加 `stem_text` 和 `answer_text`。HTTP 出卷在请求体带两道及以上已核准题目时走多题。每题一页，页上印出卷时抄下的学号、页码、二维码、定位标记和固定答题框。`K12_PAPER_QR=off` 当次不印码，已发出的卷保留出卷时的开关。收卷和识别仍未做。

2026-11-24：V012 给 `papers` 增加 `slots_per_page`，给 `practice_item` 增加 `page_no`、`slot_no`、`slot_span`、`option_text`。当时的新卷是每页 4 个等高槽位。

2026-11-24：V013 给 `approvals` 增加可空的 `answer_space`，不回填已有行。给 `papers` 增加 `layout_kind`（默认 `slots`）和 `layout_params`，给 `practice_item` 增加 `placed_lines`，并新建 `practice_item_box`。新的 HTTP 出卷按题型高度排版（`layout_kind=flow`），把每个答题框的坐标写入 `practice_item_box`。读卷和渲染只读这些坐标。`slots_per_page` 为 1 或 4 的旧卷仍走槽位代码，不重新排版。一整页放不下一道题时出卷返回 `item_too_long`，不截断。版式参数不合法时，production 启动失败，development 出卷返回 `layout_invalid`。当时收卷和识别仍未做。

2026-11-24：V014 允许 `files.purpose` 为 `intake`，不改已有 `page` 行。给 `papers` 增加可空的 `issued_on`，只在新出的卷上写入，不回填。新建 `intake_page`。同一张卷的同一页同时只有一条 `superseded_at` 为空的记录。老师页用 jsQR 读码，上传前缩小并重新编码成 JPEG。服务端核对卷号、页码和出卷老师。按题裁切和模型认学号页码仍未做。

2026-11-24：V015 建 `ai_run` 和 `ai_suggestion`。识别建议不写入 `confirmations`。转写和判断分两步。选择题以及纯数字或纯字母的填空在本机比对。模型读回的学号和页码只存 `consistent`、`mismatch` 或 `unread`。默认适配器是 mock。见 ADR 0045。

2026-11-25：V017 建 `teacher_decision`。每张卷的每道题同时只有一条未作废结论。来源是 adopted、revised、manual。不改写 `confirmations`，不改已发出的卷。批改页是 `/papers/{paper_id}/grade`。见 ADR 0047。

2026-11-25：V018 建 `book` 与 `book_lesson`。`approvals` 增加可空的 `book_id`、`pdf_page`，不回填。题目册、答案册、目录可以分开放。页码按册唯一。题目按课时的页码范围归课。新导入的 `answer_text` 带上小问。不改已发出的卷。见 ADR 0048。

2026-11-25：管理后台 `/admin` 可以拖入或选择书文件夹，先预演再确认写入。调用的仍是 `POST /api/admin/catalog/books/{book_id}/import`。没有新接口，没有新错误码，`docs/spec-changelog.md` 不另记一行。规则仍在服务端。请求体上限仍是 1 MB。见 ADR 0042 修订（R6b）。

2026-11-25：`GET /api/admin/ai/accuracy` 只读对账。`MemoryRuns` / `PgRuns` 增加 `all_runs`，`MemoryDecisions` / `PgDecisions` 增加 `all_current`。不新增迁移。成功读取不写审计。默认阈值仍是 0.6。真实样张识别率仍未测。见 ADR 0045 修订（R6a）。

2026-11-25：V019 给 `papers` 增加可空的 `source_paper_id`，无外键、不回填。`POST /api/practice/papers/{paper_id}/follow-up` 按未作废的老师结论再出一份练习。默认 `incorrect`、`partial`、`blank`。不依据未采用的 AI 建议。不改原卷。见 ADR 0049。

2026-11-25：试用部署包。`docker/compose.trial.yml` 把 postgres 与 app 留在容器内网，只由 nginx 暴露 HTTPS。本机自签证书和口令加密只覆盖这一次试用。`#28` 与 `#35` 仍打开。联合备份同时包含数据库转储、`K12_FILE_DIR` 和 SHA-256 清单。恢复拒绝库名 `k12`。见 ADR 0050。不新增迁移，不改接口。

2026-11-27：V020 给 `intake_page` 增加可空的 `archived_at`，无外键、不回填。全卷确认满 N 天，或被替换满 N 天后，先加密归档并核对 SHA-256，再删除在线照片字节。已归档后读取照片或发起识别返回 410 `intake_archived`。批改页和对账报表仍可读。见 ADR 0041 修订（R10）。

2026-11-28：R11 不新增迁移，不改接口。`scripts/drill_trial_pack.py` 从空库跑通引导改密、三目录导书、出卷、mock 识别、批改、错题再练、加密联合备份、恢复到另一空库，以及到期照片加密归档。证据在 `docs/evidence/trial-pack-drill-2026-11-28.md`。交给机构前的清单和录屏分镜在 `docs/ops/trial-handoff-checklist.md` 与 `docs/ops/trial-recording-script.md`。真实样张实测和操作视频仍由人完成。

2026-11-28：PR #118 不新增迁移，不改接口。多行题干里的回车和制表符在排版前收成换行与空格，出卷 PDF 不再因控制字符变成 `not_rendered`。

2026-11-29：PR #119 不新增迁移，不改接口。流式出卷按选项实测宽度自动排成 4 列、2 列或 1 列，并预留 `option_cols`。题干与答题框之间增加 `box_top_gap`。填空框默认 156×24 pt，大解答框默认高度 240 pt。全角数学符号按一个字宽估算。见 ADR 0051（当时 proposed）。

2026-12-02：V021 预建 `paper_layout_template`，并建 `question_layout_override`。端口 `LayoutOverrides`，内存适配器 `MemoryLayoutOverrides`，PostgreSQL 适配器 `PgLayoutOverrides`。四条管理员路由：`GET /api/admin/layout/questions/{question_version_id}`、`PUT` 同路径、`DELETE` 同路径、`POST /api/admin/layout/preview`。预览返回 PDF，不写库、不写文件、不写审计。见 ADR 0051（accepted）。L3 卷面模板界面仍在下一批。

2026-12-04：第 1A 层命名卷面模板接在已有的 V021 `paper_layout_template` 上，没有新迁移。端口 `LayoutTemplates`，内存适配器 `MemoryLayoutTemplates`，PostgreSQL 适配器 `PgLayoutTemplates`。老师可读 `GET /api/layout/templates`。管理员路由：`GET` 与 `POST /api/admin/layout/templates`，`PUT` 与 `DELETE /api/admin/layout/templates/{template_id}`，`POST /api/admin/layout/templates/{template_id}/default`。`POST /api/admin/layout/preview` 增加可选 `template_id` 与 `draft_params`，仍返回 PDF，不写库。保存写 `layout_template_created` 或 `layout_template_updated`，设默认写 `layout_template_default_set`，删除写 `layout_template_deleted`。成功读取不写审计。见 ADR 0051。

2026-12-04：PR #126（Batch L3b）。`/admin` 的卷面模板是可视化 A4 拖拽画布，带快捷预设。参数变化后自动防抖，再请求真实 PDF 预览。纯前端。没有新迁移，没有新路由。测试是 `apps/web/tests/admin_layout_template.test.jsx` 与 `apps/web/tests/layout_canvas_math.test.js`。

2026-12-04：PR #127（Batch P1，#110）。`POST /api/practice/papers/batch` 给多名已授权学生各出一张独立卷。`POST /api/practice/papers/print-bundle` 按顺序把这些卷画成一份 PDF，不写 `files`，不改卷状态。老师用 `GET /api/students` 读取自己已授权的学生。没有新迁移。信息事件是 `batch_paper_created`。测试是 `tests/practice/test_batch_issue.py` 与 `apps/web/tests/batch_issue.test.jsx`。

2026-12-04：PR #128（Batch L4，V022）。`V022__layout_answer_style.sql` 给 `question_layout_override` 增加可空的 `answer_style`，取值 `auto`、`inline`、`box`，不回填、无外键。混合自然流：选择题在题干空括号里加宽括号（`letter_inline`）；短填空在行内画横线（`blank_inline`）；长填空和解答仍是独立框，描边 `0.6`、灰色 `0.55 0.55 0.55`。`/admin` 的单题覆写升级为逐题排版复核台，可按课时筛选并预览真实 PDF。测试是 `tests/practice/test_natural_layout.py`。

2026-12-04：PR #129（Batch P2，#107、#109）。修订题干或答案时保留 `stem_parts` 与 `option_parts`。成对的 `$...$` 会再解析成分片。单独的反斜杠命令仍不结构化。整书导入读取答案页旁的 `<stem>.answers-meta.json`。有 `toc_dir` 时按课时标题自动配对，报告计入 `auto_paired`。显式 `pairs` 优先。标题对上多课，或同一键落在一课的两页，拒绝写入。测试是 `tests/catalog/test_revise_formula_parts.py` 与 `tests/catalog/test_lesson_auto_pairing.py`。

2026-12-04：PR #130（Batch P3a，#120、#98）。`DELETE /api/practice/papers/{paper_id}` 只删除没有收卷、没有老师结论、也没有旧确认的空卷。不存在是 `not_found` 404。不是该卷老师或授权不通过是 `unauthorized` 403。已有收卷、结论或确认是 `paper_in_use` 409，说明是「已收卷或已有批改记录的卷不能删除」。成功在一个事务里删掉 `practice_item_box`、`practice_item`、`paper_pages`、`attempts` 和 `papers`，写审计 `paper_deleted`，不记学号，返回 `deleted`。首页「缺页」默认只显示已发放且仍缺页、或已收部分页的卷，可勾选展开其余。零收卷的空卷可二次确认后删除。「已收」按 `uploaded_at` 倒序，显示 `#` 加卷号前 8 位、页码和上传时间，并链到 `/papers/{paper_id}/grade`。`K12_ENV=production` 时会话字段 `legacy_confirm_enabled` 为 false，首页不渲染已退役的旧确认区。火山方舟返回的 JSON 可剥掉 Markdown 围栏，可忽略多余键，`order_no` 与 `confidence` 接受纯数字字符串。缺必需字段、题号不齐、非法结论或空理由仍是 `model_output_invalid`。高于普通行高的公式行再加 6 pt。题干和选项同时存在时，选项首行再加 4 pt。测试是 `tests/practice/test_delete_paper.py`、`tests/test_ai_grade.py`、`tests/test_ai_volcengine.py`、`tests/test_formula_layout.py`、`apps/web/tests/intake.test.jsx` 与 `apps/web/tests/session.test.jsx`。

契约测试指：每个端口一套测试，假适配器和真实适配器都跑。草稿形状的 schema 测试算 core 测试，不算这一列。identity 与审计的一次本机走查写在 `docs/evidence/identity-audit-2026-11-18.md`。catalog 与 practice 的一次本机走查写在 `docs/evidence/catalog-practice-pg-2026-11-18.md`。这两页都不是试用，也不是 AC-01。`test_http_loop` 是本机合成 HTTP，不是端到端。

改了某一格，同一个 PR 里改本表，并勾选 PR 模板里的对应项。

2026-12-05：班级学情。V024 给 `students.class_name` 增加可选班级，默认空字符串，最长 32。`GET /api/practice/analytics/class` 只聚合当前 actor 可见的学生，以及这些学生可见纸卷上未作废的老师结论。未确认的识别建议不计入正确率、分布、课时掌握或重点关注。页面是 `/analytics`，可切到 `/students`。测试是 `tests/test_class_analytics_http.py` 与 `apps/web/tests/class_analytics.test.jsx`。

2026-12-05：阶段性学习报告。V025 建 `student_exam_scores` 与 `student_report_reviews`。老师只能看自己仍有效授权的学生。轨迹合并手录的机构测试、学校统考，以及该学科已确认题数大于 0 的纸卷。未确认的识别建议不计入。`GET .../report.pdf` 页头写机构名称、学号、年级/班级和学科，不写姓名。页面是 `/reports` 与 `/reports/{student_id}`。测试是 `tests/test_learning_report_http.py` 与 `apps/web/tests/learning_report.test.jsx`。

2026-12-05：报告页图例与数据点同色，录入和评价可以取消。网页用 `apps/web/public/manifest.webmanifest` 和本地 PNG 图标安装为独立窗口。不注册 Service Worker，不缓存 `/api`。没有新迁移、没有新切片。

2026-12-05：V026 建 `ai_slot_configs`。端口由 `MemoryAiSlotConfigs` 与 `PgAiSlotConfigs` 实现。管理员可读写四个槽位并测试连通。视觉槽位启用后覆盖环境变量，不必重启。API Key 只以密文入库。见 ADR 0053。测试是 `tests/test_ai_slots.py`。PostgreSQL 在 `K12_PG_DSN` 有值且库名不是 `k12` 或 `k12_trial` 时跑 `tests/test_ai_slots_pg.py`。

2026-12-05：老师端主导航改为题库与组卷、收卷与缺页、AI 批改台、学生学情、学习报告。`/grading` 是批改台，`/intake` 是收卷双栏。首页从 lg 起右侧为组卷篮与原题核验。`/admin` 默认只开整书导入，侧栏只留机构配置。没有新迁移、没有新接口。#120 仍打开。

2026-12-05：学籍与多学科。V027 扩展机构开通学科、年级上限、学期覆写、教师学籍范围和全科只读，并增加 `student_subjects` 与 `student_enrollment_events`。纸卷和校外成绩写入年级、学期和班级快照，之后不回写。`partial` 在正确率里按 0.5 计入，仍留在错题列表。学习报告按学科授权。

2026-12-06：V028 把评语按 `term_key` 归档，并落地 `knowledge_points` 与 `question_knowledge_tags`。学习报告支持单学期和全周期，PDF 默认不印姓名。名册 Excel/CSV 先预演再单事务写入。题库可修订和停用，已发出的卷不改。管理员数据治理面板按学号确认后物理清理。网页图标见 ADR 0054。

2026-12-06：V029 增加 `parent_share_links`。分享 token 与 4 位访问码只存哈希，无强外键。`POST /api/practice/students/{student_id}/report/ai-draft` 只把脱敏教学事实发给 `text_analysis` 槽位，返回评语草稿，不写入 `student_report_reviews`。家长打开 `/share/{token}`，用访问码查看老师已保存的成长报告，不需要账号。

2026-12-06：ADR 0055 已采纳，只改文档。Windows 端统一走浏览器网页，可选安装为独立窗口，不注册 Service Worker，不缓存 `/api`。放弃 Windows `.exe` 桌面壳。手机先走已适配的 390px 网页。原生安卓仅在连拍切边等强原生需求时再做轻量 WebView 套壳。打印当前暂缓。标准流程是电脑网页端批量出卷后 Ctrl+P 选 100% 实际大小，手机网页端拍照收卷。中期若要手机一键出纸，在机构前台 1 台主机上跑无界面轻量打印代理，代码层锁死 A4 100% 无缩放，PDF 不印学生姓名和内部 student_id。F-13 继续拦截桌面壳和 Electron。

2026-12-06：Batch B14 方向 A。批改审查为每题返回归一化 boxes。批改台左图右题双向高亮，题卡用手写特写（浏览器 canvas）。可选 item_crops 只在请求内存中校验，不落盘、不进日志。识别率对账增加 by_type 与 sample_status。真实已确认页数不足 20 时为待验证，不写达标。#103 仍打开。方向 B 的新口径见同日 ADR 0055，当前暂缓。

2026-12-06：Batch B15。V030 给 `approvals` 增加 `difficulty`，取值空字符串、`basic`、`medium`、`hard`，无外键、不回填。`GET /api/catalog` 增加 `point_id`、`chapter`、`question_type`、`difficulty`、`subject_id`，多条件取交集。`point_id` 先走 `knowledge_tagger.versions_for_point`，再丢掉未核准和已停用。catalog 不导入 knowledge。`PUT /api/catalog/{question_version_id}/revise` 可写 `difficulty`，省略时保留原值。老师页可按知识点、章节、题型和难度筛选，原题核验可新建知识点并标注难度，组卷篮可置顶、上移、下移。已发出的纸卷不改。

2026-12-06：Batch B16。管理后台左侧是四组九项一级菜单：机构品牌与校历、教师与学生授权、共享 AI 接口、整书导入、卷面模板画布、逐题排版复核、AI 识别率对账、会话与审计、常规与外观。默认是「机构品牌与校历」。不再有「全部模块」，也不再套一层设置侧栏。共享 AI 四个槽位是 2×2，加密密钥状态在密钥行上，不占槽位格。`POST /api/admin/grants` 仍接受单个 `subject_id`；可选 `subject_ids` 一次授予多科，已有有效授权幂等跳过。学习报告在单学期下，纸卷或成绩的 `term_key` 为空但日期落在该学期时，按机构校历计入该学期，不改历史行。不新增迁移。迁移仍是 V001–V030。

2026-12-07：Batch B18。登录页账号框与密码框同为圆角矩形。记住账号只在登录成功后把去掉首尾空格的用户名写入 `k12_remembered_username`，取消勾选立即删除，密码不进本地存储。登录成功后尝试浏览器 Credential Management API。左侧品牌区展示机构 Logo、名称和可配置标语。卷面模板画布与逐题排版复核按视口限高，PDF 预览使用 `#view=Fit`。识别率对账的运行与判分通道是双栏表格。不新增迁移。迁移仍是 V001–V030。

2026-12-07：Batch B19。AI 批改台 Fit 模式按原图真实宽高与框内可用区域精确等比缩进，竖版原图在全屏下完整展示，答题框仍按百分比贴在同一包裹盒上。名册维护从学生学情拆到左侧「学习报告」下方的一级入口「学生名册」(/roster)。不新增迁移。迁移仍是 V001–V030。

2026-12-07：Batch B21。卷面模板画布改为全宽双栏。画布按舞台实测宽度在「整页适配」与「撑满列宽」之间切换，字号间距滑块放到画布下方并跨卡片全宽。安全区标签放在安全区左下，避开页眉和定位块。名册行内编辑去掉调级图标，入学日期与调级下拉使用同一标签结构。不新增迁移。迁移仍是 V001–V030。

2026-12-07：Batch B22。学生名册 /roster 用互斥二级菜单切换「名册列表」「新增学生」「批量导入 (Excel / CSV)」。新增学生表单改为两列、三列和通栏入学学科。不新增迁移。迁移仍是 V001–V030。

2026-12-13：Batch M01-A。只改前端。批改台和 `/papers/{id}/grade` 用当前 paperId 作为 GradePage 的 key；同一节点换卷也会清空旧卷状态，并丢弃纸卷或请求代次对不上的迟到读写。异常页下拉和重新定位 PUT 使用同一个受控页码。读图期间换卷或异常页不再包含所选页时，不发 PUT。首页题库读取失败时显示中文错误和重新加载，不显示假零计数；session 未载入时不渲染旧确认区。不改后端接口。不新增迁移。迁移仍是 V001–V030。尚未合入。

2026-12-14：Batch M01-B。同一页同一 SHA-256 再次上传返回原 intake，并标记 duplicate，不新增行、不重写文件。不同字节且未要求替换仍是 409 page_already_received。同一照片字节不能自动归到另一名学生、另一张卷或另一页，返回 409 intake_ownership_conflict。日志只记 other_student、other_paper 或 other_page。PgFiles 每次写入使用独立临时文件，核对字节数和 SHA-256 后再原子替换。该题所在页没有当前收卷照片时，正式结论返回 409 intake_photo_required。已有历史结论不回写。批改台对缺图且尚无结论的题禁用写入。不新增迁移。迁移仍是 V001–V030。当前待合入。

2026-12-14：Batch M01-C。V031 给 teacher_decision 增加操作标识、证据照片和待复核列，不回填。单题写入核对期望结论和操作标识，迟到的旧请求返回 409 decision_conflict。批量确认提交预览集合，整组不一致则 409 且零写入，缺图也不能批采。不同字节换图只把依赖该页的当前结论标成待复核，不改原判定。重跑 AI 不清除标记。审查完成度要求没有待复核。自动再练和班级、历史、学习报告统计跳过待复核结论。当前待合入。
2026-12-14：M01-C 审查修复。单题与批量都核对跨页题的全部依赖页。预览项增加 page_intakes。只替换第 2 页会使已冻结的批量预览返回 409 batch_preview_changed。批改台打开确认弹窗时冻结预览和 operation_key。409 后保留中文提示并重新读取审查。待复核题使用警示徽标，再练勾选排除这些题。已随 PR #165 合入 main `3bde591ecf15dc65b92ce6d9675c8627ba23b9d1`。

2026-12-14：Batch M02-A。V032 持久化批量出卷意向、逐人结果、学生创建幂等键和名册导入成功摘要，不回填。批量出卷预检失败不写卷也不写批次。中途失败保留已成功的卷，同操作标识只补失败学生。查询原批次只对原老师或管理员开放。新增学生把创建成功和名册刷新拆开；空学号用同一 operation_key 重试不会分配第二个学号。名册正式写入必须带预演时的文件摘要、名册修订和计划摘要。选择新文件立即作废旧预览，迟到的旧响应丢弃。当前待合入。

2026-12-14：PR #166 已普通合并入 main `460e155b3d6d80a37607f816950ccd7a724f9c38`。M02-A 进入 main。

2026-12-14：Batch M02-B。学习报告、家长旧分享和 PDF 只把整卷已批完且没有待复核的纸卷计入正式成绩。只批一部分的卷单独列出进度，不报整卷满分。没有完整卷时不写 0% 或 100%。六维缺证据时不画雷达多边形。班级统计按 03 字典分开完全正确率、需改进率、批改完成率和收卷进度。部分对不折半。班级学生等权平均与总体作答汇总分开。同名课按书目和课次分开。换班可按历史当时班级或当前班级查看。零分母为暂无有效数据。无权班级不入分母。不新增迁移。迁移仍是 V001–V032。当前待合入。

2026-12-14：PR #167 已普通合并入 main `fd201ec31f91ae79468734cc832210eada492967`。M02-B 进入 main。

2026-12-14：Batch M03-A。班级统计、学生学情和纸卷列表改为按授权范围批量读取，不跨用户缓存。`GET /api/practice/papers` 可分页，并在每张可见卷上附带页数、实收、缺页、待复核和批改计数，同时返回全可见范围的 `nav_badges`。同一固定种子上，30 人 × 3 卷 × 9 题的班级统计 SQL execute 从 14756 次降到 44 次，结果指纹与优化前一致。1,000 卷首屏模拟请求从 1002 次降到 4 次，其中逐卷 intake 从 1000 次降到 1 次。没有新迁移，没有新索引。证据是 `docs/evidence/m03a-perf-baseline-and-n1-2026-12-14.md`。当前待合入。

2026-12-14：PR #168 已普通合并入 main `e466bd203e027428bcdada95126d0267f718dd0d`。M03-A 进入 main。

2026-12-14：Batch M03-B。PERF-04 在隔离 PostgreSQL 16 的 1,000 卷库上，用完整授权名单做 EXPLAIN (ANALYZE, BUFFERS)。四个候选索引的暖执行节省都不到 2 毫秒，没有同时把时间和共享缓冲读取降到一半以下。写放大暖比值 1.1731。锁探针被 `CREATE INDEX` 挡住。候选索引测量后已删除。不新增迁移。迁移仍是 V001–V032。PERF-05 在同一次出卷请求里复用题目快照、授权和发布记录，不跨用户缓存。PERF-06 在切页、切卷、卸载以及切换班级、日期、批次或视角时丢掉过期读取。组卷草稿留在当前账号的 sessionStorage。回到题库时先去掉停用、未核准、目录里没有或当前看不见的项，再恢复。退出或换账号立即清空。缺图提示改为请先收卷拍照后再批改。PERF-07 分开记录排版、生成、合并和 HTTP，原图字节不改，预览只取当前打开的一页。PERF-08 在同一隔离库记录 5 人异卷、30 人场景和千卷列表的冷启动与 30 次暖样本。证据是 `docs/evidence/m03b-perf-and-comprehensive-2026-12-14.md`。当前待合入。

当前结论：V004–V030 已在仓库 main。V030 给 approvals 增加 difficulty，不回填。题库可按知识点、章节、题型和难度组合检索；选中知识点时未标注该知识点的题、未核准题和已停用题不进入结果。老师可在组卷篮调整出卷题序。最新演练证据是 docs/evidence/trial-pack-drill-v030-2026-12-06.md。V029 家长分享只存哈希。V028 知识点四表与学期评语已落地。V027 学籍三档与 1–12 年级已落地。V026 四个加密 AI 槽位已落地。同一账号最多保留 5 个未撤销活跃会话。排查日志按北京时间导出并脱敏。批改台支持 WPS 双向滚轮缩放。B11 与 B12 已收口。方向 A（题卡与原图双向高亮、题卡手写特写、按题裁切，服务 #103）已在 Batch B14 接到批改台和对账仪表盘。真实已确认页不足 20 时对账写「待验证」，不写达标。#103 实测仍打开。方向 B 当前暂缓。Windows 确定不做桌面壳。中期演进改为机构单主机轻量打印代理，手机网页端一键发送到教室打印机，见 ADR 0055。方向 C 是 390px 移动端视觉适配。此前已落地的细节仍如下。V025 增加阶段成绩和老师评价。V024 给学生增加可选 `class_name`。V023 是单行 `institution_settings`（机构名称、标语、Logo）。新导入的题把文字和公式分开存。出卷按公式的真实高度排版，不印 LaTeX 源码。`formula_unsupported`、`formula_unstructured`、`formula_too_wide` 都是 409。`figure_geometry` 与 `answer_decision` 仍未建。issue #66 已于 2026-11-22 由 PR #68 关闭。资产字节上传仍未做。HTTP 出卷可以一次放入多道已核准的题，新卷按题型高度排版。收卷照片已接（V014）。识别建议已接（V015，`ai` 切片）。老师结论已接（V017，`teacher_decision`）。批改页已接。按题裁切由浏览器 canvas 生成，可选 item_crops 不落盘。V018 的 `book` 与 `book_lesson` 已接。新导入写入 `approvals.book_id` 与 `pdf_page`，不回填。老师页按课时选题。见 ADR 0048。管理后台 `/admin` 是四组九项一级菜单，默认「机构品牌与校历」，可以拖入或选择书文件夹，先预演再确认写入，接口和错误码都没有变。识别率对账报表已接。首轮 1 页真卷已经走通端到端。R6a 的对账仪表盘已按题型展示，并在真实页不足 20 时标待验证。#103 的真卷实测仍未做。V019 的 `papers.source_paper_id` 已接，可空、不回填、无外键。批改确认后可以再出一份练习。见 ADR 0049。试用容器、nginx HTTPS 和联合加密备份已接。见 ADR 0050。V020 的 `intake_page.archived_at` 已接，可空、不回填、无外键。全卷确认满 N 天，或被替换满 N 天后，先加密归档并核对 SHA-256，再删除在线照片字节。已归档后读取照片或发起识别返回 410 `intake_archived`。批改页和对账报表仍可读。见 ADR 0041 修订（R10）。`scripts/drill_trial_pack.py` 在临时空库上把上述路径连成一次演练，并在恢复后的库上核对加密归档。见 `docs/evidence/trial-pack-drill-2026-11-28.md`。`#28` 与 `#35` 仍打开。PR #118 与 PR #119 不新增迁移、不改接口。L1 已按实测宽度自动分栏，并增加 `box_top_gap`。V021 的 `question_layout_override` 已接。`GET`、`PUT`、`DELETE /api/admin/layout/questions/{question_version_id}` 与 `POST /api/admin/layout/preview` 已接。预览不落库。见 ADR 0051（accepted）。第 1A 层命名卷面模板已接：`LayoutTemplates`、`MemoryLayoutTemplates`、`PgLayoutTemplates`。老师可读 `GET /api/layout/templates`。管理员可创建、修改、预览、设默认和删除非默认模板。已发出的卷不因改模板而移动。PR #126 把模板编辑做成 A4 拖拽画布和防抖真 PDF 预览，没有新迁移。PR #127 增加批量出卷、无状态合并打印包和 `GET /api/students`，没有新迁移。V022 的 `answer_style` 已接。混合自然流把短答题放进行内，长答题仍用独立浅灰框。逐题排版复核台已接。PR #129 修订时保留公式片段，并按课时自动配对答案，报告计入 `auto_paired`。PR #130 可以删除未使用的空卷；已有收卷、结论或确认时返回 409 `paper_in_use`。收卷列表补上短码、时间和批改入口。生产环境隐藏首页旧确认区。火山方舟输出多一层围栏或多余字段时不再整批拒绝。含竖排分数的行增加留白。全站 UI 重设计（#120）仍在原型阶段。家用或机构打印机的连接当前暂缓。标准流程是 Windows 网页端批量出卷后 Ctrl+P 选 100% 实际大小。中期改为机构单主机轻量打印代理，手机一键发送到教室打印机，见 ADR 0055。`GET /api/practice/students/summary` 与 `GET /api/practice/students/{student_id}/history` 只聚合未作废的老师结论。未确认的识别建议不计入错题本、错题率或薄弱课时。没有新迁移。页面是 `/students` 与 `/students/{student_id}`。

| 切片 | 端口 | 内存适配器 | 持久适配器 | core 测试 | 契约测试 | 端到端 | 文档 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| catalog | 题目草稿、答案草稿、核准写入、`Publications` | `MemoryDrafts`、`MemoryAnswers`、`MemoryApprovals`、`MemoryPublications` | `PgApprovals`、`PgPublications`、`PgQuestions`、`PgAnswers`、`PgSubQuestions`、`PgQuestionOptions`、`PgQuestionAssets`、`PgAnswerParts`、`PgAnswerAssets`。连接由 `K12_PG_DSN` 注入 | `test_question_draft`、`test_import_draft`、`test_import_answer`、`test_contract_schema`、`test_review_import`、`test_http_publication_retire`、`test_http_publication_publish`、`tests/catalog/test_publications_list_http`、`tests/catalog/test_publication_assets_http`、`test_catalog_book_import`、`tests/catalog/test_revise_formula_parts`、`tests/catalog/test_lesson_auto_pairing` | `test_catalog_practice_contract`、`tests/catalog/test_publications_contract`、`tests/catalog/test_publications_list_contract`、`tests/catalog/test_publication_assets_contract`。内存每次都跑。PostgreSQL 在 `K12_PG_DSN` 有值时跑同一套。`test_catalog_book_import` 也是内存每次都跑，PostgreSQL 在 `K12_PG_DSN` 有值时跑同一套整书导入 | `docs/evidence/catalog-practice-pg-2026-11-18.md`、`docs/evidence/catalog-normalized-tables-2026-11-19.md`、`docs/evidence/catalog-subtables-2026-11-20.md`、`docs/evidence/publication-table-2026-11-21.md` | ADR 0013、0014、0017、0018、0039。0039 的运行表已接上。V004 的 `questions` 和 `answers` 已接上。V005 的五张子表已接上。`figure_geometry`、`answer_decision` 仍未建。ADR 0015 publication 已接。端口 retire 与 `publish_by_binding` 已落地。管理员路由 retire 与 publish 已接，第一句 `admin_only`。端口仍不校验角色。issue #66 已关闭。显式 publish 写入 trim 后的 `layout_template_id`，空则 NULL，出卷仍不读它。HTTP 出卷已传 publications。`list_page` 与 `GET /api/admin/publications` 已接。成功读取不写审计。V008 的 `publication_asset` 已接。`attach_asset`、`remove_asset`、`list_assets` 已接。三条 admin 资产路由第一句是 `admin_only`。真正挂上写 `publication_asset_attached`，真正卸下写 `publication_asset_removed`。列出资产不写审计。字节上传仍未做。整书导入是 `POST /api/admin/catalog/books/{book_id}/import`。旧路由 `POST /api/admin/catalog/drafts` 已删除。核准快照返回 `answer_space`。为空时按题型默认，并标明是默认。书清单可逐题覆盖。见 ADR 0042 修订与 ADR 0043。目录项返回 `formula_note`。没有公式片段的旧行写「公式未结构化」。整书导入对不支持的公式命令记警告 `formula_unsupported`，不挡导入。重导仍按纯文本比较，kept 的行不补片段。见 ADR 0046。V018 的 `book`、`book_lesson` 已接。`GET /api/catalog/books/{book_id}/lessons` 已接。整书导入可分题目册、答案册、目录。新导入的 `answer_text` 含小问。见 ADR 0048。core 测试另有 `test_book_volumes`、`test_book_toc`、`test_book_lessons_http`、`test_answer_text`、`test_v018_pg`。网页整书导入见 `apps/web/tests/book_import_pack.test.js` 与 `apps/web/tests/admin_book_import.test.jsx`。先预演再确认写入。规则仍在服务端。见 ADR 0042 修订（R6b）。PR #129：修订保留 `stem_parts` 与 `option_parts`，成对 `$...$` 再解析。答案页旁的 `<stem>.answers-meta.json` 在有 `toc_dir` 时按课时自动配对，报告计入 `auto_paired`。显式 `pairs` 优先。歧义拒绝写入。测试是 `tests/catalog/test_revise_formula_parts.py` 与 `tests/catalog/test_lesson_auto_pairing.py`。V030 给 approvals 增加 difficulty。`GET /api/catalog` 可按知识点、章节、题型、难度和学科取交集。选中知识点时未标注、未核准或已停用的题不返回。catalog 不导入 knowledge。测试是 `tests/catalog/test_catalog_search.py` 与 `tests/catalog/test_v030_pg.py`。 |
| knowledge | `KnowledgePoints`、`Methods`、`QuestionTagger`。只读接缝是 `CatalogReader`。M04-A 增加教材节点、不可变卡片和知识包 | `MemoryKnowledgePoints`、`MemoryMethods`、`MemoryTagger`、`MemoryKnowledgeBank` | `PgKnowledgePoints`、`PgMethods`、`PgQuestionTagger`、`PgKnowledgeBank`。V028 建四表。V033 扩展知识点与解题方法，并建 `textbook_nodes`、`textbook_lesson_points`、`knowledge_cards`、`knowledge_card_versions`、`knowledge_pack_apply`。连接由 `K12_PG_DSN` 注入。SQL 只在 `pg.py` 与 `pg_rows.py` | `test_knowledge_point_crud`、`test_method_crud`、`test_tagger_rules`、`test_catalog_seam`、`tests/knowledge/test_m04a_knowledge_core.py`、`tests/knowledge/test_m04b_rational_pack.py` | `test_knowledge_contract`。内存每次都跑。PostgreSQL 在 `K12_PG_DSN` 有值时跑 `tests/knowledge/test_knowledge_pg.py`、`tests/knowledge/test_v033_pg.py`、`tests/knowledge/test_m04a_knowledge_core.py` 与 `tests/knowledge/test_m04b_rational_pack.py`。V028 down 之后会把 V033 重新升上来 | `apps/web` 知识库工作台：左树右编、离线 KaTeX、管理员双向知识包、教师只读标准树与个人备课卡。样本包无损往返是 `tests/knowledge/test_m04b_rational_pack.py`。网页测试是 `apps/web/tests/m04b_knowledge_studio.test.jsx`。隔离 PostgreSQL 16 全量发现 1067 通过、0 失败、0 跳过 | ADR 0015、0016。端口、内存和 PostgreSQL 已接。新表无外键。题库检索通过组合根调用 `versions_for_point` 与 `points_on`，不把 knowledge 导入 catalog。目录防环、引用保护、卡片版本不可变、OCR/AI 强制待核，以及知识包预演绑定都在 knowledge 内圈。 |
| identity | 会话、用户、学生、授权。practice 仍只通过 Authorizer 读授权结果 | `MemoryDb` | `PgDb`。连接由 `K12_PG_DSN` 注入 | `tests/identity` | 内存每次都跑。PostgreSQL 在 `K12_PG_DSN` 有值时跑同一套 | `docs/evidence/identity-audit-2026-11-18.md` | ADR 0025、0026、0027、0028、0029、0033、0034、0036、0038。0033 的清理、0034 的咨询锁、0036 的首次改口令和 0038 的最后一名管理员已接上。同一账号最多保留 5 个未撤销活跃会话。管理员可导出北京时间脱敏排查日志（diagnostic_export，格式 .log、.jsonl、.csv） |
| audit | 审计写入、审计查询、近期 ERROR | `MemoryAuditBook`、`ErrorRing` | `AuditPg` 写 `audit_events`。表在 identity 的 V001 | `test_audit_sink`、`tests/identity`、`test_error_webhook` | 内存每次都跑。PostgreSQL 与 identity 同一套 | 同上。地址非空时 webhook 发送五个字段。外部接收方仍未对接 | ADR 0030、0037。0037 的读审计已接上。不是 ADR 0004 的第七个切片 |
| practice | 练习存储、文件、卷面渲染、授权、`PracticeItems`、老师结论 | `MemoryPractice`、`MemoryPracticeItems`、`MemoryFiles`、`MemoryIntake`、`MemoryAuth`、`MemoryDecisions`、`MemoryLayoutOverrides`、`MemoryLayoutTemplates`、`MemoryParentShares`。`StdPdf` 是标准库渲染，不是存储。拉丁用 Helvetica，中文用部署环境的字体 | `PgPractice` / `PgPracticeItems` / `PgFiles` / `PgIntake` / `PgDecisions` / `PgLayoutOverrides` / `PgLayoutTemplates` / `PgParentShares`。页字节在 `K12_FILE_DIR`。目录为空时字节仍在内存 | `test_core_loop`、`test_paper_status`、`test_confirm_rules`、`test_http_loop`、`test_m1_review`、`test_service_probe`、`test_kaiti_page`、`test_multi_paper`、`test_paper_slots`、`test_paper_face_boundary`、`test_flow_layout`、`test_formula_layout`、`test_formula_pg`、`tests/practice/test_qr_code`、`test_intake_http`、`test_intake_pg`、`test_decision`、`test_decision_http`、`test_decision_pg`、`test_follow_up`、`test_follow_up_http`、`test_v019_pg`、`test_intake_archive`、`test_v020_pg`、`test_layout_override`、`test_layout_template`、`tests/practice/test_natural_layout`、`tests/practice/test_batch_issue`、`tests/practice/test_delete_paper` | `test_catalog_practice_contract`、`tests/practice/test_practice_item_contract`。内存每次都跑。PostgreSQL 在 `K12_PG_DSN` 有值时跑同一套 | `docs/evidence/catalog-practice-pg-2026-11-18.md`、`docs/evidence/practice-item-2026-11-21.md` | ADR 0006、0015、0024、0039、0043。0039 的运行表已接上。ADR 0015 第 7 条 `practice_item` 已接。V013 的 `practice_item_box` 已接。新卷 `layout_kind` 为 `flow`。旧 `papers.question_version_id` 保留作兼容。`slots_per_page` 为 1 或 4 的卷不重排。V014 的 `intake_page` 已接。收卷照片 purpose 为 `intake`。`publication_asset` 拒绝 intake 文件。见 ADR 0041、0044、0046、0047。V016 的 `stem_parts`、`option_parts`、`formula_draw` 可空，不回填。新卷把排好的字形和分数线冻进 `formula_draw`。再打开时不重新排版。不支持的命令、未结构化的旧公式、比一行宽的公式分别是 `formula_unsupported`、`formula_unstructured`、`formula_too_wide`。V017 的 `teacher_decision` 已接。每题同时一条未作废结论。`\textcircled{1}` 到 `\textcircled{20}` 排成圆圈序号。缺字形是 `not_rendered`。见 ADR 0046 修订。只读 `all_current` 列出未作废老师结论，供识别率对账，不改写入。V019 的 `papers.source_paper_id` 可空，不回填，无外键。`POST /api/practice/papers/{paper_id}/follow-up` 按未作废老师结论再出一份练习。见 ADR 0049。网页见 `apps/web/tests/grade_follow_up.test.jsx`。V020 给 `intake_page` 增加可空的 `archived_at`，无外键、不回填。满 N 天先加密归档并核对 SHA-256，再删除在线照片字节。已归档后读取或发起识别返回 410 `intake_archived`。见 ADR 0041 修订（R10）。PR #118 与 PR #119 不新增迁移、不改接口。L1 按实测宽度自动 4 列、2 列或 1 列，题干与答题框之间留 `box_top_gap`。V021 建 `paper_layout_template` 与 `question_layout_override`，无外键、不回填。`LayoutOverrides` 的内存与 PostgreSQL 适配器已接。`GET`、`PUT`、`DELETE /api/admin/layout/questions/{question_version_id}` 与 `POST /api/admin/layout/preview` 第一句是 `admin_only`。保存写 `question_layout_updated`，真正删除写 `question_layout_reset`。成功读取和预览不写审计。预览不写 `papers`、不写文件。新出卷读取最新覆写，已发出的卷不重排。见 ADR 0051（accepted）。契约测试是 `test_layout_override` 与 `test_layout_template`。网页见 `apps/web/tests/admin_layout_override.test.jsx` 与 `apps/web/tests/admin_layout_template.test.jsx`。`LayoutTemplates` 的内存与 PostgreSQL 适配器已接。老师可读 `GET /api/layout/templates`。管理员可创建、修改、预览、设默认和删除非默认模板。保存写 `layout_template_created` 或 `layout_template_updated`，设默认写 `layout_template_default_set`，删除写 `layout_template_deleted`。成功读取和预览不写审计。已发出的卷不因改模板而移动。见 ADR 0051。PR #126 的画布测试是 `apps/web/tests/admin_layout_template.test.jsx` 与 `apps/web/tests/layout_canvas_math.test.js`。PR #127 的批量出卷和合并打印包测试是 `tests/practice/test_batch_issue.py` 与 `apps/web/tests/batch_issue.test.jsx`。`GET /api/students` 只返回该老师已授权的学生。V022 的 `answer_style` 取值 `auto`、`inline`、`box`。短选择和短填空进入行内，长填空和解答仍是 `0.6` 宽的浅灰框。测试是 `tests/practice/test_natural_layout.py`。`DELETE /api/practice/papers/{paper_id}` 只删空卷。已有收卷、老师结论或旧确认返回 409 `paper_in_use`。审计是 `paper_deleted`。测试是 `tests/practice/test_delete_paper.py`。收卷列表与生产环境隐藏旧确认区见 `apps/web/tests/intake.test.jsx` 与 `apps/web/tests/session.test.jsx`。高于行高的公式行加 6 pt，选项首行再加 4 pt，见 `tests/test_formula_layout.py`。全站 UI 重设计（#120）仍在下一步。方向 B 当前暂缓。Windows 确定不做桌面壳。中期演进改为机构单主机轻量打印代理，手机网页端一键发送到教室打印机，见 ADR 0055。V029 的 `PgParentShares` 已接，token 与访问码只存哈希。批改台 WPS 双向滚轮缩放已落地。B11 与 B12 已收口。方向 A 的批改联动与归一化 boxes 已接。方向 B 当前暂缓。Windows 确定不做桌面壳。中期演进改为机构单主机轻量打印代理，手机网页端一键发送到教室打印机，见 ADR 0055。审查返回的归一化 boxes 见 `tests/practice/test_review_boxes.py`。网页联动见 `apps/web/tests/b14_grade_link.test.jsx`。
| ai | `VisionModel`。`transcribe` 与 `judge`。槽位配置 `get` / `save` / `list` | `MockModel`、`MemoryRuns`、`MemoryAiSlotConfigs` | `VolcengineModel` 用已钉死的 httpx。`PgRuns` 与 `PgAiSlotConfigs` 在 `K12_PG_DSN` 有值时接入。默认 provider 是 mock | `test_ai_grade`、`test_ai_flow`、`test_ai_http`、`test_ai_provider`、`test_ai_volcengine`、`test_ai_accuracy`、`test_ai_item_crops`、`test_ai_accuracy_sample` | `test_ai_pg`。内存每次都跑前面的 core。PostgreSQL 在 `K12_PG_DSN` 有值时跑 V015 的 up / down / up。`test_ai_accuracy_pg` 在同一条件下跑对账读口。火山引擎适配器用本机假 HTTP，不连外网 | 老师页只读建议见 `apps/web/tests/ai_panel.test.jsx`。对账报表见 `apps/web/tests/admin_ai_accuracy.test.jsx`。报表代码已接。真实样张识别率按题型展示。真实已确认页不足 20 时标待验证，不写达标。#103 实测仍打开。网页见 `apps/web/tests/b14_grade_link.test.jsx` | ADR 0045。建议不进确认表。按题裁切由浏览器 canvas 生成，可选 item_crops 只在请求内存中校验，不落盘、不进日志。采用、改判和手评见 ADR 0047。`GET /api/admin/ai/accuracy` 只读，不写审计。见 ADR 0045 修订（R6a）与 `docs/ops/ai-accuracy.md`。PR #130：`tests/test_ai_grade.py` 与 `tests/test_ai_volcengine.py` 覆盖 Markdown 围栏、多余键，以及字符串形式的 `order_no` 和 `confidence`。缺必需字段或题号不齐仍是 `model_output_invalid`。首轮 1 页真卷已测。20–50 页对账仪表盘已接。真实页不足 20 时为待验证。#103 的真卷实测仍未做。V026 四个加密槽位已接。`text_analysis` 只产出脱敏评语草稿 |
| analysis | 作答分析、练习推荐、任务。只在架构文档 | 无 | 无 | 无 | 未写 | 未写 | ADR 0005、0016。切片目录未建 |
| delivery | 排版和导出。代码里没有这个切片 | 无。面向学生的单页 PDF 在 practice 的 `StdPdf` | 无 | 无 | 未写 | 未写 | ADR 0004。切片目录未建 |
