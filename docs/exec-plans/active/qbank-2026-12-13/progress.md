# 持续进度与交接台账

「R1 到 R6 只在服务端用例里执行。AI 建议不是老师结论。旧卷保存发卷时的版本。」

## 授权范围

授权范围 = M00～M03（见 [docs/approvals.md](../../../approvals.md) 2026-12-13 记录）。M04～M08 标为「待后续授权，不在当前编码范围内」。不修改 [docs/implementation-matrix.md](../../../implementation-matrix.md)（按 [10-delivery.md](10-delivery.md) 仅在代码实现后更新）。不修改 [docs/WAIVERS.md](../../../WAIVERS.md)（无豁免）。

开发状态只说明这一批做到哪。G0、G1、G2、G3 按 ARCHITECTURE.md「关口」单独填写。文档立档不是业务完成，也不是合入或对外发布。

## 阶段与拆批总览

| 批次 | 范围 | 开发状态 | G0 开工 | G1 完成 | G2 合入 | G3 发布 |
| --- | --- | --- | --- | --- | --- | --- |
| M00-A | 2026-12-13 规格立档、审批登记与持续进度台账 | 已合入（PR #161，2d7b9df103a9b10a20cad90fbad421d62be2584c） | 不声称业务路径已开工 | 未完成 | 已合入 | 未通过 |
| M00-B | 5 项独立 PG 测试身份隔离修复 + 联合恢复/演练脚本目标实例唯一校验 + 基线证据 | 已合入（PR #162，9c02f43625f49db49ddb59bedb605d874237ea14） | 不声称业务路径已开工 | 未完成 | 已合入 | 未通过 |
| M01-A | P0-01 切卷上下文隔离 + P0-02 异常页受控唯一页码 + 前端失败态不渲染假零 | 当前批次，待合入 | 已开工（老师可见的批改台与首页） | 未完成 | 未合入 | 未通过 |
| M01-B | P0-03 同图幂等与跨学生归属待核 + D01 禁止正式纸卷无图手评 | 未开始 | 未记录 | 未完成 | 未合入 | 未通过 |
| M01-C | P0-04 批量确认精确预览整组原子校验 + P0-05 期望修订与操作标识防旧重放 + P0-06 换图独立持久待复核 | 未开始 | 未记录 | 未完成 | 未合入 | 未通过 |
| M02-A | P0-07 批量出卷按人保成功/查未知/补失败 + P1-08 新增学生成功与刷新拆分 + P0-09 名册预演文件不可变绑定 | 未开始 | 未记录 | 未完成 | 未合入 | 未通过 |
| M02-B | P0-10 家长/对外报告与旧分享收口（未批完不报满分、无评语不画伪六维） + P1-11 统计口径字典对齐 | 未开始 | 未记录 | 未完成 | 未合入 | 未通过 |
| M03 | PERF-01～08 完整 90 卷×9 题真实权限冷暖基线采样、班级统计与千卷列表优化及前后对照 | 未开始 | 未记录 | 未完成 | 未合入 | 未通过 |
| M04～M08 | 待后续评审授权（不在 M00～M03 范围内） | 待后续授权，不在当前编码范围内 | 未记录 | 未完成 | 未合入 | 未通过 |

总览表在 PR #161 合入后按 main `2d7b9df103a9b10a20cad90fbad421d62be2584c` 更新。M00-A 交接正文保留合入前的记录。PR #162 已合入 main `9c02f43625f49db49ddb59bedb605d874237ea14`。M00-B 交接正文保留合入前的记录。当前批次是 M01-A，待合入。133 项运行台账见 [progress.csv](progress.csv)。

## 交接日志

### M00-A

- 阶段与需求编号：M00-A。2026-12-13 规格立档、审批登记与持续进度台账。纯文档。
- 实际基线与分支：基线 `07c74b707496d5a4ee2cf1c7779a5c33940883db`。分支 `docs/m00a-2026-12-13-spec-approval-and-progress`，从该 main 切出并保留既有工作区文档。提交前（本段写回时）：HEAD 仍是该基线，尚未产生本批提交，因此没有提交后 SHA。`git status --short` 只有 `M ARCHITECTURE.md`、`M PRD.md`、`M docs/approvals.md`、`M docs/spec-changelog.md`，以及未跟踪的 `docs/exec-plans/active/mistake-review.md`、`docs/exec-plans/active/product-scope-2026-12-13.md`、`docs/exec-plans/active/qbank-2026-12-13/`。没有业务代码、迁移、锁文件或脚本改动。提交后：上述文档进入同一次提交，父提交为该基线；提交完成后用 `git rev-parse HEAD` 与 `git status --short` 核对 SHA 和工作区，不在提交前填写 SHA。
- 复现、预期和证据路径：本批不复现业务缺陷。预期是批准表有 2026-12-13 行，索引与规格变更说明写明已确认且只授权 M00～M03，本台账可交接。证据在 `docs/approvals.md`、`docs/spec-changelog.md`、`docs/exec-plans/active/qbank-2026-12-13/00-index.md` 和本文件。相对链接检查打印 `LINKS_OK`，所在 PowerShell 退出码 0。
- 已改文件及原因：见下方「已改文件」。既有评审正文除指定状态句外不改写。
- 状态、数据迁移及兼容：开发状态为当前批次、纯文档、待合入。无数据迁移，无行为兼容变更。G0 不声称业务路径已开工。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：进程内没有 `K12_PG_DSN`，也没有其他 `K12_*` 变量。解释器为 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`（3.12.16），已放在该进程 PATH 最前。本机 Git 目录与 `C:\Program Files\Git` 下都没有 `openssl.exe`，因此没有把 OpenSSL 目录加入 PATH。`K12_CHECK_PORT=8776`，避免占用 8765。未读取 `.env.trial`。全量门禁只跑一遍：`powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1`，退出码 0，`RESULT: PASS`。同一次输出写明 `python scripts/check_logging.py` 退出码 0，`python scripts/check_boundaries.py` 退出码 0，`python scripts/smoke_docs.py` 退出码 0，`python -m unittest discover -s tests -v` 退出码 0。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。门禁前 `git diff --check` 退出码 0。M-01 与 M-08 的 MANUAL 行是既有「此处不能代查分支保护」说明，不是失败。
- 未验证及阻塞：独立 PG 的 5 项失败留到 M00-B。联合恢复与演练的目标实例唯一校验未做。G3 未通过。机构未对 DEC-01、02、04、05、06 签字。真机验收与对外发布未做。试用容器、本地库 k12、端口 8765 与 git tag 本批不触碰，故不把它们写成已复验。
- 指标对比：无。M03 的冷暖基线与前后对照未采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-13 行。`docs/WAIVERS.md` 仍无豁免。
- 回滚或关闭办法：不合并本分支，或在未推送前丢掉这一提交。不移动 git tag，不重建试用容器，不改 `.env.trial`。
- 下一个最小可执行任务：M00-B。5 项独立 PG 测试身份隔离修复，加上联合恢复/演练脚本的目标实例唯一校验和基线证据。当前未开始。

### 已改文件

- `docs/approvals.md`：追加 2026-12-13 批准行。2026-11-14 原行不改。表底声明保留，并写明该行仍不是机构对 DEC-01、02、04、05、06 的确认，也不是对外发布许可。
- `docs/exec-plans/active/qbank-2026-12-13/00-index.md`：更新状态句，并链接本台账。
- `docs/spec-changelog.md`：只改「2026-12-13 评审版」末尾状态句。
- `docs/exec-plans/active/qbank-2026-12-13/progress.md`：新建本台账。
- 一并纳入本分支、本批不改写正文的既有评审文档：`PRD.md`、`ARCHITECTURE.md`、`docs/exec-plans/active/mistake-review.md`、`docs/exec-plans/active/product-scope-2026-12-13.md`，以及 `docs/exec-plans/active/qbank-2026-12-13/` 下除上述两处指定修改外的原文。

### M00-B

- 阶段与需求编号：M00-B。独立 PG 下 5 项内存 HTTP 测试的环境隔离、联合恢复与试用包演练的目标库和容器唯一校验、133 项运行台账。不改 `backend/bootstrap/seed.py`，不改业务切片，不新增迁移。迁移仍是 V001–V030。
- 实际基线与分支：父提交 `2d7b9df103a9b10a20cad90fbad421d62be2584c`（PR #161 合入 main）。分支 `fix/m00b-pg-test-isolation-and-drill-guards`。本段写回时提交尚未产生，因此不写本批 SHA。提交后 SHA 就是包含本文件的那一次提交。
- 复现、预期和证据路径：进程带非空 `K12_PG_DSN` 时，`create_app(seed=True)` 仍走内存，但正式补种在 DSN 非空时跳过合成管理员，内存 HTTP 登录得到 401。预期是这三组测试在 setUp 把 `K12_PG_DSN` 置空并在结束时恢复，即使调用前进程里是占位 DSN 也仍为内存模式并通过。演练不得对 `k12`、`k12_trial`、`postgres` 或名称含 `k12-trial-postgres` 的容器动手；未指定容器时只接受恰好一个 `:端口->5432/tcp`。证据是本文件、`progress.csv` 的 ENG-02，以及下面的命令。
- 已改文件及原因：三个内存 HTTP 测试文件隔离环境变量并加回归断言。两个演练脚本补充库名与容器校验。`progress.csv` 导入 133 项并追加 ENG-01、ENG-02、ENG-03、OPS-01、OPS-02。`00-index.md` 增加相对链接。`CHANGELOG.md` 只补已合入的 PR #158 至 PR #161。`progress.md` 更新总览。未改 `docs/implementation-matrix.md` 与 `docs/WAIVERS.md`。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。无数据迁移，无正式启动行为变更。G0 不声称业务路径已开工。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。无 `K12_PG_DSN` 时 `python -m unittest tests.test_ai_channel_http tests.test_branding_http tests.test_ai_slots tests.test_drill_joint_restore tests.test_drill_trial_pack -v` 退出码 0，41 项里 40 通过、1 跳过（联合恢复实跑因未设 DSN 跳过）。占位 DSN（`127.0.0.1:1`，库名 `k12_not_used`）下同一组去掉实跑用例，退出码 0，40 项通过。隔离容器 `k12-m00b-pg` 使用 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m00b_scratch`，并有 `postgres` 角色供演练脚本的本地 `psql` 使用。`python -m unittest discover -s tests -v` 退出码 0，Ran 983 tests，OK（983 通过、0 失败、0 跳过）。原 5 项 `test_probe_skips_the_network_until_configured`、`test_teacher_cannot_write_and_admin_text_is_public`、`test_logo_magic_rejects_svg_and_oversize_and_restores`、`test_production_without_a_config_key_starts_and_refuses_a_new_key`、`test_http_save_returns_only_the_hint_and_the_audit_omits_the_key` 均为 ok。测完 `docker rm -f k12-m00b-pg`，容器已不在。无 `K12_PG_DSN`、`K12_CHECK_PORT=8776` 时 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。其中 `python scripts/check_logging.py`、`python scripts/check_boundaries.py`、`python scripts/smoke_docs.py`、`python -m unittest discover -s tests -v` 均为退出码 0。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。`apps/web` 的 `npm test` 退出码 0，35 个文件、161 项通过。`python scripts/export_openapi.py` 退出码 0，工作区 OpenAPI 内容无差异。`python scripts/check_api_types.py` 退出码 0，输出 `api types match`。本段写入后 `git diff --check` 退出码 0，`python scripts/smoke_docs.py` 退出码 0（`SMOKE PASS`）。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。宿主端口 8765 的 LISTENING 数为 0。
- 未验证及阻塞：G2 未合入，G3 未通过。机构未对 DEC-01、02、04、05、06 签字。试用容器、试用库 `k12_trial`、本地库 `k12`、`.env.trial`、端口 8765 与三个 git tag 本批不改。显式传入不含 `k12-trial-postgres` 的容器 ID 时，脚本不再询问 Docker 名称。M01-A、OPS-01、OPS-02 未开始。CI 四项在开 PR 后另记。
- 指标对比：无。M03 冷暖基线未采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-13 行仍授权 M00～M03。`docs/WAIVERS.md` 仍无豁免。
- 回滚或关闭办法：不合并本分支。不移动 git tag，不重建试用容器，不改 `.env.trial`。
- 下一个最小可执行任务：M01-A。P0-01 切卷上下文隔离、P0-02 异常页受控唯一页码，以及前端失败态不渲染假零。当前未开始。

### M01-A

- 阶段与需求编号：M01-A。P0-01 切卷防串写、P0-02 异常页受控唯一页码、ENG-03 首页读取失败不渲染假零与不误弹旧确认区。只改前端和本批台账。不改后端业务接口，不新增迁移。迁移仍是 V001–V030。
- 实际基线与分支：父提交 `9c02f43625f49db49ddb59bedb605d874237ea14`（PR #162 合入 main）。分支 `fix/m01a-grade-switch-relocate-and-error-state`。本段写回时提交尚未产生，因此不写本批 SHA。提交后 SHA 就是包含本文件的那一次提交。
- 复现、预期和证据路径：修复生产代码前，在 `apps/web` 运行 `npm test -- tests/m01a_grade_and_error.test.jsx`。vitest 5.1.1，退出码 1。13 项里 10 失败、3 通过。开始 2026-12-13 23:17:07，耗时 1.34 秒。当时通过的三项是：切回 A 后迟到的 B 审查不覆盖 A；development 会话仍允许时保留旧确认区；development 关闭旧确认区时不显示。失败现象记在这里，修复后的测试断言已经改成目标行为，没有保留「错误依旧存在」的断言。P0-01 挂起 B 的 `/review` 时，页面仍有「甲卷题干-唯一」「确认采纳」「已确认 0 / 1」，照片列纸卷号已经是 #B。P0-01 中 B 读取失败时，甲卷题干还在，批改侧栏出现字面 Failed to fetch。P0-01 中 A 采用后的刷新迟到返回时，乙卷页面仍出现甲卷题干。批量确认弹窗打开时切卷，`aria-label=确认采用` 的对话框仍在。改判草稿打开时切卷，`aria-label=评语` 仍在。P0-02 在 `mismatch_pages` 只有 2 且未触碰下拉时，实际 PUT 是 `/api/practice/papers/paper-m/pages/1/intake?located_by=manual&replace=true`。`mismatch_pages` 为 2 和 3 且未选页时，下拉值是 2 而不是空。`mismatch_pages` 从 1 和 3 变成只剩 3 时，未修复代码会把下拉跳到剩余项；该条断言后来改成目标行为：只剩一页必须自动选中，读图期间原选页失效则不发 PUT。`preparePhoto` 期间切到 B 时，PUT 仍打到 `/api/practice/papers/A/pages/1/intake?located_by=manual&replace=true`。ENG-03 在初始加载抛出 TypeError Failed to fetch 且 session 为 null 时，页面出现两次 Failed to fetch，并出现「全部 (0)」「可出卷 (0)」「待核验 (0)」「组卷篮 (0 题)」和标题「确认」。预期是旧卷题干和打错 paperId 的写请求都是 0，唯一异常页自动选中，多页未选中不上传，首页失败只显示中文错误和重新加载。证据是 `apps/web/tests/m01a_grade_and_error.test.jsx` 和本文件。
- 已改文件及原因：`apps/web/src/grading_hub.jsx` 与 `apps/web/src/routes.jsx` 给 GradePage 加上当前 paperId 作为 key。`apps/web/src/grade_page.jsx` 在同一节点不换 key 时也清空旧卷，并用请求代次丢掉迟到的读和写；异常页下拉与 PUT 使用同一个受控页码；读图之后、PUT 之前再次核对纸卷、代次和异常页。有未保存草稿或批量预览时，切卷先询问；jsdom 的 confirm 未实现并返回 undefined 时视为放弃草稿并继续切换，真实浏览器返回 false 时留在当前卷。`apps/web/src/teacher_page.jsx` 只在 session 已载入且未关闭旧确认区时显示旧确认区；题库读取失败显示中文错误和重新加载，不显示假零计数，并禁用出卷与发放。`apps/web/tests/m01a_grade_and_error.test.jsx` 锁定上述目标行为。未改 `grade_photos.jsx` 的逻辑，只在批改页用 key 清空照片状态。未改 `paper_loop.js`、后端、迁移、锁文件和 `scripts/check*`。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。无数据迁移。已发出的卷不改。G0 已开工，范围是老师可见的批改台与首页。G1 未完成。G2 未合入。G3 未通过。DEC-01、02、04、05、06 未签字。DEC-03 仍是已记录的同意。M-14 与 issue #47 仍打开。本批没有调用 GitHub Issues API。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。`apps/web` 的 `npm test` 退出码 0，36 个文件、174 项通过，开始 2026-12-13 23:24:43，耗时 15.95 秒。其中 `tests/m01a_grade_and_error.test.jsx` 13 项通过。`apps/web` 的 `npm run build` 退出码 0，vite 6.4.6，built in 1.97s。dist 被 gitignore，不提交。无头 Edge 在临时内存服务 `127.0.0.1:8788` 上走查，桌面 1440×900 与移动 390×844。`/grading` 切到另一张卷后，照片列出现新卷短号。`/papers/{id}/grade` 在识别结果 `mismatch_pages` 为 1 时，下拉值是 1、选项是「第 1 页」、重新定位输入未禁用。首页拦截 `/api/catalog` 后出现「无法连接到服务」和「重新加载」，页面正文没有 Failed to fetch，也没有「可出卷 (」或「待核验 (」。解除拦截并点击重新加载后出现「可出卷」。两档宽度的 scrollWidth 都不大于 clientWidth。没有 CSP 违规事件，没有未捕获页面异常。浏览器日志有既有 Permissions-Policy 的 interest-cohort 未识别提示，以及拦截目录请求时的 net::ERR_FAILED。这不是新的页面脚本错误。临时进程已停，临时脚本已删。无 K12_PG_DSN、K12_CHECK_PORT=8776 时 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。同一次输出里 `python scripts/check_logging.py`、`python scripts/check_boundaries.py`、`python scripts/smoke_docs.py` 与 `python -m unittest discover -s tests -v` 均为退出码 0。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。本句写入后 `git diff --check` 与 `python scripts/smoke_docs.py` 退出码 0。
- 未验证及阻塞：G2 未合入，G3 未通过。V01 的后端同图与跨学生归属留到 M01-B 的 P0-03 与 D01。真机 8443、试用容器、试用库 k12_trial、本地库 k12、`.env.trial`、端口 8765 与三个 git tag 本批不改。机构未对 DEC-01、02、04、05、06 签字。CI 四项在开 PR 后另记。
- 指标对比：无。M03 冷暖基线未采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-13 行仍授权 M00～M03。`docs/WAIVERS.md` 仍无豁免。
- 回滚或关闭办法：不合并本分支。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12 与端口 8765。
- 下一个最小可执行任务：M01-B。P0-03 同图幂等与跨学生归属待核，以及 D01 禁止正式纸卷无图手评。当前未开始。
