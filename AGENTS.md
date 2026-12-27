# AGENTS.md

本文只做指针，不复制规格正文。冲突时优先级：用户当场的明确指示 > [RULES.md](RULES.md) > [ARCHITECTURE.md](ARCHITECTURE.md) > [PRD.md](PRD.md) > 历史草案。

## 一句话

- 产品：机构老师用网页备课上课，把已核验的题发给学生、收回纸卷、确认 AI 建议，再按错题安排巩固。
- 现在做什么：先看 [PRD 的现行需求](PRD.md#current)，再看 [学习闭环](docs/exec-plans/active/n01-review-2026-12-27/06-learning-loop.md) 的批次表。
- 范围外：学生在线作答、可登录的家长周报、可编辑 PPT、iOS、跨机构。安卓和桌面壳暂不立项，见 ADR 0055。只读门户是 `/share/{token}`，不建家长账号。见 [PRD.md](PRD.md) 的范围外。

## 开工前必读

- 下面的「强制项」
- [RULES.md](RULES.md) 禁止清单
- [RULES.md](RULES.md) Definition of Done

## 强制项（MUST）

编号来自 project-essentials 的 MANDATORY.md，正文不抄到这里。

- 档位：长期。依据方案 1.1 的长期信号选定。见 [docs/adr/0001-long-lived-tier.md](docs/adr/0001-long-lived-tier.md)。
- 条件：[D] 存真实用户数据：是。[P] 别人能访问：是。
- 本档 MUST：M-01 版本控制且 main 只经 PR；M-02 一条命令能跑且 CI 在干净环境跑通；M-03 密钥不进仓库；M-04 结构化日志加请求 ID；M-05 不吞错；M-06 core 单测、契约、回归、少量端到端；M-07 独立审查，敏感改动要人审；M-08 CI 且为必需检查；M-09 锁文件；M-12 架构文档与代码同 PR；M-13 版本号与回滚。
- 条件 MUST：[D] M-11 数据安全；[P] M-10 安全基础 8 条，以及 M-14 健康检查与错误上报。
- 本档 SHOULD：M-15 无障碍。ASVS L1 自查是 SHOULD，不拦发布。
- 红线：R-1 密钥不进仓库也不进日志；R-2 不对真实数据做没有备份的不可逆操作；R-3 不编造测试或检查结果。
- 全量检查：Windows 用 `powershell -ExecutionPolicy Bypass -File scripts/check.ps1`。干净环境用 `bash scripts/check`。退出码非 0 就是未满足。
- 豁免：只认用户原话，记在 [docs/WAIVERS.md](docs/WAIVERS.md)，并另写一条 ADR。R-1 到 R-3 不能豁免。
- 关口：开工前 G0；说完成前 G1；合入前 G2；发布前 G3。每项只写 PASS（附证据）/ FAIL / WAIVED / N/A。哪个阶段拦什么，见 [ARCHITECTURE.md](ARCHITECTURE.md) 的「关口」。合成数据上的第一条路径，不被尚未存在的服务或数据库挡住。真实学生试用前才要求运行时安全验证，以及数据库和文件的联合恢复。
- **某一关适用的 MUST 是 FAIL：报告「未满足：M-xx」和补法，不说完成，不合入，不发布。** 门禁表里任一 MUST 写成 FAIL 时，先看它是不是这一关适用的项。

## 按任务类型读哪些节

| 任务类型 | 先读 |
| --- | --- |
| 改界面，不改规则 | [DESIGN.md](DESIGN.md)；ARCHITECTURE 的依赖规则 |
| 改业务规则 | PRD 里对应的 US 和 AC；ARCHITECTURE 的不变量 R1–R6 |
| 备课、知识库、题目标注、错题巩固、课前课后闭环和互动课件（N07–N16） | [PRD 的现行需求](PRD.md#current)；ARCHITECTURE 末尾「备课、知识库、题库和错题怎么连」；[学习闭环](docs/exec-plans/active/n01-review-2026-12-27/06-learning-loop.md) |
| 加适配器或换模型 | ARCHITECTURE 的端口；[docs/adr/0005-analysis-ports.md](docs/adr/0005-analysis-ports.md) |
| 识别建议 | [docs/adr/0045-ai-suggestions.md](docs/adr/0045-ai-suggestions.md)。运行步骤见 [docs/ops/ai.md](docs/ops/ai.md)。测试和 CI 只用 mock |
| 排查 bug | 先按 request_id 看日志，命令见下；再读 ARCHITECTURE 的运行日志 |
| 第一段：网页核验、出卷、确认 | [docs/exec-plans/active/rational-number-loop.md](docs/exec-plans/active/rational-number-loop.md)。该计划停在 main `aa629cd`。其后的草稿导入和 ADR 0016 已在 main。产品顺序见 [docs/adr/0015-publication-and-practice.md](docs/adr/0015-publication-and-practice.md) |
| 登录、授权和审计 | [docs/exec-plans/active/identity-and-audit.md](docs/exec-plans/active/identity-and-audit.md)。`PHASE_SLICES` 含 identity。会话见 [docs/adr/0025-roles-and-session.md](docs/adr/0025-roles-and-session.md)。库见 [docs/adr/0028-postgres-and-memory.md](docs/adr/0028-postgres-and-memory.md) |
| 拍卷 | 手机浏览器拍照，步骤见 [docs/ops/intake.md](docs/ops/intake.md)。PRD 的 US-03、AC-03。安卓暂不立项 |
| 桌面壳 | [docs/adr/0055-web-first-and-lan-print-agent.md](docs/adr/0055-web-first-and-lan-print-agent.md)。Windows 端统一走网页端，放弃打包桌面壳。打印演进走机构单主机轻量打印代理，当前暂缓。0011 原文不改，文末有 2026-12-06 修订 |
| 改门禁或 `scripts/check*` | 停下问人。读 [docs/gates/HOW-TO-FIX.md](docs/gates/HOW-TO-FIX.md) |
| 补测试 | ARCHITECTURE 的测试策略；对应 AC |
| 查一条 ADR 的状态 | [docs/adr/README.md](docs/adr/README.md)。状态是 proposed、accepted 或 superseded |
| 看六个切片做到哪 | [docs/implementation-matrix.md](docs/implementation-matrix.md)。改了实现程度就更新这一张表 |
| 第一条功能 | 同上。第一段合成闭环的计划停在 `aa629cd`。题目草稿、答案草稿和 ADR 0016 已在其后的 main |
| 第一次连接 PostgreSQL | ADR 0012 和 [docs/adr/0028-postgres-and-memory.md](docs/adr/0028-postgres-and-memory.md)。这次有行要写的是 identity 和审计，迁移见 [docs/adr/0029-sql-migrations.md](docs/adr/0029-sql-migrations.md)。题目表见 [docs/adr/0013-draft-and-geometry.md](docs/adr/0013-draft-and-geometry.md)。答案表见 [docs/adr/0014-answer-versions.md](docs/adr/0014-answer-versions.md)。发布、知识点和多题练习见 [docs/adr/0015-publication-and-practice.md](docs/adr/0015-publication-and-practice.md)。解题方法和错因见 [docs/adr/0016-knowledge-and-methods.md](docs/adr/0016-knowledge-and-methods.md)。没有行的表不建。不用 SQLite |
| 学情保留和删除 | [docs/adr/0020-learning-data-retention.md](docs/adr/0020-learning-data-retention.md)。不写天数。US-12 物理清理已落地，入口在管理员数据治理 |
| 真实阶段前的集成验证 | [docs/adr/0021-integration-proof.md](docs/adr/0021-integration-proof.md)。PostgreSQL 适配器、文件存储和真实老师登录要同一次走完 AC-01、AC-02、AC-04。这一步不连接数据库 |
| 中文字体 | [docs/adr/0022-cjk-font-license.md](docs/adr/0022-cjk-font-license.md) 记下 OFL 不在允许名单。[docs/adr/0024-system-kaiti.md](docs/adr/0024-system-kaiti.md) 的修订：卷面印完整题干，字体由部署环境提供，缺字体显式报错。字体文件不进仓库 |
| 网页 API 类型 | [docs/adr/0023-openapi-types.md](docs/adr/0023-openapi-types.md)。默认进程关闭 OpenAPI。类型由 `scripts/check_api_types.py` 核对 |

## 命令

当次退出码以终端为准。远端结果看 [Actions 的 check](https://github.com/wisdom-km/k12-qbank/actions)。已经写下来的运行留在 [docs/evidence/](docs/evidence/)。

| 做什么 | 命令 |
| --- | --- |
| 安装 | `python -m pip install -r requirements.txt`，然后 `npm ci --prefix apps/web` 和 `npm run build --prefix apps/web` |
| 类型检查 | 未落地 |
| 查看骨架状态 | `python scripts/status.py` |
| 文档冒烟 | `python scripts/smoke_docs.py` |
| 最小 core 测试 | `python -m unittest discover -s tests -v` |
| 页面测试 | `npm test --prefix apps/web` |
| 边界、相对导入和阶段范围 | `python scripts/check_boundaries.py`。允许的业务切片是 `scripts/check.conf` 的 `PHASE_SLICES`，当前 `catalog practice identity knowledge ai`。空白配置回落 `catalog practice`。非空环境变量同名时覆盖 |
| 日志规则 | `python scripts/check_logging.py` |
| 文件备份演练 | `python scripts/drill_backup.py`。夹具记录在 `docs/evidence/backup-drill-2026-11-14.md`，不是正式数据 |
| 全量检查 | `powershell -ExecutionPolicy Bypass -File scripts/check.ps1` |
| 干净环境检查 | `bash scripts/check`。GitHub Actions 的 job 名是 `check`。另一个 job `review-import` 安装核对页 main，用合成页导入两份草稿 |
| 看日志 | 在该次 HTTP 进程的标准输出里搜 `request_id` |

`python scripts/status.py` 不启动教学服务。

## 禁止事项摘要

见 RULES 禁止清单。摘要：不把密钥写入仓库或日志；不吞错；不绕过门禁；不在界面里放行 R1–R6；不把 AI 建议写成老师结论；不扩大已确认范围；不编造测试结果。

## 完成标准

见 RULES 的 DoD。说完成之前跑全量检查，并留下命令和退出码。

## 何时停下问人

规格和方案 1.1 冲突；要改门禁；要花钱调用模型；要动真实学生数据；DEC-01、DEC-02、DEC-04、DEC-05、DEC-06 仍待机构确认，却必须替机构做决定；缺了端口契约。DEC-03 已有同意记录。真实模型调用仍按 A-09 和 ADR 0045。

## 容易误导

`catalog` 和 `practice` 在合成数据上出卷并确认。本机 HTTP 使用 FastAPI，页面使用 React，见 [docs/adr/0012-adopt-stack.md](docs/adr/0012-adopt-stack.md)。不设置 `K12_PG_DSN` 时不连接数据库；设置后连接并迁移。HTTP 上的老师来自会话 cookie。页面路径是 `/login`、`/today`、`/`、`/intake`、`/grading`、`/papers/{paper_id}/grade`、`/admin`、`/account`、`/settings`、`/analytics`、`/students`、`/students/{student_id}`、`/reports`、`/reports/{student_id}`、`/roster`、`/mistakes`、`/knowledge`、`/teaching`、`/teaching/sessions/{session_id}/present`、`/student` 和 `/share/{token}`。安卓界面仍未选定，见 [docs/adr/0010-stack-and-deploy.md](docs/adr/0010-stack-and-deploy.md)。

契约是 `k12-question-draft` 第 1 版和 `k12-answer-draft` 第 1 版。契约文件有 `$id` 和 `version`，草稿有 `schema_version`。未知版本仍是 `not_draft`，说明里写出收到的版本。见 [docs/adr/0018-schema-version.md](docs/adr/0018-schema-version.md)。核对页 `contracts/` 复制的是这里的同一份 JSON Schema。导入失败的 `code` 是 `not_draft` 或 `answer_conflict`，说明里带字段。核对页写入前的同一类失败是 `CONTRACT`。两边的失败都有 `code`、`message`、`request_id`。草稿不能出卷。

核对页写出的 `.questions.json` 用 `import_question_draft` 直接保存。形状先过 `backend/catalog/contracts/` 的 JSON Schema，见 [docs/adr/0017-contract-schema.md](docs/adr/0017-contract-schema.md)。不要再设计一套题目 JSON。题目表见 [docs/adr/0013-draft-and-geometry.md](docs/adr/0013-draft-and-geometry.md)。OCR 答案在 `{题干文件名}.answers/` 里，一份文件一条答案，用 `import_answer_draft` 直接保存。不要再设计一套答案 JSON。答案表见 [docs/adr/0014-answer-versions.md](docs/adr/0014-answer-versions.md)。扫描件和模型候选不要拆成两套表。知识点和解题方法是目录，错因只作建议，见 [docs/adr/0016-knowledge-and-methods.md](docs/adr/0016-knowledge-and-methods.md)。不要把错因写进题目行，也不要让分析用例新建目录行。第一次有真实行写入 PostgreSQL 时才建表。

第一段合成闭环停在 `aa629cd`。题目草稿、OCR 答案导入和 ADR 0016 已在其后的 main。`PHASE_SLICES` 现为 `catalog practice identity knowledge ai`。knowledge 的 V028 PostgreSQL 四表已落地，见 [docs/exec-plans/active/knowledge-slice.md](docs/exec-plans/active/knowledge-slice.md)。US-12 学情物理清理已落地。迁移已到 V041，V031–V041 的内容见 CHANGELOG。`ai` 是识别建议切片，见 [docs/adr/0045-ai-suggestions.md](docs/adr/0045-ai-suggestions.md)。`analysis`、`delivery` 仍不建。不要一次建满六个切片，不要建安卓工程，不要打包桌面。Electron 不是退路。ADR 0011 仍是提议。登录和审计见 ADR 0025 到 0031。
