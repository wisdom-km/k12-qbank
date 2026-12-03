# 运行日志事件

谁看、级别和绝不记仍在 [ARCHITECTURE.md](../../ARCHITECTURE.md) 的「运行日志」。下面是事件表。

要记的事件：

| 事件 | 级别 | 哪一层 | 额外字段用标识，不用正文 |
| --- | --- | --- | --- |
| http_completed | INFO | HTTP 入口 | 路径模板、状态码、duration_ms |
| use_case_refused | WARN | 用例 | 错误码 |
| use_case_failed | ERROR | 用例 | 错误码 |
| adapter_completed | INFO | 适配器 | 端口名、结果、duration_ms |
| adapter_failed | ERROR | 适配器 | 端口名、错误码、duration_ms |
| question_published | INFO | catalog | 发布记录标识 |
| draft_imported | INFO | catalog | 导入的题目数。不记题干 |
| answer_imported | INFO | catalog | 导入的答案数。不记答案正文 |
| import_book | INFO | catalog | audit=true。book_id、页数、staged / kept / skipped / conflict / space_changed。不记题干 |
| paper_created | INFO | practice | 学生卷标识 |
| intake_uploaded | INFO | practice | audit=true。paper_id、page_no、located_by、replaced。不记学号，不记图片字节 |
| intake_read | INFO | practice | audit=true。paper_id、page_no、located_by。不记学号，不记图片字节 |
| intake_archived | INFO | practice | eligible、archived、deleted_files、retention_days。不记学号、口令、照片或转写 |
| ai_run_started | INFO | ai | audit=true。run_id、provider、model、status、duration_ms、input_tokens、output_tokens。不记学号、照片、转写、提示词、密钥 |
| ai_run_finished | INFO | ai | audit=true。字段与上一行相同。失败时 outcome 为 err |
| page_stored | INFO | 文件适配器 | 文件标识 |
| analysis_finished | INFO | analysis | 任务标识、结果类别 |
| attempt_confirmed | INFO | practice | 确认记录标识 |
| log_failed | ERROR | 日志适配器 | 原来的 request_id。输出失败时留下这一条，不撤销已经完成的写入 |
| auth_denied | WARN | identity | 操作者标识、学生标识 |
| app_started / app_stopped | INFO | 组合根 | 无个人数据 |
| login_succeeded | INFO | identity | 操作者标识。不记口令，不记完整会话标识 |
| login_failed | WARN | identity | 错误码。不记用户名原文，不记口令 |
| session_revoked | INFO | identity | 操作者标识。不记完整会话标识 |
| admin_action_committed | INFO | identity | audit=true 时进入审计流。action、target_kind、target_id、outcome |
| question_layout_updated | INFO | practice | audit=true。target_kind=question_version、target_id、answer_space、option_cols、blank_widths、box_height。不记题干、选项、答案 |
| question_layout_reset | INFO | practice | audit=true。target_kind=question_version、target_id。只在真正删掉覆写时写。不记题干、选项、答案 |
| layout_template_created | INFO | practice | audit=true。target_kind=layout_template、target_id 为模板 id，detail 为模板名。不记版式全文、题干、答案、学号 |
| layout_template_updated | INFO | practice | audit=true。target_kind=layout_template、target_id、detail 为模板名。不记版式全文、题干、答案、学号 |
| layout_template_default_set | INFO | practice | audit=true。target_kind=layout_template、target_id。不记版式全文、题干、答案、学号 |
| layout_template_deleted | INFO | practice | audit=true。target_kind=layout_template、target_id。只在真正删掉非默认模板时写。不记版式全文、题干、答案、学号 |
| audit_write_failed | ERROR | 审计 sink | 原来的 request_id。原事件另写入回退文件 |
| log_rotation | INFO | 文件 sink | 新文件的日期分段。不记日志正文 |
| webhook_failed | WARN | bootstrap | 原来的 request_id。不记地址，不记上报正文 |
