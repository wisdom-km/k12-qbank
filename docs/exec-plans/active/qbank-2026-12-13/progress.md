# 持续进度与交接台账

「R1 到 R6 只在服务端用例里执行。AI 建议不是老师结论。旧卷保存发卷时的版本。」

## 授权范围

授权范围 = M00～M07（见 [docs/approvals.md](../../../approvals.md) 2026-12-13、2026-12-14、2026-12-15、2026-12-16 与 2026-12-17 记录）。这一句的上限写于 M07。M08 的授权在同段后文。M00～M03 编码批次已收口。M04 已授权并已合入。M04-A 已合入（8ee2597cd1e592a2cda1ede143f22cb2cf9dd040），M04-B 已合入（e5ee63d9ce0889152ef50c3b16dd3a0b0cf6eb70），M04-C 已合入（52bb20c151c752c175cddebff2734ee03372db59）。2026-12-15 授权按 M05-A → M05-B → M05-C 推进。M05-A 已合入（9661624846c9cb3493574b8596f2bed2789e8d28）。M05-B 已合入（b8ed899e37f565cae86ac6a8e876205e290718d4）。M05-C 已合入（48e87e6be08536e0c1ad7cfbba4150049109448b，PR #177）。2026-12-16 授权按 M06-A → M06-B → M06-C 推进。M06-A 已合入（8b2473cd69f2ce9f0627660c17cfd4f122537df0，PR #178）。M06-B 已合入（91a588a81de956dd514c4f29a7a177fd8cf626b7，PR #179）。M06-C 已合入（c6c8a4e3c4924f931c888074a743be36a5a81184，PR #180）。2026-12-17 授权按 M07-A → M07-B → M07-C 推进。M07-A 已合入（b40aae569e8f7c92a53593e4ec54fe32a8da2e32，PR #181）。M07-B 已合入（37af3373c76f48367845051391aeb9315857535f，PR #182）。本批是 M07-C，待合入。M08 仍未获编码授权。该句写于 M07-C。2026-12-17 已另行授权 M08，按 M08-A → M08-B 推进。当前批次是 M08-A，待合入。M08-B 未实施。该句写于 M08-A。其后 PR #184 已普通合并入 main `4320de9616a5507342c34211d61b82affac1f31e`。当前批次是 M08-B，纯文档，待合入。真机实操与 G3 仍待人工签收。不修改 [docs/WAIVERS.md](../../../WAIVERS.md)（无豁免）。DEC-01、02、04、05、06 与 G3 状态不因本批改变。

开发状态只说明这一批做到哪。G0、G1、G2、G3 按 ARCHITECTURE.md「关口」单独填写。文档立档不是业务完成，也不是合入或对外发布。

## 阶段与拆批总览

| 批次 | 范围 | 开发状态 | G0 开工 | G1 完成 | G2 合入 | G3 发布 |
| --- | --- | --- | --- | --- | --- | --- |
| M00-A | 2026-12-13 规格立档、审批登记与持续进度台账 | 已合入（PR #161，2d7b9df103a9b10a20cad90fbad421d62be2584c） | 不声称业务路径已开工 | 未完成 | 已合入 | 未通过 |
| M00-B | 5 项独立 PG 测试身份隔离修复 + 联合恢复/演练脚本目标实例唯一校验 + 基线证据 | 已合入（PR #162，9c02f43625f49db49ddb59bedb605d874237ea14） | 不声称业务路径已开工 | 未完成 | 已合入 | 未通过 |
| M01-A | P0-01 切卷上下文隔离 + P0-02 异常页受控唯一页码 + 前端失败态不渲染假零 | 已合入（PR #163，329e413252f6203e633f8d53fd72145163bf8200） | 已开工（老师可见的批改台与首页） | 未完成 | 已合入 | 未通过 |
| M01-B | P0-03 同图幂等与跨学生归属待核 + D01 禁止正式纸卷无图手评 | 已合入（PR #164，f7f7b11a67a108e32a518391d09e09721686178f） | 已开工（收卷归属与正式结论门禁） | 未完成 | 已合入 | 未通过 |
| M01-C | P0-04 批量确认精确预览整组原子校验 + P0-05 期望修订与操作标识防旧重放 + P0-06 换图独立持久待复核 | 已合入（PR #165，3bde591ecf15dc65b92ce6d9675c8627ba23b9d1） | 已开工（批改结论并发、批量预览与换图待复核） | 未完成 | 已合入 | 未通过 |
| M02-A | P0-07 批量出卷按人保成功/查未知/补失败 + P1-08 新增学生成功与刷新拆分 + P0-09 名册预演文件不可变绑定 | 已合入（PR #166，460e155b3d6d80a37607f816950ccd7a724f9c38） | 已开工（批量出卷、新增学生、名册导入） | 未完成 | 已合入 | 未通过 |
| M02-B | P0-10 家长/对外报告与旧分享收口（未批完不报满分、无评语不画伪六维） + P1-11 统计口径字典对齐 | 已合入（PR #167，fd201ec31f91ae79468734cc832210eada492967） | 已开工（学习报告、旧分享、PDF 与班级统计口径） | 未完成 | 已合入 | 未通过 |
| M03 | PERF-01～08。M03-A 做 PERF-01、PERF-02、PERF-03。M03-B 做 PERF-04、PERF-05、PERF-06、PERF-07、PERF-08 | 已合入。M03-A 已合入（PR #168，e466bd203e027428bcdada95126d0267f718dd0d）。M03-B 已合入（PR #169，449eb09ed6ab67873c7672313a212e8aaa978b4c）。整行 M03 编码批次已收口。 | 已开工（班级统计、学情与纸卷列表）。M03-B 已开工（索引决策、组卷草稿、分段计时与综合回归） | 未完成 | 已合入。M03-A 已合入。M03-B 已合入。 | 未通过 |
| M04 | M04-A 数据合同、V033 与知识库后端 API。M04-B 左树右编、离线 KaTeX 与七上「有理数」知识包。M04-C OCR/AI 草稿箱与左图右文核验工作台 | M04-A 已合入（8ee2597cd1e592a2cda1ede143f22cb2cf9dd040）。M04-B 已合入（e5ee63d9ce0889152ef50c3b16dd3a0b0cf6eb70）。M04-C 已合入（52bb20c151c752c175cddebff2734ee03372db59） | 已开工（草稿箱与左图右文核验工作台） | 未完成 | 已合入 | 未通过 |
| M05 | M05-A 一级错题中心、独立错因与原题订正/新题独立验证。M05-B 个性化组题与共同加个性发卷。M05-C L1–L5 掌握度、新六维能力与固定发布版报告 | M05-A 已合入（9661624846c9cb3493574b8596f2bed2789e8d28），M05-B 已合入（b8ed899e37f565cae86ac6a8e876205e290718d4），M05-C 已合入（48e87e6be08536e0c1ad7cfbba4150049109448b） | 已开工（掌握度、新六维与固定发布版报告） | 未完成 | 已合入 | 未通过 |
| M06 | M06-A 备课教案、课程小班、课次与课堂练习。M06-B 同窗口课堂内置演示与公开安全投影。M06-C 互动数轴/绝对值组件与临时板书恢复 | M06-A 已合入（8b2473cd69f2ce9f0627660c17cfd4f122537df0）。M06-B 已合入（91a588a81de956dd514c4f29a7a177fd8cf626b7）。M06-C 已合入（c6c8a4e3c4924f931c888074a743be36a5a81184） | 已开工（课堂互动数轴与绝对值、画笔白板与课后板书恢复） | 未完成 | 已合入 | 未通过 |
| M07 | M07-A 学生账号、门户授权与复习调度后端。M07-B 统一学生网页。M07-C 管理端学生账号、教师端门户开关与共用设备退出 | M07-A 已合入（b40aae569e8f7c92a53593e4ec54fe32a8da2e32）。M07-B 已合入（37af3373c76f48367845051391aeb9315857535f）。M07-C 已合入（4ce80f6bd1a6f678d059d5f14475b32d679ba82d） | 已开工（管理端学生账号、教师端门户开关与共用设备退出） | 未完成 | 已合入 | 未通过 |
| M08 | M08-A 五人一课两轮、多班可比范围、V08 与 V09 的自动化验收，以及 V001–V039 空库演练。M08-B 是变更日志、自动化验收总表和真机签收手册 | M08-A 已合入（4320de9616a5507342c34211d61b82affac1f31e）。M08-B 待合入 | 已开工（自动化验收已进 main。本批只写文档） | 未完成。真机与机构签字待人工签收 | M08-A 已合入。M08-B 未合入 | 未通过 |

总览表在 PR #161 合入后按 main `2d7b9df103a9b10a20cad90fbad421d62be2584c` 更新。M00-A 交接正文保留合入前的记录。PR #162 已合入 main `9c02f43625f49db49ddb59bedb605d874237ea14`。M00-B 交接正文保留合入前的记录。PR #163 已合入 main `329e413252f6203e633f8d53fd72145163bf8200`。M01-A 交接正文保留合入前的记录。PR #164 已合入 main `f7f7b11a67a108e32a518391d09e09721686178f`。M01-B 交接正文保留合入前的记录。PR #165 已合入 main `3bde591ecf15dc65b92ce6d9675c8627ba23b9d1`。M01-C 交接正文保留合入前的记录。PR #166 已合入 main `460e155b3d6d80a37607f816950ccd7a724f9c38`。M02-A 交接正文保留合入前的记录。M02-B 已合入 main `fd201ec31f91ae79468734cc832210eada492967`（PR #167）。M02-B 交接正文保留合入前的记录。当前批次是 M03-A。PERF-01、PERF-02、PERF-03 已实测，待合入。PERF-04、PERF-05、PERF-06、PERF-07、PERF-08 仍未开始。修复前复现保留在下方。133 项运行台账见 [progress.csv](progress.csv)。PR #168 已普通合并入 main `e466bd203e027428bcdada95126d0267f718dd0d`。M03-A 进入 main。M03-B 已实测 PERF-04 至 PERF-08，待合入。整行 M03 未完成。PR #169 已普通合并入 main `449eb09ed6ab67873c7672313a212e8aaa978b4c`。M03-B 进入 main。M03-A 与 M03-B 均已合入，整行 M03 编码批次已收口。M03-A 与 M03-B 交接正文保留合入前的记录。G1 未完成。G3 未通过。PR #170 已普通合并入 main `647584d2de01a46de3c6850ed462266b967a0f5e`。PR #171 已普通合并入 main `c56fc7578080a99ea461804e750f55be0687e303`。收卷列表补丁进入 main。2026-12-14 授权扩展到 M04。当前批次是 M04-A。M05～M08 仍待后续授权。PR #172 已普通合并入 main `8ee2597cd1e592a2cda1ede143f22cb2cf9dd040`。M04-A 进入 main。M04-A 交接正文保留合入前的记录。当前批次是 M04-B，待合入。M04-C 未开始。PR #173 已普通合并入 main `e5ee63d9ce0889152ef50c3b16dd3a0b0cf6eb70`。M04-B 进入 main。M04-B 交接正文保留合入前的记录。当前批次是 M04-C，待合入。不启动 M05。PR #174 已普通合并入 main `52bb20c151c752c175cddebff2734ee03372db59`。M04-C 进入 main。M04-C 交接正文保留合入前的记录。2026-12-15 授权开启 M05。当前批次是 M05-A，待合入。M05-B 与 M05-C 已授权、未实施。M06～M08 仍待后续授权。PR #175 已普通合并入 main `9661624846c9cb3493574b8596f2bed2789e8d28`。M05-A 进入 main。M05-A 交接正文保留合入前的记录。当前批次是 M05-B，待合入。M05-C 已授权、未实施。M06～M08 仍待后续授权。PR #176 已普通合并入 main `b8ed899e37f565cae86ac6a8e876205e290718d4`。M05-B 进入 main。M05-B 交接正文保留合入前的记录。当前批次是 M05-C，待合入。M06～M08 仍待后续授权。PR #177 已普通合并入 main `48e87e6be08536e0c1ad7cfbba4150049109448b`。M05-C 进入 main。M05-C 交接正文保留合入前的记录。2026-12-16 授权开启 M06。当前批次是 M06-A，待合入。M06-B 与 M06-C 已授权、未实施。M07～M08 仍待后续授权。PR #178 已普通合并入 main `8b2473cd69f2ce9f0627660c17cfd4f122537df0`。M06-A 进入 main。M06-A 交接正文保留合入前的记录。当前批次是 M06-B，待合入。M06-C 已授权、未实施。M07～M08 仍待后续授权。PR #179 已普通合并入 main `91a588a81de956dd514c4f29a7a177fd8cf626b7`。M06-B 进入 main。M06-B 交接正文保留合入前的记录。当前批次是 M06-C，待合入。M07～M08 仍待后续授权。PR #180 已普通合并入 main `c6c8a4e3c4924f931c888074a743be36a5a81184`。M06-C 进入 main。M06-C 交接正文保留合入前的记录。2026-12-17 授权开启 M07。当前批次是 M07-A，待合入。M07-B 与 M07-C 已授权、未实施。M08 仍未获编码授权。PR #181 已普通合并入 main `b40aae569e8f7c92a53593e4ec54fe32a8da2e32`。M07-A 进入 main。M07-A 交接正文保留合入前的记录。当前批次是 M07-B，待合入。M07-C 已授权、未实施。M08 仍未获编码授权。PR #182 已普通合并入 main `37af3373c76f48367845051391aeb9315857535f`。M07-B 进入 main。M07-B 交接正文保留合入前的记录。当前批次是 M07-C，待合入。M08 仍未获编码授权。PR #183 已普通合并入 main `4ce80f6bd1a6f678d059d5f14475b32d679ba82d`。M07-C 进入 main。M07-C 交接正文保留合入前的记录。2026-12-17 授权开启 M08，按 M08-A → M08-B 推进。当前批次是 M08-A，待合入。M08-B 未实施。本授权不替代机构对 DEC-01、02、04、05、06 的签字，不构成对外发布（G3）放行。PR #184 已普通合并入 main `4320de9616a5507342c34211d61b82affac1f31e`。M08-A 进入 main。M08-A 交接正文保留合入前的记录。当前批次是 M08-B，纯文档，待合入。真机实操与机构签字未做。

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

### M01-B 修复前复现

修复生产代码前，在无 `K12_PG_DSN` 的环境下运行 `python -m unittest tests.test_m01b_intake_and_d01.MemoryIntakeOwnershipTest tests.test_m01b_intake_and_d01.MemoryPhotoGateTest tests.test_m01b_intake_and_d01.PgFilesAtomicWriteTest -v`。解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。退出码 1。13 项里 10 失败、3 通过。时间 2026-12-13T16:12:35Z，耗时 1.793 秒。当时通过的三项是：同页不同字节且 replace=false 返回 409 `page_already_received`；同页不同字节且 replace=true 替换并保留历史；收到该页照片后手评返回 200。失败现象如下。随后的测试断言锁定目标行为，不保留「错误依旧存在」的断言。

1. P0-03 同页同字节、replace=false：第二次上传 HTTP 409，正文 `{"code":"page_already_received","message":"page_already_received"}`，不是原 `intake_id`。
2. P0-03 同页同字节、replace=true：返回新的 `intake_id`（样例 `intake-23c0eeb8172a4b7bbb2794ac374ddf62` 不等于首次 `intake-7e197d81b4fb477487e4c3af1b0d587a`），并新写一行。
3. P0-03 同一照片字节手动传给另一名学生、同人另一卷、同卷另一页：`upload_intake` 返回 `Ok`，正文含新的 `intake_id`、`replaced: false`，静默归档。样例另一学生卷 `paper_id` `d76cacb1f9d243258a96ecc99fe92afe`，`file_id` `file-c6dd6afebea95c6e`。
4. D01 无图手评：`PUT .../decision` action=manual 返回 200，并写入 `teacher_decision`（`source` 为 `manual`，`decided_at` `2026-12-13T16:12:36Z`）。多页卷只收第 1 页时，第 2 页题同样返回 200。
5. PgFiles：`backend/practice/adapters/pg_files.py` 的 `_write_bytes` 固定使用 `path.with_suffix(".tmp")`。8 个线程同时写同一 `file_id` 时，5 次 `PermissionError(13, '另一个程序正在使用此文件，进程无法访问。')`。

### M01-B

- 阶段与需求编号：M01-B。P0-03 同页同字节幂等、跨学生/跨卷/错页同图归属拦截，PgFiles 并发原子落盘，D01 禁止正式纸卷在没有作答影像时写入正式结论。不新增数据库迁移，迁移仍是 V001–V030。不新增依赖。
- 实际基线与分支：父提交 `329e413252f6203e633f8d53fd72145163bf8200`（PR #163 合入 main）。分支 `fix/m01b-intake-ownership-idempotency-and-d01-photo-gate`。本段写回时提交尚未产生，因此不写本批 SHA。提交后 SHA 就是包含本文件的那一次提交。
- 复现、预期和证据路径：修复前的 10 项失败记在上一节。预期是同页同字节在 replace=false 和 replace=true 时都返回原 intake_id，并带 duplicate=true，不新增行、不重写文件、不触发新识别；同页不同字节且 replace=false 仍是 409 page_already_received，replace=true 才替换并保留历史；同一字节手动传到另一名学生、同人另一卷、同卷另一页都是 409 intake_ownership_conflict，响应和 WARN 不写对方姓名、学号、student_id 或无权卷号，被拒绝的请求不写目标页；两个线程同时把相同字节传到两张不同学生卷时恰好一次成功、一次 409，只留一条有效归属；临时文件名每次唯一，写入后核对字节数和 SHA-256，再原子替换；无收卷照片时 manual、adopt、revise 都是 409 intake_photo_required 且零写入，收到该页后手评 200；多页卷只收第 1 页时第 1 页可批，第 2 页仍拒绝。历史 teacher_decision 不自动删除、不回写。证据是 `tests/test_m01b_intake_and_d01.py`、`apps/web/tests/m01b_d01_and_intake.test.jsx` 和本文件。
- 已改文件及原因：`backend/practice/application/intake_photo.py` 把归属和同页预检放在 `store_bytes` 之前；同字节走幂等；跨归属返回 409，并写一条脱敏 WARN（event=intake_ownership_conflict，detail 只有 conflict_scope：other_student、other_paper 或 other_page）。`memory_intake.py` 与 `pg_intake.py` 增加 `find_active_by_checksum`，并在同一把锁或同一事务里复查；PostgreSQL 使用 `pg_advisory_xact_lock(hashtext('k12.intake.checksum'), hashtext(checksum))`。`pg_files.py` 的临时文件改为 `{file_id}.{8位hex}.tmp`，核对摘要后替换；Windows 上对同一目标的 `PermissionError` 最多再等 0.5 秒，仍失败则原样抛出；清理用 `unlink(missing_ok=True)`，不写空的 except pass。`decide.py` 在 `plan_decision` 之前拒绝该题页不在 received_pages 里的 manual、adopt、revise。`http_errors.py` 把上述两个新码映射为 409。`grade_page.jsx` 补中文错误码，缺图且尚无历史结论时禁用写入并提示「缺作答照片，请先收卷后再批改」。`intake_panel.jsx` 对 duplicate=true 和 intake_ownership_conflict 给出中文提示。合法批改夹具改为先上传每一未收页，且每页字节不同。`scripts/smoke_http.py` 的批改冒烟按页附加不同字节，避免和前面那张卷的同一张合成图冲突。规格与台账见 `docs/spec-changelog.md`、`docs/implementation-matrix.md`、本目录 `progress.csv` 与本文件。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。无数据迁移。已有缺图结论保持原样。G0 已开工，范围是老师可见的收卷归属与正式结论门禁。G1 未完成。G2 未合入。G3 未通过。DEC-01、02、04、05、06 未签字。DEC-03 仍是已记录的同意。M-14 与 issue #47 仍打开。本批没有调用 GitHub Issues API。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m01b-pg`（postgres:16-alpine，只绑定 127.0.0.1:55433，库 `k12_m01b_scratch`，trust 认证，DSN 无密码）上 `python -m unittest discover -s tests -v` 退出码 0，Ran 1001 tests in 146.697s，OK（1001 通过、0 失败、0 跳过）。测完 `docker rm -f k12-m01b-pg`，容器已不在。无 K12_PG_DSN 时同一命令退出码 0，Ran 1001 tests in 109.412s，OK (skipped=225)，即 776 通过、0 失败、225 跳过。`apps/web` 的 `npm test` 退出码 0，37 个文件、179 项通过，vitest 5.1.1，开始 2026-12-14 00:38:55，耗时 11.07 秒。`npm run build` 退出码 0，vite 6.4.6，built in 1.86s。dist 不提交。`python scripts/export_openapi.py` 退出码 0，`python scripts/check_api_types.py` 退出码 0（api types match），OpenAPI 与 api.types.ts 无内容差异。第一次 `scripts/check.ps1` 用了 PATH 上的 `G:\BaseWare\Anaconda\python.exe`（没有 uvicorn），并且当时清理临时文件写成了空的 except pass，退出码 1，RESULT: NOT MET（M-02、M-05、M-06）。修好这两处并把 k12-qbank 放在 PATH 最前后，`K12_CHECK_PORT=8776`、无 K12_PG_DSN 的第二次 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，RESULT: PASS。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出里 check_logging、check_boundaries、smoke_docs 与 unittest discover 均为退出码 0。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。交接正文写入后 `git diff --check`、`python scripts/smoke_docs.py`、`python scripts/check_boundaries.py` 与 `python scripts/check_logging.py` 退出码都是 0。
- 未验证及阻塞：G2 未合入，G3 未通过。M01-C 的 P0-04～06 未做。`adopt_confident` 未加这道缺图门禁，因为它只采纳已经从当前有效照片产生的建议。真机 8443、试用容器、试用库 k12_trial、本地库 k12、`.env.trial`、端口 8765 与三个 git tag 本批不改。本批没有做无头浏览器走查，批改台与上传提示由 vitest 锁定。机构未对 DEC-01、02、04、05、06 签字。CI 四项在开 PR 后另记。
- 指标对比：无。M03 冷暖基线未采样。
- 人工复核与批准位置：敏感改动需人工看过。归属拒绝的 HTTP 正文、前端文案和 WARN 不得出现对方姓名、学号、student_id 或无权查看的 paper_id；conflict_scope 只允许 other_student、other_paper、other_page。拒绝发生在写盘之前。正式结论门禁在服务端，缺图的 manual、adopt、revise 都不能写入。并发时同一 checksum 的事务锁保证至多一条有效归属。`docs/approvals.md` 2026-12-13 行仍授权 M00～M03。`docs/WAIVERS.md` 仍无豁免。
- 回滚或关闭办法：不合并本分支。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12 与端口 8765。
- 下一个最小可执行任务：M01-C。P0-04 批量确认精确预览整组原子校验、P0-05 期望修订与操作标识防旧重放、P0-06 换图独立持久待复核。当前未开始。

### M01-C 修复前复现

修复生产代码前，在无 `K12_PG_DSN` 的环境下运行 `python -m unittest tests.test_m01c_decision_concurrency -v`。解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。退出码 1。16 项里 1 通过、15 失败，共 33 个失败断言。时间 2026-12-13T17:29:56Z，耗时 2.596 秒。当时通过的一项是 `test_latest_expected_id_still_allows_a_correction`：携带当前结论 id 的改判返回 200，因为服务端忽略未知字段，改判本身仍被允许。失败现象如下。随后的测试断言锁定目标行为，没有保留「错误依旧存在」的断言。

1. P0-05「对 → 改错 → 迟到的旧对」：第三次 `PUT` 带第一次的 `expected_decision_id` 和 `operation_key`，HTTP 200，正文 `{"verdict":"correct","source":"adopted",...}`。当前结论被改回 `correct`。不带 `expected_decision_id`、只重放旧 `operation_key` 时同样 200，结论回到 `correct`。`expected_intake_id` 传 `intake-gone` 时手评仍 200 并写入 `manual`。响应没有 `decision_conflict` 或 `evidence_changed`。
2. P0-04 空请求体和 `items: []`：`POST .../decisions/adopt-confident` 都是 200，正文 `order_nos` 为 `[1, 2]`，两题都被写入。预览阈值 0.9 只含第 1 题时，服务端按运行时阈值 0.6 写成 `[1, 2]`，第 2 题置信度 0.7 也被采纳。预览后新 run 使第 2 题变为可批采时，仍 200 并写入两题，没有 `batch_preview_changed`。换图后再提交旧预览，返回 200 且 `order_nos` 为 `[]`，没有整组拒绝。已手评后再提交「预期尚无结论」的预览，返回 200 且 `order_nos` 为 `[]`。第 2 页没有收卷照片时，批量接口仍 200，`order_nos` 为 `[1, 2]`，第 2 题写入 `adopted`（样例 `decision-3edf490ba98a466190601c73970ccfcf`）。
3. P0-06：两页三题都已手评后，用不同字节替换第 2 页。上传响应没有 `recheck_required`（值为 null）。`GET /review` 的 `done` 为 true，`recheck_orders` 为 null，题上没有 `needs_recheck`。历史仍是 3 行，判定没有被删。同字节重传仍是 `duplicate: true`，但响应同样没有 `recheck_required`。换图后再插入新的成功 AI run，`done` 仍是 true，`needs_recheck` 仍是 null。同一判定再次提交时 `decision_id` 不变（样例 `decision-fef796fcf50847e1bcf5050e3d840df6`）。自动再练返回 `['q-v1', 'q-v1']`，显式指定第 3 题返回 `['q-v1']`，都不是拒绝。

### M01-C

- 阶段与需求编号：M01-C。P0-04 批量确认必须提交预览集合并整组原子校验，缺图按 D01 拒绝。P0-05 单题结论用期望修订和操作标识挡住旧重放与并发覆盖。P0-06 不同字节换图后，受影响题保持原判定，并持久标成待复核。新增迁移 V031。不新增依赖。
- 实际基线与分支：父提交 `f7f7b11a67a108e32a518391d09e09721686178f`（PR #164 合入 main）。分支 `fix/m01c-decision-concurrency-batch-preview-and-recheck`。本段写回时提交尚未产生，因此不写本批 SHA。提交后 SHA 就是包含本文件的那一次提交。
- 复现、预期和证据路径：修复前的 15 项失败记在上一节。预期是迟到的旧「对」返回 409 `decision_conflict` 且不改回当前结论；看旧图提交返回 409 `evidence_changed`；空预览返回 409 `batch_preview_required` 且零写入；预览集合、照片、建议或已有结论任一不符返回 409 `batch_preview_changed` 且零写入；不同字节替换第 2 页只把依赖该页的题标成待复核，第 1 题保持有效，`done` 为 false；同字节重传不标记；重跑 AI 不清除标记；待复核题即使判定不变也写入新版本并清除标记；自动再练跳过待复核题，显式指定返回 409 `decision_needs_recheck`。证据是 `tests/test_m01c_decision_concurrency.py`、`tests/catalog/test_v031_pg.py`、`apps/web/tests/grade_page.test.jsx` 和本文件。
- 已改文件及原因：`V031__decision_concurrency.sql` 给 `teacher_decision` 增加 `operation_key`、`evidence_intake_id`、`needs_recheck`、`recheck_reason`、`recheck_marked_at`。前四列 NOT NULL 且默认空值或 false，时间列可空，不回填。`decide.py` 在卷级咨询锁里校验并写入单题和批量结论；审查视图返回待复核、当前照片和 `adopt_preview`，`done` 要求题目齐、必需页齐且没有待复核。`pg_decision.py` 与 `memory_decision.py` 用同一把卷锁。PostgreSQL 锁键是 `hashtext('k12.decision.paper')` 加 `hashtext(paper_id)`。`intake_photo.py` 只在不同字节替换成功后标记受影响题，不改原判定。`follow_up.py`、`class_analytics.py`、`student_history.py`、`learning_report.py` 不把待复核结论当成正式掌握。`http_errors.py` 把新错误码映射为 409。`grade_page.jsx` 提交期望结论、当前照片和每次点击的 `operation_key`，批量确认提交预览集合。`test_decision_pg.py` 在拆掉 V017 的表之后重新套用 V031。规格与台账见 `docs/spec-changelog.md`、`docs/implementation-matrix.md`、本目录 `progress.csv` 与本文件。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。迁移是 V001–V031。旧行靠默认值留空，不改历史判定。省略 `expected_decision_id` 的旧客户端仍可写入；显式空字符串表示预期当前没有结论。G0 已开工，范围是老师可见的批改结论、批量确认和换图待复核。G1 未完成。G2 未合入。G3 未通过。DEC-01、02、04、05、06 未签字。DEC-03 仍是已记录的同意。M-14 与 issue #47 仍打开。本批没有调用 GitHub Issues API。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m01c-pg`（postgres:16-alpine，PostgreSQL 16.16，只绑定 127.0.0.1:55433，库 `k12_m01c_scratch`，trust 认证，DSN 无密码）上 `python -m unittest discover -s tests -v` 退出码 0，Ran 1018 tests in 174.480s，OK（1018 通过、0 失败、0 跳过）。其中 `test_v031_down_then_up` 为 ok。测完 `docker rm -f k12-m01c-pg`，容器已不在。无 K12_PG_DSN 时同一命令退出码 0，Ran 1018 tests in 133.090s，OK (skipped=226)，即 792 通过、0 失败、226 跳过。`apps/web` 的 `npm test` 退出码 0，37 个文件、179 项通过，vitest 5.1.1，开始 2026-12-14 01:56:02，耗时 12.77 秒。`npm run build` 退出码 0，vite 6.4.6，built in 2.31s。dist 不提交。`python scripts/export_openapi.py` 退出码 0，`python scripts/check_api_types.py --write` 退出码 0，并写了 `api.types.ts`。OpenAPI 有内容差异，已纳入本批。
- 未验证及阻塞：G2 未合入，G3 未通过。映射缺失时的整卷待复核已写在 `recheck_targets`，没有单独的 HTTP 夹具。待复核题不进入普通初批批采；同判定重新确认会写入新版本。识别与判定都没变时的批量再次确认、原报告更正版发布，不在本批。D04～D11 未做。真机 8443、试用容器、试用库 k12_trial、本地库 k12、`.env.trial`、端口 8765 与三个 git tag 本批不改。本批没有做无头浏览器走查，批改台由 vitest 锁定。机构未对 DEC-01、02、04、05、06 签字。CI 四项在开 PR 后另记。`K12_CHECK_PORT=8776`、无 K12_PG_DSN 时 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，RESULT: PASS。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出里 check_logging、check_boundaries、smoke_docs 与 unittest discover 均为退出码 0。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。交接正文写入后 `git diff --check` 退出码 0。
- 指标对比：无。M03 冷暖基线未采样。
- 人工复核与批准位置：敏感改动需人工看过。冲突响应只带当前结论 id、判定、当前 intake id 和是否待复核，不写其他学生的姓名、学号或 student_id。批量差异只带题序和原因码。正式结论和批量采纳都先查在用收卷照片。换图只标记依赖该页的题，不删除原判定。`docs/approvals.md` 2026-12-13 行仍授权 M00～M03。`docs/WAIVERS.md` 仍无豁免。
- 回滚或关闭办法：不合并本分支。V031 有配套 down。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI 全绿，保持 OPEN，不合入 main。M02-A 仍未开始。

### M01-C 审查修复

- 阶段与需求编号：仍是 M01-C，PR #165。补上审查指出的五处缺口：批量确认弹窗冻结预览快照；409 后保留中文提示并刷新审查；待复核徽标、回填原判定、再练勾选排除待复核题；跨页题的全部依赖页都要有在用照片；补上前端、后端和隔离 PostgreSQL 16 的锁定测试，并做无头 Edge 走查。不新开 PR，不合入 main。
- 实际基线与分支：仍在 `fix/m01c-decision-concurrency-batch-preview-and-recheck`。父提交是 main `f7f7b11a67a108e32a518391d09e09721686178f`。上一笔是 `08f71f07688053eaa912167d778b784bef409288`。本段写回时审查修复提交尚未产生，因此不写新 SHA。
- 已改行为：`askBulk` 把 `expected_threshold`、当次 `operation_key` 和题目副本放进预览状态。`confirmBulk` 只提交这份冻结对象，提交中按钮禁用。可批采数量来自 `previewItems`，缺图题和待复核题不计入。单题 `decision_conflict` 或 `evidence_changed`、批量 `batch_preview_changed` 都先留下中文提示，再关闭过期编辑或弹窗并重新 GET `/review`。批量差异按题号写出缺作答照片、原图已更换、AI 建议已更新、教师结论已更新或可批采题目集合已变化。待复核题显示「依据已换 · 待复核」，点复核时回填原判定。底部再练勾选排除 `needs_recheck`。`save_decision` 在锁外和锁内都检查 `dependent_pages` 的每一页。批量预览增加 `page_intakes`；只替换跨页题的第 2 页会让旧预览返回 409 `batch_preview_changed` 且零写入。单页预览仍可省略 `page_intakes`。旧 `operation_key` 在待复核时不清除标记。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。内存用例 `python -m unittest tests.test_m01c_decision_concurrency -v` 为 23 项 OK。隔离容器 `k12-m01c-pg2`（postgres:16-alpine，只绑定 127.0.0.1:55433，库 `k12_m01c_scratch`，trust 认证，DSN 无密码）上 `python -m unittest discover -s tests -v` 退出码 0，Ran 1028 tests in 155.126s，OK（1028 通过、0 失败、0 跳过）。其中两个线程同时首写、两个线程同时改判、换图后新连接重查均为 ok。测完 `docker rm -f k12-m01c-pg2`，容器已不在。`apps/web` 的 `npm test` 退出码 0，38 个文件、185 项通过，vitest 5.1.1，开始 2026-12-14 03:07:25，耗时 14.17 秒。新增 `apps/web/tests/m01c_grade_concurrency_and_recheck.test.jsx` 6 项。`npm run build` 退出码 0，vite 6.4.6，built in 1.65s。dist 不提交。`python scripts/export_openapi.py` 与 `python scripts/check_api_types.py --write` 已反映 `page_intakes`。随后 `python scripts/check_api_types.py`、`smoke_docs.py`、`check_boundaries.py`、`check_logging.py` 与 `git diff --check` 均为退出码 0。CRLF 警告不是失败。`K12_CHECK_PORT=8776`、无 K12_PG_DSN 时 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，RESULT: PASS。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。这次无 DSN 的 discover 仍会跳过需要数据库的用例；隔离库全量的 0 跳过记在上面。
- 无头 Edge：临时内存服务 `127.0.0.1:8788`，Edge 无头，视口 1920×1080 与 1280×800。两档都是 scrollWidth 等于 clientWidth（1905 与 1265），0 横向溢出。换第 2 页后刷新仍见「依据已换 · 待复核（原判：错）」和「待复核题目暂不计入再练」，不显示「已批完」，再练区不含第 2、3 题。冻结预览在换图后提交，弹窗关闭，页面出现「第 1 题：原图已更换」，历史 0 行。单题冲突显示「这份结论已经更新，请刷新后再改」和「老师已确认 · 错」，历史仍为 1 行。两档业务 console error、CSP error、非预期 requestfailed 都是 0。浏览器对这两次预期 409 各记了一条资源加载日志，不计入业务错误。测完 8788 与 9333 无监听，临时脚本和临时配置目录已删除。这不是真机 8443。
- 状态与未验证：开发状态仍是当前批次，待合入。G0 已开工。G1 未完成。G2 未合入。G3 未通过。D04～D11、撤销、黑板跨页、模型失败、原报告更正版发布仍未覆盖。D09 边收边批仍未开始；本段只补了跨页依赖页缺图时拒绝写入正式结论。识别与判定都没变时的批量再次确认仍没有单独入口。机构未对 DEC-01、02、04、05、06 签字。试用容器、试用库 k12_trial、本地库 k12、`.env.trial`、端口 8765 与三个 git tag 本段不改。CI 四项在推送后另记。
- 回滚或关闭办法：不合并本分支。不移动 git tag，不重建试用容器。

### M02-A 修复前复现

- 基线是 main `3bde591ecf15dc65b92ce6d9675c8627ba23b9d1`。分支 `fix/m02a-batch-issue-roster-create-and-import-binding`。生产代码尚未修改。解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。进程内由测试把 `K12_PG_DSN` 置空，走内存。
- 命令 `python -m unittest tests.test_m02a_batch_roster_import -v`，2026-12-14T03:05:08Z 起，退出码 1。Ran 11 tests in 2.767s。FAILED（failures=9，errors=1）。`test_unauthorized_student_writes_nothing_and_hides_the_id` 在基线上已经是 403 且不写出卷，这一项通过。其余失败是目标行为尚未存在。
- P0-07 两人：第 2 人 `place_issued` 抛错。首次 `POST /api/practice/papers/batch` 为 409 `{"code":"store_failed","message":"the store failed"}`，不返回已成功卷。故障后库里已多 1 份卷。同一 `operation_key` 再提交为 200，又造 2 份。累计新增 3 份。`GET /api/practice/papers/batch/op-m02a-two` 为 404 `{"detail":"Not Found"}`。实测元组 `(409, 1, 200, 3, 404)`。
- P0-07 三十人：同样在第一处存储失败时整单 409 `store_failed`，不返回已成功卷。同键不同卷名的第二次批量出卷仍是 200，并再造 2 份，不是 409 `batch_intent_conflict`。原教师与管理员查询批次都是 404，路由不存在。
- P1-08：空学号、同一 `operation_key` 连续两次 `POST /api/students` 都是 200，学生分别是 `596272af-7330-417b-a30a-e77cd3416216` 与 `5dec68a7-dcf0-49ea-8103-e8f9723b6ca2`。同键改姓名仍是 200，并自动分配学号 `202407002`，建成第二名学生。
- P0-09：`dry_run=0` 不带预演绑定直接 200，`applied:true`，`created:1`。`dry_run=1` 的响应没有 `file_sha256`、`roster_revision`、`plan_digest`、`preview_token`（KeyError）。预演后先新增一名学生，再拿旧文件 `dry_run=0` 仍是 200 并 `created:1`。
- 前端 `npm test -- tests/m02a_batch_roster_import.test.jsx`，vitest 5.1.1，2026-12-14 11:05:08 开始，退出码 1。1 个文件、4 项失败，耗时 1.83 秒。POST 成功后 GET 名册失败时，页面只显示「名册暂时不可用」，没有「学生已新增（学号：…）」，也没有「仅刷新列表」。文件 B 的预演先返回、文件 A 后返回时，界面停在「第 1 行新建 文件甲」。部分失败只显示「已批量出卷 1 份」，没有「成功 1 份」「失败 1 份」和「只补发失败学生」。批次 POST 抛出 `Failed to fetch` 时页面显示这句英文，没有「结果待查（请勿直接重建新批次）」和「查询出卷状态」。

### M02-A

- 阶段与需求编号：M02-A。P0-07 批量出卷按人保成功、查未知、补失败。P1-08 新增学生成功与名册刷新拆开，空学号按 operation_key 幂等。P0-09 名册预演与正式写入按文件摘要、名册修订和计划摘要绑定。新增迁移 V032。不新增依赖。
- 实际基线与分支：父提交 `3bde591ecf15dc65b92ce6d9675c8627ba23b9d1`（PR #165 合入 main）。分支 `fix/m02a-batch-issue-roster-create-and-import-binding`。本段写回时提交尚未产生，因此不写本批 SHA。
- 复现、预期和证据路径：修复前的失败记在上一节。预期是预检失败零写入；两人中途失败再重试后库里只有 2 卷，三十人同理只有 30 卷；同键不同意图返回 409 `batch_intent_conflict`；原老师或管理员能查询原批次。空学号用同一 operation_key 重放只建 1 名学生。名册正式写入必须带预演绑定，同名异内容或预演后名册变化返回 409 且零写入。前端把创建成功和列表刷新拆开，选择新文件立即作废旧预览，迟到的旧响应丢弃。证据是 `tests/test_m02a_batch_roster_import.py`、`tests/test_m02a_pg.py`、`tests/catalog/test_v032_pg.py`、`apps/web/tests/m02a_batch_roster_import.test.jsx` 和本文件。
- 已改文件及原因：V032 增加 `paper_issue_batch`、`paper_issue_batch_item`、`student_create_key`、`roster_import_apply`，不回填存量行。批量出卷先预检，再按 `(teacher_id, operation_key)` 加锁，只补失败或未完成的学生。`GET /api/practice/papers/batch/{operation_key}` 只给原老师或唯一管理员。新增学生在同一操作者与同一意图下返回原学生。名册 `dry_run=0` 缺少绑定返回 409 `import_preview_required`，绑定与当前文件、名册或计划不一致返回 409 `import_preview_changed`。前端出卷、建档和导入分别持有稳定 operation_key 与冻结的预演绑定。规格与台账见 `docs/spec-changelog.md`、`docs/implementation-matrix.md`、本目录 `progress.csv` 与本文件。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。迁移是 V001–V032。旧学生行不回填，已发出的卷不改。省略 operation_key 的旧批量出卷请求仍可写入，并在响应里带回当次生成的键。G0 已开工，范围是老师可见的批量出卷、新增学生和名册导入。G1 未完成。G2 未合入。G3 未通过。DEC-01、02、04、05、06 未签字。DEC-03 仍是已记录的同意。M-14 与 issue #47 仍打开。本批没有调用 GitHub Issues API。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m02a-pg`（postgres:16-alpine，只绑定 127.0.0.1:55433，库 `k12_m02a_scratch`，trust 认证）上先 `migrate.py up` 到 V032，再 `python -m unittest discover -s tests -v` 退出码 0，Ran 1041 tests in 160.572s，OK（1041 通过、0 失败、0 跳过）。其中 V032 的 up、down、up 为 ok。测完 `docker rm -f k12-m02a-pg`，容器已不在。这次全量在缩短两处测试字面量之前。缩短后重跑 `tests.test_m02a_batch_roster_import.M02ABatchRosterImportTest.test_other_teacher_cannot_read_the_batch`，Ran 1 test in 0.453s，OK。另建干净库重跑 `tests.test_m02a_pg`，Ran 1 test in 3.000s，OK，然后再次删除 `k12-m02a-pg`。`apps/web` 的 `npm test` 退出码 0，39 个文件、189 项通过，vitest 5.1.1，开始 2026-12-14 11:51:47，耗时 11.91 秒。其中 `m02a_batch_roster_import.test.jsx` 4 项。`npm run build` 退出码 0，vite 6.4.6，built in 1.82s。产物 `dist/assets/index-PkfH01kP.js`。dist 不提交。`python scripts/export_openapi.py` 退出码 0。`python scripts/check_api_types.py` 退出码 0，输出 `api types match`。
- 未验证及阻塞：G2 未合入，G3 未通过。P0-10、P1-11、V04 与整行 M02 未做。D04～D11 与 D09 边收边批未做。真机 8443、试用容器、试用库 k12_trial、本地库 k12、`.env.trial`、端口 8765 与三个 git tag 本批不改。机构未对 DEC-01、02、04、05、06 签字。CI 四项在开 PR 后另记。`K12_CHECK_PORT=8776`、无 K12_PG_DSN 时 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。M-03 为 built-in patterns 与 gitleaks 均干净。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。这次无 DSN 的 discover 仍会跳过需要数据库的用例；隔离库全量的 0 跳过记在上面。
- 无头 Edge：临时内存服务 `127.0.0.1:8788`，Edge 无头，视口 1920×1080 与 1280×800。两档 scrollWidth 都等于 clientWidth（1920 与 1280），0 横向溢出。新增学生在 POST 成功后拦截 GET 名册为 503，页面显示「学生已新增」和「仅刷新列表」，点击仅刷新后 POST 仍为 1 次。批量导入先预演文件 A 再换文件 B，150 毫秒时旧预演和「确认写入数据库」已消失；预演后改名册再确认，页面出现「文件内容或名册已变化，请重新预演后再确认写入」，旧预演姓名消失。组卷页部分失败显示「成功 1 份」「失败 1 份」和「只补发失败学生」；中止下一次提交后显示「结果待查（请勿直接重建新批次）」和「查询出卷状态」，查询后回到成功 1 份和只补发。两档 CSP error 为 0，非预期 requestfailed 为 0。控制台各有一条 503 和一条 409，分别是脚本注入的名册刷新失败和预演绑定拒绝。预期中止的批量出卷 POST 记入 expectedFailed。测完 8765、8776、8788 无监听，临时脚本、playwright-core 目录和两个配置目录已删除。这不是真机 8443。
- 指标对比：无。M03 冷暖基线未采样。
- 人工复核与批准位置：敏感改动需人工看过。无权学生整批拒绝，响应不带该学生标识。跨教师查询批次返回 404。错误文案去掉学号和姓名。`docs/approvals.md` 2026-12-13 行仍授权 M00～M03。`docs/WAIVERS.md` 仍无豁免。
- 回滚或关闭办法：不合并本分支。V032 有配套 down。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI 全绿，保持 OPEN，不合入 main。P0-10 与 P1-11 仍未开始。

### 完成说明

- 改了什么：V032 记下批量出卷意向、逐人结果、学生创建幂等键和名册导入成功摘要。批量出卷预检失败不写卷。中途失败保留已成功的卷，同一 operation_key 只补失败的学生，并可以查询原批次。新增学生把创建成功和名册刷新拆开，空学号重试不分配第二个学号。名册正式写入必须带预演时的文件摘要、名册修订和计划摘要。选择新文件立即作废旧预览。
- 对应 US/AC：P0-07、P1-08、P0-09。规格见 `08-defects-performance.md` 与 `09-validation.md` 的 V03。本批没有新的 US/AC 编号。
- 命令和退出码：隔离 PostgreSQL 16 全量 `python -m unittest discover -s tests -v` 退出码 0，Ran 1041 tests in 160.572s，OK，0 失败，0 跳过。缩短测试字面量后的越权 1 项与隔离 PG 1 项均为 OK。`apps/web` 的 `npm test` 退出码 0，39 个文件、189 项。`npm run build` 退出码 0。`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。P0-10、P1-11、V04、D04～D11、D09 未做。真机 8443 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。四项 CI 在开 PR 后另记。

### M02-B 修复前复现

- 基线是 main `460e155b3d6d80a37607f816950ccd7a724f9c38`（PR #166 合入）。分支 `fix/m02b-report-truthfulness-and-analytics-dictionary`。本节写入时生产代码尚未修改。解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。进程内由测试把 `K12_PG_DSN` 置空，走内存。父进程 PATH 把该解释器所在目录放在最前。
- 命令 `python -m unittest tests.test_m02b_report_and_analytics -v`，2026-12-14T04:43Z 后的第二次运行（夹具已改成每卷照片字节含 paper_id、隐藏学生先授权再撤销、待复核前三题都判对），退出码 1。Ran 11 tests in 2.469s。FAILED（failures=4，errors=6）。`test_revoked_and_expired_shares_stay_closed` 在基线上已经是 410 `share_unavailable`，这一项通过。其余失败是目标口径尚未存在。
- P0-10 只批 1/3：`test_one_of_three_is_not_a_perfect_paper` 失败。纸卷仍进入 trajectory。第一次同命令（2026-12-14T04:43:20Z，退出码 1，Ran 11，failures=7，errors=3）把该行记成 `pct_score` 100.0、`score` 100.0、`max_score` 100.0、`source` paper。学习报告把未批完卷报成整卷满分。
- P0-10 待复核：`test_recheck_pauses_the_formal_trend_and_the_share` 失败。三题都判对后把第 2 题标成 `needs_recheck`，纸卷仍留在 trajectory。
- P0-10 全错与空白、零样本、单选与单维：`test_complete_wrong_and_blank_stay_zero` 与 `test_empty_student_rates_are_none` 为 KeyError `full_correct_rate`。`test_one_choice_and_one_teacher_score_do_not_fill_six_axes` 为 KeyError `evidence_status`。能力维没有证据状态，响应也没有完全正确率字段。
- P1-11：`test_partial_credit_is_not_full_credit` 与 `test_zero_denominator_and_hidden_student_add_nothing` 为 KeyError `overall_correct_rate`。`test_equal_weight_differs_from_the_pooled_rate` 为 KeyError `class_avg_correct_rate`。班级统计没有学生等权与总体汇总这两个字段。
- P1-11 同名课：`test_same_title_lessons_stay_separate` 失败，`titles.count("正数和负数")` 为 2，不是 3。同一本书里两节同名课被并成一行，另一本书的同名课单独留下。
- P1-11 换班：`test_moved_student_uses_the_requested_class_view` 失败。学生换到新班后，`view=snapshot` 查旧班的 `confirmed_items` 为 0，不是 1。查询参数 `view` 被忽略，历史当时班级看不见已发出的卷。
- 前端 `npm test -- tests/m02b_report_and_analytics.test.jsx`，目录 `apps/web`，vitest 5.1.1，2026-12-14 12:43:54 开始，退出码 1。1 个文件、3 项失败，耗时 3.44 秒。AbilityRadar 的 textContent 只有「暂无完整能力分」，没有「概念基础」「80」「证据不足」。学习报告页仍写「部分对按 50% 折算」「暂未录入该学科成绩，点击上方『录入阶段/学校成绩』即可生成趋势图」「暂无完整能力分」，没有「暂无已批完纸卷成绩」「已批 1/3」。班级学情页仍写「班级平均正确率」、破折号「—」和「部分对按 50% 折算」，没有「总体作答完全正确率」「班级平均完全正确率」「暂无有效数据」「未参加」，也没有 `aria-label` 为「统计视角」的切换。

### M02-B

- 阶段与需求编号：M02-B。P0-10 学习报告、家长旧分享与 PDF 导出禁止未批完或待复核卷报整卷满分，禁止无证据画伪六维。P1-11 班级统计与学生学情对齐 `03-analytics.md`。不新增迁移。不新增依赖。
- 实际基线与分支：父提交 `460e155b3d6d80a37607f816950ccd7a724f9c38`（PR #166 合入 main）。分支 `fix/m02b-report-truthfulness-and-analytics-dictionary`。本段写回时提交尚未产生，因此不写本批 SHA。
- 复现、预期和证据路径：修复前的失败记在上一节。预期是只有整卷已批完且没有待复核的纸卷进入正式趋势、latest_score、first_score、delta 与完整卷均分。只批 1/3 或含待复核的卷进入 incomplete_papers，不报 100 分。全错完整卷为 0.0%，空白与错误分开。零样本时这些成绩为 None。完全正确率是全对题除以有效已判题，部分对不折半。六维保留概念基础、运算准确、逻辑思维、解答规范、读题审题、综合应用。没有教师评分且没有对应题型样本的维度 score 为 None，ready_for_radar 仅在六维都有分数时为 true。公开分享在范围内有待复核卷时提示「部分试卷正在复核，暂不计入正式成绩」。已撤销或已过期分享返回 410 share_unavailable。PDF 与网页同一口径，include_name 为 false 时不印姓名。班级统计同时给出收卷进度、批改完成率、学生等权平均、总体汇总、部分对率、错误率、空白率、需改进率和未参加人数。同名课按书目与课次分开。view=snapshot 按发卷时班级，view=current 按当前班级。零分母为 None。无权学生不入分母。证据是 `tests/test_m02b_report_and_analytics.py`、`apps/web/tests/m02b_report_and_analytics.test.jsx` 和本文件。
- 已改文件及原因：`analytics_dict.py` 放六维键、题型对应和同一句口径说明。`report_truth.py` 判定完整卷并生成能力证据。学习报告、成长档案读取、家长分享和 PDF 共用这套结果。班级统计接收收卷端口和 view。学生学情补上完全正确率、需改进率和课次键。前端报告页、分享页、雷达图、班级学情页和学情页按新字段展示，零分母写「暂无有效数据」。OpenAPI 与 `api.types.ts` 由导出脚本生成。`scripts/drill_trial_v2.py` 只改了口径说明句子，本批没有执行该演练。规格与台账见 `docs/spec-changelog.md`、`docs/implementation-matrix.md`、本目录 `progress.csv` 与本文件。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。没有新迁移。迁移仍是 V001–V032。旧分享令牌仍可解锁，报告数字改为同一口径。省略 view 的班级统计请求按 current。G0 已开工，范围是学习报告、旧分享、PDF 与班级统计口径。G1 未完成。G2 未合入。G3 未通过。DEC-01、02、04、05、06 未签字。DEC-03 仍是已记录的同意。M-14 与 issue #47 仍打开。本批没有调用 GitHub Issues API。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m02b-pg`（postgres:16-alpine，只绑定 127.0.0.1:55433，库 `k12_m02b_scratch`，trust 认证）上先 `migrate.py up` 到 V032，再 `python -m unittest discover -s tests -v` 退出码 0，Ran 1052 tests in 162.631s，OK（1052 通过、0 失败、0 跳过）。测完 `docker rm -f k12-m02b-pg`，容器已不在，55433 无监听。`apps/web` 的 `npm test` 退出码 0，40 个文件、192 项通过，vitest 5.1.1，开始 2026-12-14 13:03:59，耗时 12.14 秒。其中 `m02b_report_and_analytics.test.jsx` 3 项。`npm run build` 退出码 0，vite 6.4.6，built in 1.92s。产物 `dist/assets/index-y6398CIA.js`。dist 不提交。`python scripts/export_openapi.py` 与 `python scripts/check_api_types.py --write` 后再无参复检，退出码 0，输出 `api types match`。`python scripts/smoke_docs.py`、`python scripts/check_boundaries.py`、`python scripts/check_logging.py` 与 `git diff --check` 退出码都是 0。`K12_CHECK_PORT=8776`、无 K12_PG_DSN 时 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。M-03 为 built-in patterns 与 gitleaks 均干净。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。这次检查跑在写回文档之前的工作区上，父提交仍是 `460e155b3d6d80a37607f816950ccd7a724f9c38`。无 DSN 的 discover 仍会跳过需要数据库的用例；隔离库全量的 0 跳过记在上面。无头 Edge：临时内存服务 `127.0.0.1:8788`，Edge 无头，视口 1920×1080 与 1280×800。学习报告页显示「已批 1/3」「暂无已批完纸卷成绩」「证据不足」和概念基础 80，没有填充六边形，页面没有「100.0」和「100 分」。公开分享解锁后同样不报整卷满分、不画伪六边形，include_name 为 false 时不出现学生姓名 M02bJia。班级学情页并列「班级平均完全正确率」与「总体作答完全正确率」，统计视角可在历史当时班级与当前班级之间切换。空班「七年级上 n2班」显示「暂无有效数据」，没有「0.0%」或「100.0%」。两档 scrollWidth 等于 clientWidth，0 横向溢出。CSP error 为 0，pageerror 为 0，非预期 requestfailed 为 0。测完停服，临时脚本与配置目录已删除。8765、8776、8788 无监听。这不是真机 8443。
- 未验证及阻塞：G2 未合入，G3 未通过。S07～S19 整行未做。得分率、步骤分、考试名次、知识点分组未做。D04～D11 与 D09 边收边批未做。真机 8443、试用容器、试用库 k12_trial、本地库 k12、`.env.trial`、端口 8765 与三个 git tag 本批不改。机构未对 DEC-01、02、04、05、06 签字。CI 四项在开 PR 后另记。
- 指标对比：无。M03 冷暖基线未采样。
- 人工复核与批准位置：敏感改动需人工看过。已撤销或已过期分享返回 410，响应不带学生或成绩。公开分享不返回教师内部摘要和未批完卷明细。无权班级学生不进入分子或分母。`docs/approvals.md` 2026-12-13 行仍授权 M00～M03。`docs/WAIVERS.md` 仍无豁免。
- 回滚或关闭办法：不合并本分支。没有新迁移，不需要 down。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI 全绿，保持 OPEN，不合入 main。M03 仍未开始。

### 完成说明

- 改了什么：学习报告、家长旧分享和 PDF 只把整卷已批完且没有待复核的纸卷算进正式成绩。只批一部分或待复核的卷单独显示进度。没有完整卷时不写 0% 或 100%。六维缺证据时不画雷达多边形。班级统计按统计字典给出收卷进度、批改完成率、完全正确率、需改进率，并把学生等权平均和总体作答汇总分开。同名课按书目和课次分开。换班可以按当时班级或当前班级查看。零分母显示「暂无有效数据」。
- 对应 US/AC：P0-10、P1-11。规格见 `03-analytics.md`、`07-contracts.md`、`08-defects-performance.md` 与 `09-validation.md` 的 V04。本批没有新的 US/AC 编号。S07～S19 整行仍未开始。
- 命令和退出码：隔离 PostgreSQL 16 全量 `python -m unittest discover -s tests -v` 退出码 0，Ran 1052 tests in 162.631s，OK，0 失败，0 跳过。`apps/web` 的 `npm test` 退出码 0，40 个文件、192 项。`npm run build` 退出码 0。`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。无头 Edge 1920×1080 与 1280×800 均为 0 横向溢出、0 业务 console error、0 CSP error、0 非预期 requestfailed。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。S07～S19、得分率、步骤分、考试名次、知识点分组、D04～D11、D09 未做。真机 8443 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。四项 CI 在开 PR 后另记。

G0 已开工（学习报告、旧分享、PDF 与班级统计口径）。
G1 未完成。
G2 未合入。
G3 未通过。

### M03-A

- 阶段与需求编号：M03-A。PERF-01 在未优化的隔离 PostgreSQL 16 上按固定种子采样。PERF-02 消除班级统计与学生学情的 SQL N+1。PERF-03 给纸卷列表加上收卷摘要和稳定分页，并去掉前端千卷逐卷 HTTP。不新增索引。不新增迁移。PERF-04、PERF-05、PERF-06、PERF-07、PERF-08 留到后续批次。
- 实际基线与分支：父提交 `fd201ec31f91ae79468734cc832210eada492967`（PR #167 合入 main）。分支 `perf/m03a-baseline-analytics-n1-and-paper-summary-paging`。本段写回时提交尚未产生，因此不写本批 SHA。测量 JSON 里的 commit 仍是这个父提交，因为 30 样本跑在尚未提交的工作区上。
- 复现、预期和证据路径：优化前同一脚本、同一容器、同一种子 `20261214` 的 30 样本在 `docs/evidence/m03a-before.json`。优化后在 `docs/evidence/m03a-after.json`。人读说明在 `docs/evidence/m03a-perf-baseline-and-n1-2026-12-14.md`。预期是班级统计、学情和纸卷列表核心字段的 SHA-256 与优化前一致，班级统计 SQL execute 减少不少于九成，30、100、1000 卷的首屏逐卷请求不再随卷数增长。先前空题明细实验的 95.7% 与 11.7 倍只作对照，本批数字以这次完整题目明细为准。
- 已改文件及原因：`scripts/bench_m03a.py` 只连隔离合成库。`pg_practice.py` 的 `list_papers` 改为一条 SELECT。PostgreSQL 与内存适配器增加按学生、按卷批量读取题目、当前判定、当前收卷页、快照和课次。`read_batch.py` 在单次请求内复用这些结果，不跨用户缓存。`class_analytics.py` 与 `student_history.py` 走这套只读视图。`paper_summary.py` 与 `routes_practice.py` 给 `GET /api/practice/papers` 增加可选 `limit`、`offset`、`status`、`intake_filter`，以及 `page_count`、`received_pages`、`missing_pages`、`has_received`、`confirmed_items`、`total_items`、`recheck_count`、`total`、`has_more`、`nav_badges`。省略参数仍返回全部。`app_shell.jsx` 只用一次 `limit=1` 读角标。`grading_hub.jsx`、`intake_page.jsx`、`intake_panel.jsx` 使用分页摘要，只对当前选中卷请求 `/intake`。批改页打开的那一张卷仍读取审查和当前页照片。OpenAPI 与 `api.types.ts` 由导出脚本生成。锁定测试是 `tests/test_m03a_perf_and_paging.py` 与 `apps/web/tests/m03a_no_n1_requests.test.jsx`。规格与台账见 `docs/spec-changelog.md`、`docs/implementation-matrix.md`、本目录 `progress.csv` 与本文件。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。没有新迁移。迁移仍是 V001–V032。没有新索引。旧的不带查询参数的列表调用仍返回全部可见卷。G0 已开工，范围是老师可见的班级统计、学情与纸卷列表。G1 未完成。G2 未合入。G3 未通过。DEC-01、02、04、05、06 未签字。DEC-03 仍是已记录的同意。M-14 与 issue #47 仍打开。本批没有调用 GitHub Issues API。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`（3.12.16）。隔离容器 `k12-m03a-pg`（postgres:16-alpine，PostgreSQL 16.16，只绑定 127.0.0.1:55433，库 `k12_m03a_scratch`，trust 认证）上 `python -m unittest discover -s tests -v` 退出码 0，Ran 1056 tests in 180.294s，OK（1056 通过、0 失败、0 跳过）。测完 `docker rm -f k12-m03a-pg`，容器已不在，55433 无监听。`apps/web` 的 `npm test` 退出码 0，41 个文件、196 项通过，vitest 5.1.1，开始 2026-12-14 17:47:12，耗时 13.61 秒。其中 `m03a_no_n1_requests.test.jsx` 4 项。`npm run build` 退出码 0，vite 6.4.6，built in 1.97s。产物 `dist/assets/index-B-fZ3jMq.js` 792.95 kB。dist 不提交。`python scripts/export_openapi.py` 与 `python scripts/check_api_types.py --write` 后再无参复检，退出码 0，输出 `api types match`。`python scripts/smoke_docs.py`、`python scripts/check_boundaries.py`、`python scripts/check_logging.py` 退出码都是 0。去掉 `app_shell.jsx` 文件末多余空行后 `git diff --check` 退出码 0。生成文件的 LF 将换成 CRLF 的提示不是失败。`K12_CHECK_PORT=8776`、无 K12_PG_DSN 时 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出里 check_logging、check_boundaries、smoke_docs 与 unittest discover 均为退出码 0。M-03 为 built-in patterns 与 gitleaks 均干净。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。无 DSN 的 discover 会跳过需要数据库的用例；隔离库全量的 0 跳过记在上面。无头 Edge：临时内存服务 `127.0.0.1:8788`，先发放 30 张合成卷并记为已发放。视口 1920×1080 与 1280×800。两档角标都是收卷与缺页 30、AI 批改台 30。收卷页 30 张卡片，逐卷 `/intake` 为 1 次，点第二张再增加 1 次。批改页纸卷下拉 30 项，首屏只对当前打开的 1 张卷请求 `/intake` 和 `/review`，切换后再增加 1 次 `/intake`。学情页逐卷 `/intake` 为 0，页面有「班级学情」和「统计视角」。AppShell 的角标来自 `GET /api/practice/papers?limit=1`，没有按卷循环。1920 的 scrollWidth/clientWidth 为收卷 1905/1905、批改 1920/1920、学情 1920/1920。1280 为收卷 1265/1265、批改 1280/1280、学情 1265/1265。两档业务 console error、CSP error、非预期 requestfailed 都是 0。测完停服，8788 与 9333 无监听，临时脚本和配置目录已删除。8765、8776、8788、55433 无监听。这不是真机 8443。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。PERF-04 的组合索引、PERF-05 的 AI 与组卷批处理、PERF-06 的长列表重渲染、PERF-07 的 PDF 与大图、PERF-08 的综合体感仍未开始。S07～S19 仍未开始。真机 8443 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。四项 CI 在开 PR 后另记。
- 指标对比：机器 Windows 11，Python 3.12.16，PostgreSQL 16.16，种子 20261214，各 30 个成功样本，失败数 0。百分位按成功样本升序、向上取整。班级统计诊断 SQL execute 由 14756 降至 44，减少 99.70%。学生学情 s01 由 190 降至 13，减少 93.16%。班级统计 HTTP 冷启动由 8.806 秒降至 0.089 秒，暖 p50 由 8.536 秒降至 0.081 秒（约 104.9 倍），暖 p95 由 8.881 秒降至 0.108 秒（约 82.5 倍），响应 3280 字节不变，指纹 `82d316ec355c6e3c6b37e61c0d2590260cd0f97ea63246cb8c4f386b51886cf2` 一致。学情 HTTP 暖 p50 由 0.163 秒降至 0.024 秒，暖 p95 由 0.187 秒降至 0.031 秒，7535 字节不变，指纹一致。纸卷列表核心字段指纹一致。全量响应由 58523 字节增至 68653 字节，因为每卷多了摘要字段。`limit=20` 在优化后是真实的一页。摘要模式下 30、100、1000 卷的首屏模拟都是 4 次请求、其中逐卷 intake 1 次。优化前分别是 32、102、1002 次请求，逐卷 intake 为 30、100、1000。EXPLAIN 摘录在证据文档，本批不加索引。
- 人工复核与批准位置：敏感改动需人工看过。角标和列表只统计当前操作者有权看见的卷。已撤权和无权学科卷不进入班级统计，也不出现在列表里。没有跨用户缓存。`docs/approvals.md` 2026-12-13 行仍授权 M00～M03。`docs/WAIVERS.md` 仍无豁免。这两个文件本批没有修改。
- 回滚或关闭办法：不合并本分支。没有新迁移，不需要 down。没有新索引，不需要删索引。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI 全绿，保持 OPEN，不合入 main。PERF-04、PERF-05、PERF-06、PERF-07、PERF-08 仍未开始。不在本批启动 M03-B。

### 完成说明

- 改了什么：班级统计和学生学情在一次请求里批量读取有权卷的题目、判定、收卷页和题目快照。纸卷列表可以分页，并带上收卷与待复核摘要。登录后的角标、批改列表和收卷列表不再按卷数循环请求收卷接口。当前打开的那一张卷仍会读取自己的照片。
- 对应 US/AC：PERF-01、PERF-02、PERF-03。规格见 `08-defects-performance.md`。本批没有新的 US/AC 编号。PERF-04 至 PERF-08 仍未开始。
- 命令和退出码：隔离 PostgreSQL 16 全量 `python -m unittest discover -s tests -v` 退出码 0，Ran 1056 tests in 180.294s，OK，0 失败，0 跳过。`apps/web` 的 `npm test` 退出码 0，41 个文件、196 项。`npm run build` 退出码 0。`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。无头 Edge 1920×1080 与 1280×800 均为 0 横向溢出、0 业务 console error、0 CSP error、0 非预期 requestfailed。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。PERF-04、PERF-05、PERF-06、PERF-07、PERF-08 未做。真机 8443 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。四项 CI 在开 PR 后另记。

G0 已开工（班级统计、学情与纸卷列表）。
G1 未完成。
G2 未合入。
G3 未通过。

### M03-B

- 阶段与需求编号：M03-B。PERF-04 在隔离 PostgreSQL 16 上用 1,000 卷和完整授权名单做 EXPLAIN (ANALYZE, BUFFERS)，并按写放大、锁等待和索引体积决定是否新增索引。PERF-05 给批量出卷和合并 PDF 做同请求复用与分段计时。PERF-06 取消过期读取，组卷草稿在同一账号的标签页里保留，换账号或退出即清空。PERF-07 核对批量 PDF 与按需原图。PERF-08 做 5 人异卷、30 人场景和千卷列表的冷暖回归。不新增迁移。
- 实际基线与分支：父提交 `e466bd203e027428bcdada95126d0267f718dd0d`（PR #168 普通合并入 main）。分支 `perf/m03b-pg-index-audit-frontend-draft-and-pdf-bench`。本段写回时提交尚未产生，因此不写本批 SHA。证据 JSON 里的 commit 仍是这个父提交，因为样本跑在尚未提交的工作区上。
- 复现、预期和证据路径：预期是只有实测同时降低暖执行时间和共享缓冲读取、并且写放大可接受的索引才落地。这次四条候选都没有过线，所以保持 V001–V032。组卷草稿在离开题库再回来时恢复，退出或换账号后旧账号草稿不在。缺图卷显示「这张卷还没有收卷照片，请先收卷拍照后再批改。」PDF 页数、学号、公式和二维码完整，不印姓名。证据是 `docs/evidence/m03b-perf-and-comprehensive-2026-12-14.md` 与同名 JSON。锁定测试是 `tests/test_m03b_perf_and_pdf.py` 与 `apps/web/tests/m03b_draft_and_abort.test.jsx`。
- 已改文件及原因：`scripts/bench_m03b.py` 只连 `k12_m03b_` 隔离库。`request_reuse.py` 在一次出卷或合并请求里复用快照、授权和发布。`batch_issue.py` 接上这套复用，并在合并成功后记排版和绘制耗时，日志只记页脸数量。`compose_draft.js` 把题篮、学生、标题和模板存进 sessionStorage，键是当前 user_id 或 username。`teacher_page.jsx` 在回到题库时按最新目录和可见学生过滤后再恢复，整批成功后清草稿，部分失败时保留。`auth.js` 在退出或发现账号变化时清掉全部组卷草稿。`stale_request.js` 给班级学情、学情和收卷列表提供单调代次与 AbortController。`grade_photos.jsx` 在切页、切卷和卸载时中止过期的原图请求，并改缺图文案。`class_analytics_page.jsx`、`student_history_page.jsx`、`intake_page.jsx` 丢掉迟到响应。`paper_loop.js` 在单人出卷成功或批量全部成功时清草稿。`ui_apple_hig_shell.test.jsx` 同步缺图文案。没有改 OpenAPI。`python scripts/export_openapi.py` 退出码 0，`python scripts/check_api_types.py` 退出码 0，输出 `api types match`。导出把 `api.openapi.json` 写成 LF 后 `git diff` 为空，已还原该文件。
- 状态、数据迁移及兼容：开发状态为 M03-B 已开发，待合入。没有新迁移。迁移仍是 V001–V032。没有新索引。旧列表、旧出卷和旧批改调用仍可用。G0 已开工，范围是索引决策、组卷草稿、分段计时与综合回归。G1 未完成。G2 未合入。G3 未通过。DEC-01、02、04、05、06 未签字。DEC-03 仍是已记录的同意。M-14 与 issue #47 仍打开。本批没有调用 GitHub Issues API。S07～S19 仍未开始。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`（3.12.16）。隔离容器 `k12-m03b-pg`（postgres:16-alpine，只绑定 127.0.0.1:55433，库 `k12_m03b_scratch`，trust 认证）上 `python -m unittest discover -s tests -v` 退出码 0，Ran 1060 tests in 176.018s，OK（1060 通过、0 失败、0 跳过）。测完 `docker rm -f k12-m03b-pg`，容器已不在，55433 无监听。`apps/web` 的 `npm test` 退出码 0，42 个文件、203 项通过，vitest 5.1.1，开始 2026-12-14 19:28:31，耗时 12.32 秒。其中 `m03b_draft_and_abort.test.jsx` 7 项。`npm run build` 退出码 0，vite 6.4.6，built in 1.76s。产物 `dist/assets/index-Pmy4g3wT.js` 797.91 kB。dist 不提交。`K12_CHECK_PORT=8776`、无 K12_PG_DSN 时 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出里 check_logging、check_boundaries、smoke_docs 与 unittest discover 均为退出码 0。M-03 为 built-in patterns 与 gitleaks 均干净。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。这次检查跑在写回文档之前的工作区上，父提交仍是 `e466bd203e027428bcdada95126d0267f718dd0d`。无 DSN 的 discover 会跳过需要数据库的用例；隔离库全量的 0 跳过记在上面。无头 Edge：临时内存服务 `127.0.0.1:8788`。视口 1920×1080 与 1280×800。组卷页选 2 题和 1 名学生，切到学情再回题库，题篮恢复为 2 题、已选 1 名学生。退出后草稿键清空。换 `teacher-b` 登录后题篮为 0，原账号草稿不在。批改台缺图卷出现「请先收卷拍照后再批改」。有图卷可在第 1 页和第 2 页之间切换，并与缺图卷来回切换，没有出现「原图暂时打不开」。1920 的 scrollWidth/clientWidth 为题库 1905/1905、学情 1920/1920、批改 1920/1920。1280 三处都是 1265/1265。两档业务 console error、CSP error、非预期 requestfailed 都是 0。测完停服，8788、9333、9334 无监听，临时脚本和配置目录已删除。8765、8776、8788、55433 无监听。这不是真机 8443。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。S07～S19 仍未开始。真机 8443 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。人工复核时长和费用未测。四项 CI 在开 PR 后另记。
- 指标对比：机器 Windows 11，Python 3.12.16，PostgreSQL 16，各 30 个成功样本，失败数 0。百分位按成功样本升序、向上取整。5 人异卷生成 0.259583 秒，合并 0.067075 秒，排版日志 26 毫秒，绘制日志 40 毫秒，tracemalloc 峰值 39486624 字节，5 页，HTTP POST 0.057272 秒。30 人批量生成 1.409086 秒，合并 0.323672 秒，排版 153 毫秒，绘制 169 毫秒，峰值 40384192 字节，30 页，HTTP POST 0.206974 秒。原图当前页 0.005008 秒，HTTP 单张 0.018328 秒，字节与落盘一致。30 人班级统计冷启动 0.097640 秒，暖 p50 0.082511 秒，暖 p95 0.102853 秒。学情 s01 冷启动 0.022630 秒，暖 p50 0.025463 秒，暖 p95 0.030709 秒。纸卷列表 limit=20 冷启动 0.077353 秒，暖 p50 0.083258 秒，暖 p95 0.108692 秒。missing 暖 p95 0.094424 秒。recheck 暖 p95 0.143132 秒。千卷 limit=20 冷启动 0.197742 秒，暖 p50 0.145356 秒，暖 p95 0.229321 秒，总数 1000。missing 与 recheck 各 333。EXPLAIN 暖执行最长的应用查询是当前判定 0.825 毫秒。写放大暖比值 1.1731。没有加索引前后的 HTTP 对照，因为没有新增索引。
- 人工复核与批准位置：敏感改动需人工看过。草稿键绑定当前账号，退出和换账号都会清掉旧草稿。列表和 PDF 只包含当前操作者有权看见的卷，PDF 不印姓名。撤权学情返回 403。`docs/approvals.md` 2026-12-13 行仍授权 M00～M03。`docs/WAIVERS.md` 仍无豁免。这两个文件本批没有修改。
- 回滚或关闭办法：不合并本分支。没有新迁移，不需要 down。没有新索引，不需要删索引。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI 全绿，保持 OPEN，不合入 main。不在本批启动 M04。

### 完成说明

- 改了什么：组卷草稿留在当前老师的这个标签页里。离开题库再回来会恢复，恢复前去掉已经不能出的题和看不见的学生。退出或换账号会清掉上一份草稿。收卷大图和学情筛选会取消过期请求。批量出卷在同一次请求里复用只读结果。1,000 卷的实测没有证明需要新索引，所以迁移停在 V032。
- 对应 US/AC：PERF-04、PERF-05、PERF-06、PERF-07、PERF-08。规格见 `02-paper.md` 与 `08-defects-performance.md`。本批没有新的 US/AC 编号。S07～S19 整行仍未开始。
- 命令和退出码：隔离 PostgreSQL 16 全量 `python -m unittest discover -s tests -v` 退出码 0，Ran 1060 tests in 176.018s，OK，0 失败，0 跳过。`apps/web` 的 `npm test` 退出码 0，42 个文件、203 项。`npm run build` 退出码 0。`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。无头 Edge 1920×1080 与 1280×800 均为 0 横向溢出、0 业务 console error、0 CSP error、0 非预期 requestfailed。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。S07～S19 未做。真机 8443 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。人工复核时长和费用未测。四项 CI 在开 PR 后另记。

G0 已开工（索引决策、组卷草稿、分段计时与综合回归）。
G1 未完成。
G2 未合入。
G3 未通过。

### 文档同步（M03 收口与知识库 M04 规格）

- 阶段与需求编号：文档同步。补记 PR #169（M03-B）已合入 main 的合并提交，收口 M00～M03 总览，并把用户已确认的知识库可维护架构与 M04-A / M04-B / M04-C 节奏写入规格。没有新的 US/AC 编号。不启动 M04 编码。
- 实际基线与分支：父提交 `449eb09ed6ab67873c7672313a212e8aaa978b4c`（PR #169 普通合并入 main）。分支 `docs/sync-m03-closure-and-knowledge-base-m04-spec`。本段写回时提交尚未产生，因此不写本批 SHA。
- 复现、预期和证据路径：本批不复现业务缺陷。预期是总览表写明 M03-A 与 M03-B 均已合入，M04～M08 仍为架构方案已细化、待后续正式编码授权。知识库细则在 `06-data.md`、`04-teaching.md`、`05-student.md`、`07-contracts.md`、`10-delivery.md` 和 `docs/spec-changelog.md`。`docs/approvals.md` 与 `docs/WAIVERS.md` 不改。M03-A 与 M03-B 交接正文保留合入前的记录。
- 已改文件及原因：`06-data.md` 写下 PostgreSQL 唯一真相源、V028 扩展、不可变卡片版本、作用域和草稿箱，并标明非当前已建表。`04-teaching.md` 写下左树右编、权限、OCR/AI 核验和知识包。`05-student.md` 对齐标准卡版本与学生只读已核准内容。`07-contracts.md` 增加三条 M04 拟定用例。`10-delivery.md` 写下 M04-A/B/C，并标明仍待正式编码授权。`docs/spec-changelog.md` 追加 2026-12-14 规格细化。`progress.md` 与 `progress.csv` 补上 PR #169 的合并提交 `449eb09ed6ab67873c7672313a212e8aaa978b4c`。没有改 Python、JS、SQL、锁文件或门禁脚本。
- 状态、数据迁移及兼容：开发状态为纯文档，待合入。无数据迁移，无行为兼容变更。编码授权仍是 M00～M03。M04～M08 不在当前编码范围内。G0 不声称业务路径已开工。G1 未完成。G2 未合入。G3 未通过。DEC-01、02、04、05、06 未签字。DEC-03 仍是已记录的同意。M-14 与 issue #47 仍打开。本批没有调用 GitHub Issues API。S07～S19 仍未开始。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。无 K12_PG_DSN，`K12_CHECK_PORT=8776`。`python scripts/smoke_docs.py` 退出码 0，输出 `SMOKE PASS`。`python scripts/check_boundaries.py` 退出码 0，输出 `LINT PASS`。`python scripts/check_logging.py` 退出码 0，输出 `M-04 PASS`。`git diff --check` 退出码 0。`powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`docs/exec-plans/active/qbank-2026-12-13` 的 Markdown 相对链接检查打印 `LINKS_OK`。`progress.csv` 为 139 条数据，每行 15 列。这次检查跑在完成说明数字写入之前；数字写入后再跑一遍同样的命令。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M04～M08 未获编码授权，未实现。S07～S19 仍未开始。真机 8443 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。四项 CI 在开 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-13 行仍授权 M00～M03。`docs/WAIVERS.md` 仍无豁免。这两个文件本批没有修改。知识库方案是规格记录，不是新的编码批准。
- 回滚或关闭办法：不合并本分支。没有新迁移。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI 全绿，保持 OPEN，不合入 main。不在本批启动 M04 编码。

### 完成说明

- 改了什么：台账写上 PR #169 的合并提交，M00～M03 编码批次在总览里收口。知识库的 PostgreSQL 关系骨架、不可变卡片版本、左树右编、OCR/AI 草稿箱和双向知识包写入规格。M04 拆成 M04-A、M04-B、M04-C。编码授权没有扩大。
- 对应 US/AC：没有新的 US/AC。M03 对应 PERF-01 至 PERF-08，代码已在 main。M04 仍是规格，不是已实现功能。S07～S19 整行仍未开始。
- 命令和退出码：`python scripts/smoke_docs.py` 退出码 0。`python scripts/check_boundaries.py` 退出码 0。`python scripts/check_logging.py` 退出码 0。`git diff --check` 退出码 0。`K12_CHECK_PORT=8776`、无 K12_PG_DSN 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。相对链接 `LINKS_OK`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M04 编码未做。S07～S19 未做。真机 8443 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。四项 CI 在开 PR 后另记。

G0 不声称业务路径已开工（本批只同步文档）。
G1 未完成。
G2 未合入。
G3 未通过。

### M04-A

- 阶段与需求编号：M04-A。知识库可维护底座：V033、知识点与解题方法、教材目录、不可变卡片、知识包预演与导出。不含 M04-B 左树右编，不含 M04-C OCR/AI 工作台，不含 M05～M08。
- 实际基线与分支：父提交 `c56fc7578080a99ea461804e750f55be0687e303`（PR #171 普通合并入 main）。分支 `feat/m04a-knowledge-maintainable-core-and-pack-api`。本段写回时提交尚未产生，因此不写本批 SHA。
- 复现、预期和证据路径：本批不是缺陷修复。预期是存量 `GET` / `POST` / `PUT /api/knowledge/points` 仍可调用，响应多出状态、版本和合并目标；目录成环、被引用硬删、缺预演绑定和包内容变化都拒绝且不写库；OCR 与 AI 草稿不能直接核准；教师看不见别人的私有卡；导出的知识包立刻再预演时 0 报错且 0 变更。证据是 `tests/knowledge/test_m04a_knowledge_core.py`、`tests/knowledge/test_v033_pg.py` 和本文件。
- 已改文件及原因：`backend/knowledge/` 增加 V033 成对迁移、规则、知识包标准库解析、内存库与 PostgreSQL 库。`backend/bootstrap/` 增加知识维护路由，并把知识包上传放宽到 10 MiB。`docs/approvals.md` 只追加 2026-12-14 一行。`00-index.md`、`10-delivery.md`、`progress.md`、`progress.csv`、`docs/spec-changelog.md`、`docs/implementation-matrix.md` 同步授权与实现。未改 `scripts/check.conf` 的 `PHASE_SLICES`，未改 `docs/WAIVERS.md`。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。迁移是 V033，带 down。存量 V028 行不回填。旧知识点接口保留。G0 已开工，范围是知识库维护 API。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m04a-pg` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m04a_scratch`，认证为 trust。先 `migrate up` 到 V033。`python -m unittest discover -s tests -v` 退出码 0，Ran 1065 tests，OK（1065 通过、0 失败、0 跳过）。其中 V033 做了两次 down 再 up。测完 `docker rm -f k12-m04a-pg`，55433 的 LISTENING 数为 0。`apps/web` 的 `npm test` 退出码 0，42 个文件、204 项通过。`npm run build` 退出码 0，vite 6.4.6，built in 2.15s。dist 不提交。`python scripts/export_openapi.py` 退出码 0。`python scripts/check_api_types.py --write` 退出码 0，无参复检输出 `api types match`。`python scripts/check_boundaries.py` 退出码 0，`LINT PASS`。`python scripts/check_logging.py` 退出码 0，`M-04 PASS`。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M04-B 与 M04-C 未做。M05～M08 未授权。S07～S19 仍未开始。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。四项 CI 在开 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-14 行授权 M04，不含 M05～M08，不替代 DEC-01、02、04、05、06，不构成 G3。`docs/WAIVERS.md` 未改。
- 回滚或关闭办法：不合并本分支。若已升到 V033，执行 `V033__knowledge_maintainable_core.down.sql` 后删除 `schema_migrations` 的 V033 行。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI 全绿，保持 OPEN，不合入 main。下一编码批是 M04-B，本批不启动。

### 完成说明

- 改了什么：V033 把知识点、解题方法、教材目录、不可变卡片和知识包导入记录放进同一套内存与 PostgreSQL 适配器，并加上管理员知识包预演导入和反向导出。
- 对应 US/AC：对应 M04 的知识与方法标注、权限、版本和迁移合同。有理数样本的左树右编留给 M04-B。S07～S19 整行仍未开始。
- 命令和退出码：隔离库 `python -m unittest discover -s tests -v` 退出码 0，1065 通过、0 失败、0 跳过。`apps/web` 的 `npm test` 退出码 0，204 项通过。`npm run build` 退出码 0。`check_boundaries.py` 与 `check_logging.py` 退出码 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M04-B、M04-C 与 M05～M08 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。四项 CI 在开 PR 后另记。

G0 已开工（知识库维护 API）。
G1 未完成。
G2 未合入。
G3 未通过。

### M04-A 审查修复

- 阶段与需求编号：M04-A 审查修复。仍在 M04-A 范围内，追加在 PR #172 原分支。不新增迁移，迁移保持 V001–V033。不新增第三方依赖。不含 M04-B 左树右编，不含 M04-C OCR/AI 工作台，不含 M05～M08。
- 实际基线与分支：父提交 `e137b3df0168678ed83fe7c0adb33fc33ba76474`。分支 `feat/m04a-knowledge-maintainable-core-and-pack-api`。本段写回时提交尚未产生，因此不写本批 SHA。
- 复现、预期和证据路径：五项都在本次范围内。普通教师调用四个新增写接口、教材节点写接口和知识包导入导出，预期 403 `permission_denied` 且零写入；存量 `GET` / `POST` / `PUT /api/knowledge/points`、`GET /api/knowledge/methods` 与 `GET /api/knowledge/points/{point_id}/impact` 仍为 signed_in。知识包快照只收 `org_standard`，导出不含 `teacher_private`，教师改自己的私有卡不改变管理员包的 `knowledge_revision`，标准包里出现 `teacher_private` 时预演 `valid=false`。已发布标准卡追加版本时 `card.title` 保持已发布标题，核准时才换成该版标题；导出读 `active_version_no`；非管理员详情只含已核准版本或本人版本。压缩包按真实解压字节中止，条目超过 2000 拒绝；PostgreSQL 导入事务持有 `pg_advisory_xact_lock(hashtext('k12.knowledge.pack'))`；同一 `operation_key` 与 `preview_token` 改 `publish` 返回 409 `pack_preview_changed`；上传 `Content-Length` 容差为 `_LIMIT + 65536`，解出的 zip 仍须 `<= 10 MiB`。证据是 `tests/knowledge/test_m04a_knowledge_core.py` 与本文件。
- 已改文件及原因：`backend/bootstrap/routes_knowledge.py` 把删除知识点、新建、更新、删除解题方法改为 `admin_only`，并把上传头容差对齐 `http_gate.py`。`backend/knowledge/memory_bank.py` 与 `backend/knowledge/pg_bank.py` 在对应方法入口校验管理员，已发布卡追加版本不改标题，核准时同步标题，非管理员看不到他人未审核标准版本，同一预演令牌的 `publish` 不一致时拒绝。`backend/knowledge/pg_rows.py` 的快照只导出标准卡，并读取已核准版本。`backend/knowledge/pack_io.py` 流式累计真实解压字节，限制条目数，并拒绝非 `org_standard` 卡片。`backend/knowledge/pack_plan.py` 增加 `publish_matches`。`tests/knowledge/test_m04a_knowledge_core.py` 锁定权限、私有卡隔离、已发布标题、真实导入、原子回滚和超限拦截。未改 `docs/approvals.md`、`docs/WAIVERS.md`、`scripts/check.conf`。OpenAPI 契约无变化。
- 状态、数据迁移及兼容：开发状态为当前批次的审查修复，待原 PR 合入。无新迁移。存量知识点读写保持 signed_in，响应仍含 `status`、`current_version`、`merged_into_id`。G0 已开工，范围是知识库维护 API。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m04a-pg2` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m04a_scratch`，认证为 trust。先 `migrate up` 到 V033。`python -m unittest discover -s tests -v` 退出码 0，Ran 1065 tests in 181.965s，OK（1065 通过、0 失败、0 跳过）。测完 `docker rm -f k12-m04a-pg2`，55433 的 LISTENING 数为 0。`apps/web` 的 `npm test` 退出码 0，42 个文件、204 项通过。`npm run build` 退出码 0，vite 6.4.6，built in 2.49s。dist 不提交。`python scripts/export_openapi.py` 退出码 0。`python scripts/check_api_types.py --write` 后再无参运行，输出 `api types match`。`python scripts/check_boundaries.py` 退出码 0，`LINT PASS`。`python scripts/check_logging.py` 退出码 0，`M-04 PASS`。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M04-B 与 M04-C 未做。M05～M08 未授权。S07～S19 仍未开始。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在推送到原 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-14 行仍授权 M04，不含 M05～M08，不替代 DEC-01、02、04、05、06，不构成 G3。该文件与 `docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支，只在原 PR #172 上追加提交。没有新迁移。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：把本修复推到原分支，等四项 CI 全绿，保持 PR #172 OPEN，不合入 main。不启动 M04-B。

### 完成说明

- 改了什么：四个新增写接口改为管理员。知识包只收标准卡，已发布标题和导出内容停在已核准版本。解压按真实字节限流，导入事务串行，同一预演改发布标志会拒绝。
- 对应 US/AC：对应 M04 的知识与方法标注、权限、版本和迁移合同。有理数样本的左树右编留给 M04-B。S07～S19 整行仍未开始。
- 命令和退出码：隔离库 `python -m unittest discover -s tests -v` 退出码 0，1065 通过、0 失败、0 跳过。`apps/web` 的 `npm test` 退出码 0，42 个文件、204 项通过。`npm run build` 退出码 0。`check_boundaries.py` 与 `check_logging.py` 退出码 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M04-B、M04-C 与 M05～M08 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在推送后另记。

G0 已开工（知识库维护 API）。
G1 未完成。
G2 未合入。
G3 未通过。

### M04-B

- 阶段与需求编号：M04-B。知识库左树右编工作台、离线 KaTeX 预览、七上数学「有理数」样本知识包与无损往返。不含 M04-C 的 OCR/AI 草稿箱和左图右文。不含 M05～M08。不新增迁移。迁移保持 V001–V033。不改 `requirements.txt`、`docs/approvals.md`、`docs/WAIVERS.md`、`scripts/check.conf`。不改 `apps/web/src/math_text.js`。
- 实际基线与分支：父提交 `8ee2597cd1e592a2cda1ede143f22cb2cf9dd040`（PR #172 普通合并入 main）。分支 `feat/m04b-knowledge-studio-and-rational-pack`。本段写回时提交尚未产生，因此不写本批 SHA。
- 依赖：按 RULES.md「依赖」。`apps/web/package.json` 只新增一项直接运行依赖 `katex` 0.19.1。用途是知识卡片详情和实时预览中的公式片段。许可证 MIT。正文结构（`##` / `###`、列表、段落、粗体、行内代码）用手写 React 节点渲染，不把用户正文交给 HTML。只有成对的 `$$...$$` 与 `$...$` 进入 `katex.renderToString`，选项为 `trust: false`、`throwOnError: false`。不用手写正则代替 KaTeX：正则盖不住绝对值分段、分数和乘方的排版，而结构本身已经是手写渲染。锁文件里的 `commander` 15.1.0 是 katex 命令行的嵌套依赖，许可证 MIT，浏览器包不包含 `commander` 字符串。`package.json` 与 `package-lock.json` 一起提交。Vite 对 woff、woff2、ttf、otf、eot 关闭 `data:` 内联，字体作为同源 `/assets/*.woff2` 发出。CSP 不放行 `data:` 字体。没有新的 Python 包。
- 复现、预期和证据路径：本批不是缺陷修复。预期是已登录用户打开 `/knowledge` 得到 200；管理员能预演并发布样本包，左树出现「有理数」和同名多节「习题课」，绝对值卡片有 `.katex`，本地字体为同源 200，追加版本后仍可看旧版，并带着 `point_id` 回到题库；教师能看已发布标准卡、能建个人卡，看不到管理员写操作和导入导出。证据是 `tests/knowledge/test_m04b_rational_pack.py`、`apps/web/tests/m04b_knowledge_studio.test.jsx` 和本文件。
- 已改文件及原因：`apps/web/src/math_rich_text.jsx` 与 `knowledge_*.jsx` 是工作台。`app_shell.jsx`、`routes.jsx`、`admin_page.jsx`、`teacher_page.jsx` 接上双入口和 `point_id`。`backend/bootstrap/http_app.py` 挂静态路由 `/knowledge`。`backend/bootstrap/routes_knowledge.py` 的卡片详情带上分块与出处，供历史版本只读查看。`apps/web/vite.config.js` 禁止把字体内联成 `data:`。`docs/fixtures/knowledge-packs/math-g7a-rational/` 是纯文本样本包。`tests/test_http_session.py` 与三个网页导航测试跟上入口。`tests/test_helvetica_font_contract.py` 与 `tests/test_kaiti_page.py` 仍要求仓库内没有提交的 `.ttf` / `.otf`，扫描时跳过 `node_modules`、`dist` 和 `.git`，因为 KaTeX 的字体只出现在安装目录和构建产物。未改 V028、V033 的 SQL。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。无新迁移。存量题库、批改台和学习报告的公式渲染仍走 `math_text.js`。G0 已开工，范围是知识库维护工作台。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m04b-pg` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m04b_scratch`，认证为 trust。`migrate up` 到 V033，共 33 条。`python -m unittest discover -s tests -v` 退出码 0，Ran 1067 tests in 186.027s，OK（1067 通过、0 失败、0 跳过）。其中 `MemoryRationalPackTest` 与 `PgRationalPackTest` 都是 ok。测完 `docker rm -f k12-m04b-pg`，55433 没有 LISTENING。`apps/web` 的 `npm test` 退出码 0，43 个文件、211 项通过。`npm run build` 退出码 0，vite 6.4.6，built in 2.10s。`dist/assets/` 有 20 个本地 `.woff2`，CSS 中 `data:font` 为 0。dist 被 gitignore，不提交。无头 Edge 1920×1080 与 1280×800：直接打开和刷新 `/knowledge` 均为 HTTP 200；两个视口打开绝对值卡片时 `.katex` 均为 3；请求到的 12 个字体响应全部是 `127.0.0.1:8788` 的 HTTP 200；横向溢出 0；业务 console error 0；CSP error 0；非预期 requestfailed 0；外网请求 0。测完已停 8788 与调试端口 9333。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出里 `python scripts/check_boundaries.py` 退出码 0，`LINT PASS`；`python scripts/check_logging.py` 退出码 0，`M-04 PASS`；`python scripts/smoke_docs.py` 退出码 0。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。其后 `python scripts/export_openapi.py` 退出码 0。无参 `python scripts/check_api_types.py` 退出码 0，输出 `api types match`。`python scripts/check_boundaries.py` 退出码 0，`LINT PASS`。`python scripts/check_logging.py` 退出码 0，`M-04 PASS`。`python scripts/smoke_docs.py` 退出码 0，`SMOKE PASS`。`git diff --check` 退出码 0。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M04-C 未开始。M05～M08 未授权。S07～S19 仍未开始。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-14 行仍授权 M04，不含 M05～M08，不替代 DEC-01、02、04、05、06，不构成 G3。该文件与 `docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支。没有新迁移。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI 全绿，保持 OPEN，不合入 main。不启动 M04-C。

### 完成说明

- 改了什么：知识库工作台接到主导航和管理后台。公式片段用离线 KaTeX 0.19.1 渲染。七上「有理数」样本包可以预演、发布，并导出后再预演为 0 变更。
- 对应 US/AC：对应 M04 的知识与方法标注、权限、版本和迁移合同，以及七上数学「有理数」样本。M04-C 与 S07～S19 仍未开始。
- 命令和退出码：隔离库 `python -m unittest discover -s tests -v` 退出码 0，1067 通过、0 失败、0 跳过。`apps/web` 的 `npm test` 退出码 0，43 个文件、211 项通过。`npm run build` 退出码 0。无头 Edge 两个视口的 `.katex` 均为 3，本地字体 200，CSP 为 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M04-C 与 M05～M08 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。

G0 已开工（知识库维护工作台）。
G1 未完成。
G2 未合入。
G3 未通过。

### M04-C

- 阶段与需求编号：M04-C。知识库 OCR / AI 草稿箱、左图右文人工核验工作台，以及同名或相似知识点提示（关联已有节点，或新建节点后再关联）。不含 M05～M08。不接外部付费 AI 或 OCR。识别草稿只经受控接口和本地合成夹具入库。不新增迁移。迁移保持 V001–V033。不新增 Python 或前端依赖。不改 `docs/approvals.md`、`docs/WAIVERS.md`、`scripts/check.conf`。不改题库、批改台、收卷与学情页面的核心逻辑。批改台只复用已导出的 `fitPhotoBox`。
- 实际基线与分支：父提交 `e5ee63d9ce0889152ef50c3b16dd3a0b0cf6eb70`（PR #173 普通合并入 main）。分支 `feat/m04c-knowledge-ocr-review-workbench`。本段写回时提交尚未产生，因此不写本批 SHA。
- 依赖：按 RULES.md「依赖」。没有新的 Python 包，也没有新的前端包。KaTeX 仍是 M04-B 已合入的 0.19.1。原图切片预览复用批改台 `fitPhotoBox`。公式预览复用 `MathRichText`，`trust` 仍为 false。
- 复现、预期和证据路径：本批不是缺陷修复。预期是管理员在 `/knowledge` 看到「待核验草稿箱 (N)」，能上传 PNG 或 JPEG 切片并录入 `origin` 为 `ocr` 或 `ai_draft` 的待核验草稿；左栏按容器等比完整显示原图，右栏给出来源、置信度、不确定原因、KaTeX 预览和同名知识点；核准后进入标准库并离开队列；退回已发布卡上的新建议时，已发布版本的标题和内容保持不变；普通教师看不到该入口。证据是 `tests/knowledge/test_m04c_review_workbench.py`、`apps/web/tests/m04c_knowledge_review.test.jsx` 和本文件。
- 已改文件及原因：`backend/knowledge/rules.py` 增加置信度校验、待核验队列组装和同名相似纯函数。`pg_rows.py` 的版本插入写出 V033 已有的 `ocr_crop_file_id`、`confidence`、`uncertainty_reason`，并提供把审阅状态标成 `rejected` 的更新。`memory_bank.py` 与 `pg_bank.py` 对称读写这三列，并实现绑定、退回和队列。`routes_knowledge.py` 的创建、追加版本和版本回传带上这三列。`routes_knowledge_review.py` 提供切片上传、按卡片和版本鉴权读图、待核验队列、绑定和退回。`http_gate.py` 放行该上传路径至 10 MiB。`knowledge_studio.jsx` 只在管理员下切换「标准库维护」与「待核验草稿箱」。`knowledge_review_workbench.jsx` 与 `knowledge_crop_viewer.jsx` 是核验台和原图栏。`api.openapi.json` 与 `api.types.ts` 由导出脚本重生。`m04b_knowledge_studio.test.jsx` 为队列接口补了空列表桩。未改 V028 与 V033 的 SQL。未改 `grade_photos.jsx` 与 `math_text.js`。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。无新迁移。`origin` 为 `ocr` 或 `ai_draft` 时，创建和追加版本都进入 `pending_review`，不改已有 `active_version_no`。已核准版本不能退回。尚无已发布版时，退回把卡片状态置回 `draft`。已有已发布版时，卡片状态、当前版本号和标题保持已发布值。G0 已开工，范围是草稿箱与左图右文核验工作台。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m04c-pg` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m04c_scratch`，认证为 trust。`migrate up` 到 V033，共 33 条。`python -m unittest discover -s tests -v` 退出码 0，Ran 1070 tests in 193.649s，OK（1070 通过、0 失败、0 跳过）。测完 `docker rm -f k12-m04c-pg`，55433 没有 LISTENING。`apps/web` 的 `npm test` 退出码 0，44 个文件、214 项通过。`npm run build` 退出码 0，vite 6.4.6，built in 3.03s。`dist/assets/` 有 20 个本地 `.woff2`，CSS 中 `data:font` 为 0。dist 被 gitignore，不提交。无头 Edge 在临时内存服务 `127.0.0.1:8788` 上走查 1920×1080 与 1280×800。管理员导入七上「有理数」样本包后录入一条标题含「绝对值」的 OCR 草稿。原图 `GET /api/knowledge/cards/ocr-mxnp3fbv/versions/1/crop-image` 为 HTTP 200、`image/png`。自然尺寸 80×40。1920 下显示 508×254，框内 799×254，比例保持。全屏 1873×937，Esc 退出。1280 下显示 479×240，框内 479×254，比例 0.9979。两个视口 `.katex` 均为 1。1920 请求到的 3 个字体（KaTeX_Math-Italic、KaTeX_Size4-Regular、KaTeX_Main-Regular）都是 `127.0.0.1:8788` 的 HTTP 200。1280 沿用同一文档，没有新的字体请求。两个管理员宽度和两个教师宽度的 `scrollWidth` 都等于 `clientWidth`。业务 console error 为 0。CSP error 为 0。非预期 requestfailed 为 0。控制台只有既有的 Permissions-Policy `interest-cohort` 提示，响应头未改。相似提示为「绝对值 · 相似 · 第一章 有理数」，点击「关联此知识点」。退回另一条草稿后，已发布卡标题仍是「绝对值」。核准并发布后队列为「待核验草稿箱 (0)」。教师两个视口都没有「待核验草稿箱」，页面是「标准库查阅」。测完已停 8788 与调试端口 9333。`python scripts/export_openapi.py` 退出码 0。`python scripts/check_api_types.py --write` 后，无参 `python scripts/check_api_types.py` 退出码 0，输出 `api types match`。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出里 `python scripts/check_boundaries.py` 退出码 0，`LINT PASS`；`python scripts/check_logging.py` 退出码 0，`M-04 PASS`；`python scripts/smoke_docs.py` 退出码 0。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。其后单独再跑 `python scripts/check_boundaries.py` 退出码 0，`LINT PASS`。`python scripts/check_logging.py` 退出码 0，`M-04 PASS`。`python scripts/smoke_docs.py` 退出码 0，`SMOKE PASS`。无参 `python scripts/check_api_types.py` 退出码 0，输出 `api types match`。`git diff --check` 退出码 0。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M05～M08 未授权。S07～S19 仍未开始。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-14 行仍授权 M04，不含 M05～M08，不替代 DEC-01、02、04、05、06，不构成 G3。该文件与 `docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支。没有新迁移。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI 全绿，保持 OPEN，不合入 main。不启动 M05。

### 完成说明

- 改了什么：V033 已有的切片、置信度和不确定原因在内存与 PostgreSQL 上完整读写。管理员可上传受控原图并在左图右文工作台核验、关联或新建知识点，再核准发布或退回。
- 对应 US/AC：对应 M04 的知识与方法标注、权限、版本和迁移合同。M05～M08 与 S07～S19 仍未开始。
- 命令和退出码：隔离库 `python -m unittest discover -s tests -v` 退出码 0，1070 通过、0 失败、0 跳过。`apps/web` 的 `npm test` 退出码 0，44 个文件、214 项通过。`npm run build` 退出码 0。无头 Edge 两个视口原图 HTTP 200、等比无裁切、`.katex` 均为 1、CSP 为 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M05～M08 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。

G0 已开工（草稿箱与左图右文核验工作台）。
G1 未完成。
G2 未合入。
G3 未通过。

### M04-C 审查修复

- 阶段与需求编号：M04-C 审查修复。仍在 M04-C 范围内，追加在 PR #174 原分支。不新增迁移，迁移保持 V001–V033。不新增 Python 或前端依赖。不含 M05～M08。不改 `docs/approvals.md`、`docs/WAIVERS.md`、`scripts/check.conf`。
- 实际基线与分支：父提交 `e52bca11483191871ba4b0a3ad5c7de61acbff93`。分支 `feat/m04c-knowledge-ocr-review-workbench`。本段写回时提交尚未产生，因此不写本批 SHA。
- 复现、预期和证据路径：三处都在本次范围内。原图切片标识必须落在独立的 `kcrop-` 命名空间，普通教师不能在私有卡或建议卡上挂上任意 `file_id`，管理员也不能写入非 `kcrop-` 标识；读取切片的接口在打开文件前拒绝一切不以 `kcrop-` 开头的标识，因此历史行里的学生收卷图不会被读出。核验时先改字再核准，旧版 `pending_review` 不得把已核准的更高版本留在待核验队列；管理员退回只作用于 `org_standard`。相似知识点为空时，右侧仍能新建知识点并关联。证据是 `tests/knowledge/test_m04c_review_workbench.py`、`apps/web/tests/m04c_knowledge_review.test.jsx` 和本文件。
- 已改文件及原因：`backend/bootstrap/routes_knowledge_review.py` 的上传只用 `store_bytes` 写入 `kcrop-` 加内容摘要前 16 位，读回失败则返回 `file_missing`，不再调用会生成 `file-` 的 `files.add`；按版本读图前要求标识以 `kcrop-` 开头，否则 404。`backend/knowledge/rules.py` 新增 `checked_crop_file_id`：空字符串保持为空，非空且角色不是管理员则 `permission_denied`，非空且不匹配 `^kcrop-[a-z0-9_-]{8,64}$` 则 `validation_failed`。`pending_for_queue` 只把版本号高于 `active_version_no` 且状态为 `pending_review` 的版本视为待核验；仅当卡片状态为 `pending_review`、当前版本号为 0 且版本列表非空时，才回退取最后一版。`memory_bank.py` 与 `pg_bank.py` 在创建和追加版本时调用该校验，并拒绝退回 `teacher_private`。`backend/practice/adapters/pg_files.py` 的 `read` 对匹配 `kcrop-` 的标识直接读磁盘，不要求 `files` 表有行，这样设置了 `K12_FILE_DIR` 时 `store_bytes` 之后能读回；`file-` 收卷图仍必须先有表行。`knowledge_review_workbench.jsx` 把「新建知识点并关联」移出相似列表条件：有匹配时照常列出并提供「关联此知识点」，没有匹配时显示「当前标题未匹配到已有知识点，可直接新建并关联」。未改 V028 与 V033 的 SQL。OpenAPI 契约无变化。
- 状态、数据迁移及兼容：开发状态为当前批次的审查修复，待原 PR 合入。无新迁移。空的切片标识仍然允许。已核准的更高版本使更低的待核验草稿不再滞留队列。G0 已开工，范围是草稿箱与左图右文核验工作台。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m04c-pg2` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m04c_scratch`，认证为 trust。先 `migrate up` 到 V033，共 33 条。`python -m unittest discover -s tests -v` 退出码 0，Ran 1071 tests in 187.323s，OK（1071 通过、0 失败、0 跳过）。测完 `docker rm -f k12-m04c-pg2`，55433 的 LISTENING 数为 0。`apps/web` 的 `npm test` 退出码 0，44 个文件、216 项通过。`npm run build` 退出码 0，vite 6.4.6，built in 2.33s。dist 不提交。`python scripts/export_openapi.py` 退出码 0。无参 `python scripts/check_api_types.py` 退出码 0，输出 `api types match`，`api.openapi.json` 与 `api.types.ts` 无改动。`python scripts/check_boundaries.py` 退出码 0，`LINT PASS`。`python scripts/check_logging.py` 退出码 0，`M-04 PASS`。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。数字写入后再跑 `python scripts/check_boundaries.py` 退出码 0，`LINT PASS`。`python scripts/check_logging.py` 退出码 0，`M-04 PASS`。`python scripts/smoke_docs.py` 退出码 0，`SMOKE PASS`。无参 `python scripts/check_api_types.py` 退出码 0，输出 `api types match`。`git diff --check` 退出码 0。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M05～M08 未授权。S07～S19 仍未开始。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在推送到原 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-14 行仍授权 M04，不含 M05～M08，不替代 DEC-01、02、04、05、06，不构成 G3。该文件与 `docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支，只在原 PR #174 上追加提交。没有新迁移。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：把本修复推到原分支，等四项 CI 全绿，保持 PR #174 OPEN，不合入 main。不启动 M05。

### 完成说明

- 改了什么：切片标识改为独立的 `kcrop-`，普通教师不能挂任意文件，读图接口不读学生收卷图。改字后再核准时，旧的待核验版本不再把卡片留在队列里。没有相似知识点时仍可新建并关联。
- 对应 US/AC：对应 M04 的知识与方法标注、权限、版本和迁移合同。M05～M08 与 S07～S19 仍未开始。
- 命令和退出码：隔离库 `python -m unittest discover -s tests -v` 退出码 0，1071 通过、0 失败、0 跳过。`apps/web` 的 `npm test` 退出码 0，44 个文件、216 项通过。`npm run build` 退出码 0。`check_boundaries.py` 与 `check_logging.py` 退出码 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M05～M08 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在推送后另记。

G0 已开工（草稿箱与左图右文核验工作台）。
G1 未完成。
G2 未合入。
G3 未通过。

### M05-A

- 阶段与需求编号：M05-A。一级错题中心、独立错因归因，以及「原题订正」与「新题独立验证」状态机。不含 M05-B（个性化组题与共同加个性发卷）、M05-C（L1–L5 掌握度、新六维能力与固定发布版报告）和 M06～M08。不新增 Python 或前端依赖。不改 `docs/WAIVERS.md`、`scripts/check.conf`。不改现有 M04 知识库页面。
- 实际基线与分支：基线 `52bb20c151c752c175cddebff2734ee03372db59`。分支 `feat/m05a-mistake-center-and-independent-verification`。本段写回时提交尚未产生，因此不写本批 SHA。
- 依赖：按 RULES.md「依赖」。没有新的 Python 包，也没有新的前端包。
- 复现、预期和证据路径：本批不是缺陷修复。预期是教师确认且不待复核的错题进入错题中心；原题订正判对只到已订正；同一题不能当作独立验证；掌握必须先有一道不同新题的教师确认正确；零个有效错题时比率是 null；越权返回 403 且不带姓名、学号或无权数量。证据是 `tests/practice/test_v034_pg.py`、`tests/test_m05a_mistake_center.py`、`apps/web/tests/m05a_mistakes_page.test.jsx` 和本文件。
- 已改文件及原因：`V034__mistake_center_and_verification.sql` 与成对 down 新建 `mistake_records`、`mistake_events`，无外键、不回填。`backend/practice/domain/mistake.py` 放准入、订正、独立验证和掌握规则。`mistake_query.py`、`mistake_actions.py`、`mistake_sync.py`、`mistake_commit.py` 是查询、发卷、批改钩子和审计。`memory_mistakes.py` 与 `pg_mistakes.py` 对称存储。`decide.py` 在教师结论写入后同步错题状态。`routes_mistakes.py` 提供列表、详情、归因、原题订正、独立验证和掌握判定。`http_errors.py` 把 `same_question_not_verification` 与 `independent_verification_required` 映到 409。`/mistakes` 进入 SPA 回退。网页新增 `mistakes_page.jsx`，主导航在「学生学情」上方加入「错题中心」。`api.openapi.json` 与 `api.types.ts` 由导出脚本重生。`docs/approvals.md` 追加 2026-12-15 授权行，原有三行和表底声明未改。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。迁移到 V034。V034 之前的已确认错题在查询时按授权范围物化为待订正，不批量改写旧表。首次错判保留。源题改判为正确时状态变为 invalidated，并追加 `reverted_by_correction`。G0 已开工，范围是错题中心与独立验证。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m05a-pg` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m05a_scratch`，认证为 trust。`migrate up` 到 V034，输出 `up V001` 至 `V034`。`python -m unittest discover -s tests -v` 退出码 0，Ran 1076 tests in 213.169s，OK（1076 通过、0 失败、0 跳过）。测完 `docker rm -f k12-m05a-pg`，55433 的 LISTENING 数为 0。`apps/web` 的 `npm test` 退出码 0，45 个文件、219 项通过。`npm run build` 退出码 0，vite 6.4.6，built in 2.24s。dist 被 gitignore，不提交。无头 Edge 在临时内存服务 `127.0.0.1:8788` 上走查 1920×1080 与 1280×800。直接打开和刷新 `/mistakes` 均为 HTTP 200。登录后筛选题型、保存「概念没分清」、发放原题订正卷、选择列出的新题发放独立验证卷，详情区出现「待独立验证」，页面有「原题重做不算独立验证」。1920 的 scrollWidth 与 clientWidth 都是 1905。1280 都是 1265。两个视口横向溢出为 0，业务 console error 为 0，CSP error 为 0，非预期 requestfailed 为 0。测完已停 8788 与调试端口 9333。`python scripts/export_openapi.py` 与 `python scripts/check_api_types.py --write` 已在本批执行，无参 `python scripts/check_api_types.py` 输出 `api types match`。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出里 `python scripts/check_boundaries.py` 退出码 0，`LINT PASS`；`python scripts/check_logging.py` 退出码 0，`M-04 PASS`；`python scripts/smoke_docs.py` 退出码 0。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M05-B、M05-C 与 M06～M08 未实施。S07～S19 仍未开始。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-15 行记录原话「确认授权开启 M05，按 M05-A → M05-B → M05-C 推进」。该行授权 M05-A、M05-B、M05-C，不含 M06～M08，不替代 DEC-01、02、04、05、06，不构成 G3。`docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支。需要撤回迁移时执行成对的 `V034__mistake_center_and_verification.down.sql`，按逆序删除 `mistake_events` 与 `mistake_records`。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI（check、review-import、postgres、deps-audit）全绿，保持 OPEN，不合入 main。不启动 M05-B。

### 完成说明

- 改了什么：V034 落下错题档案和不可变事件。教师确认的非全对作答进入错题中心。原题订正判对只到已订正。掌握必须先完成一道不同新题的独立验证。教师归因与 AI 解释分栏存放。`/mistakes` 提供筛选、归因、发卷和状态操作。
- 对应 US/AC：对应 US-05 的后续练习安排，以及 `03-analytics.md`「错题与验证」和统计字典「订正与验证」。M05-B、M05-C 与 M06～M08 未实施。
- 命令和退出码：隔离库 `python -m unittest discover -s tests -v` 退出码 0，1076 通过、0 失败、0 跳过。`apps/web` 的 `npm test` 退出码 0，45 个文件、219 项通过。`npm run build` 退出码 0。无头 Edge 两个视口打开与刷新 `/mistakes` 均为 HTTP 200，横向溢出、业务 console error、CSP error、非预期 requestfailed 均为 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M05-B、M05-C 与 M06～M08 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。

G0 已开工（错题中心与独立验证）。
G1 未完成。
G2 未合入。
G3 未通过。

### M05-A 审查修复

- 阶段与需求编号：M05-A 审查修复。仍在 M05-A 范围内，追加在 PR #175 原分支。不新增迁移，迁移保持 V001–V034。不新增 Python 或前端依赖。不含 M05-B、M05-C 与 M06～M08。不改 `docs/approvals.md`、`docs/WAIVERS.md`、`scripts/check.conf`。不改现有 M04 知识库页面。
- 实际基线与分支：父提交 `c23afd7f41f1af800b4ac731a8d5533c0b110d9a`。分支 `feat/m05a-mistake-center-and-independent-verification`。本段写回时审查修复提交尚未产生，因此不写本批 SHA。
- 复现、预期和证据路径：四处都在本次范围内。错题中心发出的订正卷和独立验证卷印该生学号，不印姓名。已撤销或源题待复核时，发卷和判定掌握在写卷之前拒绝，不留下孤儿卷。默认列表不含已撤销记录，`total` 与 `summary.total_mistakes` 一致；只有显式 `status=invalidated` 才返回撤销记录，且有效错题分母仍是 0、比率是 null。答案未核准的题不进入独立验证候选，也不能用来发验证卷。证据是 `tests/test_m05a_mistake_center.py` 和本文件。
- 已改文件及原因：`backend/bootstrap/routes_mistakes.py` 的发卷改为调用 `practice_http._external_id`，与正常出卷、批量出卷和 follow_up 使用同一学号。`mistake_actions.py` 在 `open_paper` 之前拒绝 `invalidated`（409 `invalid_action`）和源题待复核（409 `decision_needs_recheck`）；`set_mastery` 在待复核时同样拒绝且不写状态。发放前还要求 `answer_approved`。`mistake_query.py` 在未传状态时从列表、条数中排除 `invalidated`；候选新题同时要求题干核准、答案核准且未停用。`tests/test_m05a_mistake_center.py` 锁住学号、零造卷、默认列表与追溯查询、以及答案未核准。OpenAPI 路径没有变化。
- 状态、数据迁移及兼容：开发状态为当前批次的审查修复，待原 PR 合入。无新迁移。历史错题行不回填。默认列表不再展示已撤销错题，显式状态筛选仍可追溯。G0 已开工，范围是错题中心与独立验证。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m05a-pg2` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m05a_scratch`，认证为 trust。`migrate up` 到 V034，输出 `up V001` 至 `V034`。`python -m unittest discover -s tests -v` 退出码 0，Ran 1076 tests in 193.631s，OK（1076 通过、0 失败、0 跳过）。测完 `docker rm -f k12-m05a-pg2`，55433 的 LISTENING 数为 0。`apps/web` 的 `npm test` 退出码 0，45 个文件、219 项通过。`npm run build` 退出码 0，vite 6.4.6，built in 2.11s。dist 被 gitignore，不提交。`python scripts/export_openapi.py` 退出码 0。无参 `python scripts/check_api_types.py` 输出 `api types match`。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。数字写入后再跑 `python scripts/check_boundaries.py` 退出码 0，`LINT PASS`。`python scripts/check_logging.py` 退出码 0，`M-04 PASS`。`python scripts/smoke_docs.py` 退出码 0，`SMOKE PASS`。无参 `python scripts/check_api_types.py` 退出码 0，输出 `api types match`。`git diff --check` 退出码 0。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M05-B、M05-C 与 M06～M08 未实施。S07～S19 仍未开始。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在推送到原 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-15 行仍是 M05 授权，不含 M06～M08，不替代 DEC-01、02、04、05、06，不构成 G3。该文件与 `docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支，只在原 PR #175 上追加提交。没有新迁移。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：把本修复推到原分支，等四项 CI 全绿，保持 PR #175 OPEN，不合入 main。不启动 M05-B。

### 完成说明

- 改了什么：错题中心发卷印学号。已撤销或待复核时先拒绝，不写孤儿卷。默认列表只留有效错题，条数与有效错题数一致。答案未核准的题不能当作独立验证新题。
- 对应 US/AC：对应 US-05 的后续练习安排，以及 `03-analytics.md`「错题与验证」和统计字典「订正与验证」。M05-B、M05-C 与 M06～M08 未实施。
- 命令和退出码：隔离库 `python -m unittest discover -s tests -v` 退出码 0，1076 通过、0 失败、0 跳过。`apps/web` 的 `npm test` 退出码 0，45 个文件、219 项通过。`npm run build` 退出码 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M05-B、M05-C 与 M06～M08 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在推送后另记。

G0 已开工（错题中心与独立验证）。
G1 未完成。
G2 未合入。
G3 未通过。

### M05-B

- 阶段与需求编号：M05-B。整班同卷、共同题加个性题、完全个性三种组题预览，以及逐人差异化冻结发卷。对应 `02-paper.md`「组卷前后」第 2 条与第 3 条，以及 `07-contracts.md`「个性组题」。不含 M05-C（L1–L5 掌握度、新六维能力与固定发布版报告）和 M06～M08。不新增 Python 或前端依赖。不改 `docs/approvals.md`、`docs/WAIVERS.md`、`scripts/check.conf`。不改现有 M04 知识库页面。
- 实际基线与分支：基线 `9661624846c9cb3493574b8596f2bed2789e8d28`。分支 `feat/m05b-personalized-compose-and-batch-issue`。本段写回时提交尚未产生，因此不写本批 SHA。
- 依赖：按 RULES.md「依赖」。没有新的 Python 包，也没有新的前端包。没有新迁移。迁移保持 V001–V034。
- 复现、预期和证据路径：本批不是缺陷修复。预期是预览只读，三种模式卷内不重复、卷间可共题，只选双核准未停用同科题。没有已确认作答证据时按通用均衡候选推荐，不把缺样本写成能力不足。候选不足返回缺口，不重复塞题。锁定项在再次预览时保留。越权 403 且零写入。`student_items` 为空时整班同卷保持原契约。非空时逐人冻结各自题单，同一操作键可补发失败学生，改题单返回 409 `batch_intent_conflict`。证据是 `tests/test_m05b_personalized_compose.py`、`apps/web/tests/m05b_personalized_compose.test.jsx` 和本文件。
- 已改文件及原因：`backend/practice/application/personalized_compose.py` 是只读预演。`backend/bootstrap/routes_personalized.py` 提供 `POST /api/practice/papers/personalized-preview`。`routes_practice.py` 的 `BatchIssueBody` 增加可选 `student_items`。`batch_issue.py` 增加逐人预检。`batch_http.py` 在逐人题单非空时写入排序后的意图摘要，并按学生各自题单发卷。空列表仍走原来的整班同卷。`apps/web/src/personalized_compose_panel.jsx` 在题库首页提供展开入口，预览里可以锁定、换题、移除和调整顺序，确认后调用既有批量发卷与合并打印。`teacher_page.jsx` 只挂上这个入口。`api.openapi.json` 与 `api.types.ts` 由导出脚本重生。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。无新迁移。存量 `POST /api/practice/papers/batch` 不传 `student_items` 时意图摘要与发卷路径保持不变。G0 已开工，范围是个性化组题与逐人差异化发卷。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m05b-pg` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m05b_scratch`，认证为 trust。`migrate up` 到 V034，输出 `up V001` 至 `V034`。`python -m unittest discover -s tests -v` 退出码 0，Ran 1080 tests in 220.287s，OK（1080 通过、0 失败、0 跳过）。测完 `docker rm -f k12-m05b-pg`，55433 的 LISTENING 数为 0。`apps/web` 的 `npm test` 退出码 0，46 个文件、222 项通过。`npm run build` 退出码 0，vite 6.4.6，built in 3.42s。dist 被 gitignore，不提交。无头 Edge 在临时内存服务 `127.0.0.1:8788` 上走查 1920×1080 与 1280×800。首页展开个性化组题，生成共同加个性预览，两名学生都有题单和选题理由，换一题后确认发卷，两名学生都显示成功。1920 的 scrollWidth 与 clientWidth 都是 1905。1280 都是 1265。两个视口横向溢出为 0，业务 console error 为 0，CSP error 为 0，非预期 requestfailed 为 0。未登录时浏览器对会话探测记了一条 401 资源行，页面随即进入登录，应用代码没有 `console.error`。测完已停 8788 与调试端口 9333，并删除临时脚本与目录。`python scripts/export_openapi.py` 与 `python scripts/check_api_types.py --write` 已在本批执行，无参 `python scripts/check_api_types.py` 输出 `api types match`。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出写明 `LINT MUST PASS`（`python scripts/check_boundaries.py` exit 0）、`M-04 MUST PASS`（`python scripts/check_logging.py` exit 0）和 `python scripts/smoke_docs.py` exit 0。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。数字写入后再跑 `python scripts/check_boundaries.py` 退出码 0，`LINT PASS`。`python scripts/check_logging.py` 退出码 0，`M-04 PASS`。`python scripts/smoke_docs.py` 退出码 0，`SMOKE PASS`。无参 `python scripts/check_api_types.py` 退出码 0，输出 `api types match`。`git diff --check` 退出码 0。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M05-C 与 M06～M08 未实施。S07～S19 仍未开始。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-15 行记录原话「确认授权开启 M05，按 M05-A → M05-B → M05-C 推进」。该行授权 M05-A、M05-B、M05-C，不含 M06～M08，不替代 DEC-01、02、04、05、06，不构成 G3。该文件与 `docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支。没有新迁移。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI（check、review-import、postgres、deps-audit）全绿，保持 OPEN，不合入 main。不启动 M05-C。

### 完成说明

- 改了什么：三种组题可以先只读预览。共同题按数量或比例取整。候选不够就标出缺口。没有已确认作答时按通用候选推荐。教师锁定、换题、移题后再逐人冻结发卷。中途失败可以只补发失败的学生。合并打印仍用原来的打印包。
- 对应 US/AC：对应 `02-paper.md`「组卷前后」第 2 条与第 3 条，以及 `07-contracts.md`「个性组题」。M05-C 与 M06～M08 未实施。
- 命令和退出码：隔离库 `python -m unittest discover -s tests -v` 退出码 0，1080 通过、0 失败、0 跳过。`apps/web` 的 `npm test` 退出码 0，46 个文件、222 项通过。`npm run build` 退出码 0。无头 Edge 两个视口横向溢出、业务 console error、CSP error、非预期 requestfailed 均为 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M05-C 与 M06～M08 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。

G0 已开工（个性化组题与逐人差异化发卷）。
G1 未完成。
G2 未合入。
G3 未通过。

### M05-C

- 阶段与需求编号：M05-C。L1–L5 掌握度档案、新六维能力与学习习惯，以及固定发布版报告。对应 `03-analytics.md`「判断和报告」、`06-data.md`、`07-contracts.md` 与 `10-delivery.md`。不含 M06～M08。不建学生端账号，不建课堂演示。不新增 Python 或前端依赖。不改 `docs/approvals.md`、`docs/WAIVERS.md`、`scripts/check.conf`。不改现有 M04 知识库页面。
- 实际基线与分支：基线 `b8ed899e37f565cae86ac6a8e876205e290718d4`。分支 `feat/m05c-mastery-and-report-editions`。本段写回时提交尚未产生，因此不写本批 SHA。
- 依赖：按 RULES.md「依赖」。没有新的 Python 包，也没有新的前端包。V035 成对迁移，无外键，不回填，不改写既有表。
- 复现、预期和证据路径：本批不是缺陷修复。预期是零证据建议为 `insufficient_evidence`，不默认 L3。教师确认后才写入确认等级并锁存证据摘要。新错题或改判标出证据变化和退步，不覆盖原确认。新六维缺证据时分数为 null。旧版能力分保持原义。存在待复核题时发布返回 409 `report_has_pending_recheck` 且零写入。发布 v1 后底层证据变化可暂停外发，再发布 v2。v1 快照不变。网页与该版 PDF 版号一致。越权 403 且零泄露。既有学习报告、报告 PDF、评语、阶段成绩和家长分享链接保持原契约。证据是 `tests/test_m05c_mastery_and_report_editions.py`、`tests/practice/test_v035_pg.py`、`apps/web/tests/m05c_mastery_and_editions.test.jsx` 和本文件。
- 已改文件及原因：`V035__mastery_and_report_editions.sql` 与成对 down 新建两张表。`backend/practice/domain/mastery.py` 与 `report_edition.py` 放等级、新六维和学习习惯规则。`mastery_archive.py` 与 `report_editions.py` 是用例。`memory_mastery.py`、`pg_mastery.py`、`memory_editions.py`、`pg_editions.py` 是对称存储。`routes_report_editions.py` 提供掌握度与发布版路由。`report_pdf.py` 增加固定版渲染，不改原报告 PDF。`learning_report_page.jsx` 挂上 `mastery_panel.jsx` 与 `report_editions_panel.jsx`。`api.openapi.json` 与 `api.types.ts` 由导出脚本重生。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。V035 只建新表。旧报告读取、旧 PDF、评语保存、阶段成绩和家长分享链接不改。G0 已开工，范围是掌握度、新六维与固定发布版报告。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m05c-pg` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m05c_scratch`，认证为 trust。`migrate up` 到 V035，输出 `up V001` 至 `V035`。`python -m unittest discover -s tests -v` 退出码 0，Ran 1084 tests in 243.436s，OK（1084 通过、0 失败、0 跳过）。测完 `docker rm -f k12-m05c-pg`，55433 的 LISTENING 数为 0。`apps/web` 的 `npm test` 退出码 0，47 个文件、224 项通过。`npm run build` 退出码 0，vite 6.4.6，built in 2.90s。dist 被 gitignore，不提交。无头 Edge 在临时内存服务 `127.0.0.1:8788` 上走查 1920×1080 与 1280×800。登录后进入学习报告，确认 L2 掌握度，看到新六维在无分数时显示证据不足，发布正式版 v1，查看该版并下载 PDF。PDF 为 HTTP 200、`application/pdf`，含 `edition v1`。1920 的 scrollWidth 与 clientWidth 都是 1905。1280 都是 1265。两个视口横向溢出为 0，业务 console error 为 0，CSP error 为 0，非预期 requestfailed 为 0。未登录时浏览器对会话探测记了一条 401 资源行，页面随即进入登录，应用代码没有 `console.error`。测完已停 8788 与调试端口 9333，并删除临时脚本与目录。`python scripts/export_openapi.py` 与 `python scripts/check_api_types.py --write` 已在本批执行，无参 `python scripts/check_api_types.py` 输出 `api types match`。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出写明 `LINT MUST PASS` 与 `M-04 MUST PASS`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。数字写入后再跑 `python scripts/check_boundaries.py` 退出码 0，`LINT PASS`。`python scripts/check_logging.py` 退出码 0，`M-04 PASS`。`python scripts/smoke_docs.py` 退出码 0，`SMOKE PASS`。无参 `python scripts/check_api_types.py` 退出码 0，输出 `api types match`。`git diff --check` 退出码 0。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M06～M08 未实施。S07～S19 仍未开始。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-15 行记录原话「确认授权开启 M05，按 M05-A → M05-B → M05-C 推进」。该行授权 M05-A、M05-B、M05-C，不含 M06～M08，不替代 DEC-01、02、04、05、06，不构成 G3。该文件与 `docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支。需要撤回时执行 V035 down，只删除 `report_publications` 与 `student_mastery_records`。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI（check、review-import、postgres、deps-audit）全绿，保持 OPEN，不合入 main。不启动 M06。

### 完成说明

- 改了什么：教师可以按知识点和做题方法确认 L1 到 L5。没有足够证据时单列证据不足，系统不代为确认。新六维和学习习惯与旧评语分开。正式报告发布后内容固定。证据变了可以暂停外发，再发更正版。网页和 PDF 都标出同一版号。
- 对应 US/AC：对应 `03-analytics.md`「判断和报告」，以及 S20、S21、S22、S26、S27、S30、S32、A03、A04。M06～M08 未实施。
- 命令和退出码：隔离库 `python -m unittest discover -s tests -v` 退出码 0，1084 通过、0 失败、0 跳过。`apps/web` 的 `npm test` 退出码 0，47 个文件、224 项通过。`npm run build` 退出码 0。无头 Edge 两个视口横向溢出、业务 console error、CSP error、非预期 requestfailed 均为 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M06～M08 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。

G0 已开工（掌握度、新六维与固定发布版报告）。
G1 未完成。
G2 未合入。
G3 未通过。

### M06-A

- 阶段与需求编号：M06-A。备课教案、课程小班、课次记录与课堂练习。对应 `04-teaching.md`「一课如何组织」与「课堂练习」，以及 `06-data.md`、`07-contracts.md`、`10-delivery.md`。不含 M06-B、M06-C 与 M07～M08。不新增 Python 或前端依赖。不改 `docs/WAIVERS.md`、`scripts/check.conf`。不改现有 M04 知识库页面。
- 实际基线与分支：基线 `48e87e6be08536e0c1ad7cfbba4150049109448b`。分支 `feat/m06a-teaching-plans-courses-and-sessions`。本段写回时提交尚未产生，因此不写本批 SHA。
- 依赖：按 RULES.md「依赖」。没有新的 Python 包，也没有新的前端包。V036 成对迁移，无外键，不回填，不改写既有表。
- 复现、预期和证据路径：本批不是缺陷修复。预期是机构模板与个人备课分开。从教案创建课次时深拷贝步骤。改课次不改模板，改模板不改历史课次。跨教师读取或修改他人 `teacher_private` 教案返回 403。临时小班校验逐生授权，不改 `students.class_name`。出勤不生成试卷、老师结论、课堂练习记录或考试成绩。备课预览只读，课次状态保持 `planned`。围观、口头观察或无照片的本人实作提交结论返回 409 `classroom_evidence_required`。课堂练习照片编号以 `cact-` 开头，读取带 `nosniff`。结果来源是 `classroom_practice`，不写入 `student_exam_scores`。越权 403 且零泄露。证据是 `tests/test_m06a_teaching_sessions.py`、`tests/practice/test_v036_pg.py`、`apps/web/tests/m06a_teaching_page.test.jsx` 和本文件。
- 已改文件及原因：`V036__teaching_plans_and_sessions.sql` 与成对 down 新建六张表。`backend/practice/domain/teaching.py` 放步骤、范围和证据规则。`teaching_desk.py` 与 `teaching_activity.py` 是用例。`memory_teaching.py` 与 `pg_teaching.py` 是对称存储。`routes_teaching.py` 提供教案、小班、课次、出勤、预览和课堂练习路由。`http_gate.py` 对课堂练习照片放行 10 MiB。`PgFiles` 对 `cact-` 与 `kcrop-` 一样按白名单直读。学生清理同时删除该生的出勤和课堂练习记录。`teaching_page.jsx` 是 `/teaching` 工作台。`api.openapi.json` 与 `api.types.ts` 由导出脚本重生。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。V036 只建新表。既有知识库页面、学习报告、错题和发卷契约不改。G0 已开工，范围是备课教案、课程小班、课次与课堂练习。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m06a-pg` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m06a_scratch`，认证为 trust。`python -m unittest discover -s tests -v` 退出码 0，Ran 1087 tests in 217.067s，OK（1087 通过、0 失败、0 跳过）。其中 `tests/practice/test_v036_pg.py` 对 V036 做了两轮 down → up。测完 `docker rm -f k12-m06a-pg`，55433 的 LISTENING 数为 0。`apps/web` 的 `npm test` 退出码 0，48 个文件、225 项通过。`npm run build` 退出码 0，vite 6.4.6，built in 2.63s。dist 被 gitignore，不提交。无头 Edge 在临时内存服务 `127.0.0.1:8788` 上走查 1920×1080 与 1280×800。直接打开与再次打开 `/teaching` 的文档响应均为 HTTP 200。登录后新建教案、新建小班、从教案创建课次、打开备课私有预览、登记出勤，并走课堂练习的无图拒绝与上传照片后保存。两个视口在打开、教案、小班、预览和课堂练习上的 scrollWidth 减 clientWidth 都是 0。业务 console error 为 0，CSP error 为 0，非预期 requestfailed 为 0。未登录时浏览器对会话探测各记了一条 401 资源行，页面随即进入登录，应用代码没有 `console.error`。测完已停 8788 与调试端口 9333，并删除临时脚本与目录。`python scripts/export_openapi.py` 与 `python scripts/check_api_types.py --write` 已在本批执行，无参 `python scripts/check_api_types.py` 输出 `api types match`。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出写明 `LINT MUST PASS` 与 `M-04 MUST PASS`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。数字写入后再跑 `python scripts/check_boundaries.py`、`python scripts/check_logging.py`、`python scripts/smoke_docs.py`、无参 `python scripts/check_api_types.py` 与 `git diff --check`。
- 审查修复：备课预览按纸卷题目的 `(paper_id, order_no)` 取 `question_version_id`。已确认、`needs_recheck` 为假、结论属于 incorrect、partial、blank 的行，按题目版本汇总去重后的 `student_count`。待复核只增加 `pending_recheck_count`，不进入 `common_mistakes`。预览响应不含学生姓名、学号或原图，调用本身不写教学记录，也不改课次、纸卷和老师结论。课堂照片编号改为 `cact-{活动摘要8位}-{内容摘要16位}`。别的活动上的编号，保存返回 400 `validation_failed` 且不写入；即使记录里已有该编号，读取也返回 404 `not_found`。更新已有教案时学科不一致返回 400，文案是「教案学科不可更改」，原教案不变。新建课次仍必须填写标题。不新增迁移，不改 `docs/approvals.md` 与 `docs/WAIVERS.md`。接口形状未变，没有重生 OpenAPI。证据仍是 `tests/test_m06a_teaching_sessions.py`。隔离容器 `k12-m06a-review-pg` 使用本机 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m06a_scratch`。`python -m unittest discover -s tests -v` 退出码 0，Ran 1087 tests in 229.077s，OK（1087 通过、0 失败、0 跳过）。测完已删除该容器，55433 的 LISTENING 数为 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。本段写回时审查提交尚未产生，因此不写新 SHA。G0 已开工。G1 未完成。G2 未合入。G3 未通过。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M06-B、M06-C 与 M07～M08 未实施。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-16 行记录原话「确认授权开启 M06，按 M06-A → M06-B → M06-C 推进」。该行授权 M06-A、M06-B、M06-C，不含 M07～M08，不替代 DEC-01、02、04、05、06，不构成 G3。`docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支。需要撤回时执行 V036 down，只删除 `classroom_responses`、`classroom_activities`、`teaching_attendance`、`teaching_sessions`、`teaching_courses` 与 `teaching_plans`。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI（check、review-import、postgres、deps-audit）全绿，保持 OPEN，不合入 main。不启动 M06-B。

### 完成说明

- 改了什么：教师可以维护个人备课，并读取机构共享教案模板。课程小班只记录本课学生，不改行政班。课次保存自己的步骤快照、已讲步骤和课后总结。备课预览只读，不记成已经上课。课堂练习要有作答照片才能确认结论。围观和口头观察不能当成评分。
- 对应 US/AC：对应 `04-teaching.md`「一课如何组织」与「课堂练习」，以及 T07。M06-B、M06-C 与 M07～M08 未实施。
- 命令和退出码：隔离库 `python -m unittest discover -s tests -v` 退出码 0，1087 通过、0 失败、0 跳过。`apps/web` 的 `npm test` 退出码 0，48 个文件、225 项通过。`npm run build` 退出码 0。无头 Edge 两个视口横向溢出、业务 console error、CSP error、非预期 requestfailed 均为 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M06-B、M06-C 与 M07～M08 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。

G0 已开工（备课教案、课程小班、课次与课堂练习）。
G1 未完成。
G2 未合入。
G3 未通过。

### M06-B

- 阶段与需求编号：M06-B。同窗口课堂内置演示与公开安全投影。对应 `04-teaching.md`「内置演示」与 `07-contracts.md`。不含 M06-C 的互动数轴、绝对值组件、画笔白板与课后板书，不含 M07～M08。不新增 Python 或前端依赖。不改 `docs/approvals.md`、`docs/WAIVERS.md`、`scripts/check.conf`。
- 实际基线与分支：基线 `8b2473cd69f2ce9f0627660c17cfd4f122537df0`。分支 `feat/m06b-classroom-presentation-and-public-projection`。本段写回时提交尚未产生，因此不写本批 SHA。
- 依赖：按 RULES.md「依赖」。没有新的 Python 包，也没有新的前端包。V037 成对迁移，旁表 `teaching_presentation_states` 无外键。公开步骤正文在读取时重建，表里只存演示控制状态。
- 复现、预期和证据路径：本批不是缺陷修复。预期是执教教师本人才能开关演示。未登录 401，其他教师与非执教管理员 403 `permission_denied`。公开投影只含约定字段。知识卡私有标题、`teacher_note`、出勤、总结、学生姓名学号、课堂照片编号和未揭示答案都不出现。答案只在 `revealed_step_ids` 包含该步后下发。停止投影必须提交 `confirmed: true`，否则 400 `validation_failed` 且 `active` 仍为真。同窗口页面在进入、刷新和请求失败时先显示安全封面。Esc 只退出全屏。确认停止后才回到 `/teaching`。证据是 `tests/test_m06b_teaching_presentation.py`、`tests/practice/test_v037_pg.py`、`apps/web/tests/m06b_present_page.test.jsx` 和本文件。
- 已改文件及原因：`V037__teaching_presentation_state.sql` 与成对 down 新建旁表。`teaching_presentation.py` 与 `routes_teaching_presentation.py` 提供 start、get、state、stop。`memory_teaching.py` 与 `pg_teaching.py` 对称保存控制状态。`http_app.py` 注册路由并放行 `/teaching/sessions/{session_id}/present`。`teaching_present_page.jsx` 是演示页。`teaching_page.jsx` 增加「开始课堂演示」。`routes.jsx` 增加同窗口路由。`api.openapi.json` 与 `api.types.ts` 由导出脚本重生。`tests/identity/test_migrations.py` 与 `tests/test_http_session.py` 跟上 V037 和页面路径。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。V037 只建新表，不改 `teaching_sessions`。既有教案、课次、出勤和课堂练习契约不改。G0 已开工，范围是同窗口课堂演示与公开安全投影。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m06b-pg` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m06b_scratch`，认证为 trust。第一次全量发现退出码 1，1090 项里 1 项失败：共享 IP 的登录窗口已满，另一位教师登录返回 429。测试改为在 429 后删除该临时库的 `login_attempts` 再登录一次。重跑 `python -m unittest discover -s tests -v` 退出码 0，Ran 1090 tests in 212.857s，OK（1090 通过、0 失败、0 跳过）。其中 V037 做了两轮 down → up。测完 `docker rm -f k12-m06b-pg`，55433 的 LISTENING 数为 0。`apps/web` 的 `npm test` 退出码 0，vitest 5.1.1，49 个文件、229 项通过，Duration 14.75s。`npm run build` 退出码 0，vite 6.4.6，178 modules，built in 2.38s。dist 被 gitignore，不提交。无头 Edge 在临时内存服务 `127.0.0.1:8788` 上走查 1920×1080 与 1280×800。两个视口都从 `/teaching` 进入 `/teaching/sessions/{id}/present`，默认安全封面，进入后出现 `.katex`，本地 `KaTeX_*.woff2` 各有 2 个状态 200，翻到第 2 页，黑屏遮住正文，Esc 仍留在公开演示页，直接刷新回到安全封面，取消停止不离开，确认停止回到 `/teaching`。封面、黑屏和刷新后的 scrollWidth 减 clientWidth 都是 0。业务 console error 为 0，CSP error 为 0，非预期网络错误为 0，没有 Google 字体请求。测完已停 8788 与调试端口 9333，并删除临时脚本。`python scripts/export_openapi.py` 与 `python scripts/check_api_types.py --write` 已在本批执行，无参 `python scripts/check_api_types.py` 输出 `api types match`。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出写明 `LINT MUST PASS` 与 `M-04 MUST PASS`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M06-C 与 M07～M08 未实施。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-16 行记录原话「确认授权开启 M06，按 M06-A → M06-B → M06-C 推进」。该行授权 M06-A、M06-B、M06-C，不含 M07～M08，不替代 DEC-01、02、04、05、06，不构成 G3。`docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支。需要撤回时执行 V037 down，只删除 `teaching_presentation_states`。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI（check、review-import、postgres、deps-audit）全绿，保持 OPEN，不合入 main。不启动 M06-C。

### 完成说明

- 改了什么：执教教师可以在同一窗口开始课堂演示。投影只带公开步骤、已展开分步和已揭示答案。刷新、返回和请求失败都先停在安全封面。停止投影要先确认。
- 对应 US/AC：对应 `04-teaching.md`「内置演示」与 `07-contracts.md`。M06-C 与 M07～M08 未实施。
- 命令和退出码：隔离库 `python -m unittest discover -s tests -v` 退出码 0，1090 通过、0 失败、0 跳过。`apps/web` 的 `npm test` 退出码 0，49 个文件、229 项通过。`npm run build` 退出码 0。无头 Edge 两个视口横向溢出、业务 console error、CSP error、非预期网络错误均为 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M06-C 与 M07～M08 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。

G0 已开工（同窗口课堂演示与公开安全投影）。
G1 未完成。
G2 未合入。
G3 未通过。

### M06-C

- 阶段与需求编号：M06-C。课堂互动数轴与绝对值组件、画笔擦除、临时白板与课后板书恢复。对应 `04-teaching.md`「内置演示」与 `07-contracts.md`。不含 M07～M08。不新增 Python 或前端依赖。不改 `docs/approvals.md`、`docs/WAIVERS.md`、`scripts/check.conf`。
- 实际基线与分支：基线 `91a588a81de956dd514c4f29a7a177fd8cf626b7`。分支 `feat/m06c-number-line-widget-and-whiteboard-recovery`。本段写回时提交尚未产生，因此不写本批 SHA。
- 依赖：按 RULES.md「依赖」。没有新的 Python 包，也没有新的前端包。V038 成对迁移，旁表 `teaching_board_drafts` 无外键。笔画与板书文字只留在本课次。公开投影白名单不因本批扩大。
- 复现、预期和证据路径：本批不是缺陷修复。预期是只有本课次执教教师能读写板书。未登录 401，其他教师与非执教管理员 403 `permission_denied`。暂存超过 200 笔、单笔超过 500 点或板书文字超过 1000 字时返回 400 `validation_failed`。课后 `keep` 只留在本课次。`clear` 清空笔画与文字。`share_preview` 只读，并提示「板书默认不进入机构共享库，预览确认后方可自行分享」。`add_to_plan` 只追加本课次公开步骤；来源若是 `org_standard`，机构标准教案的步骤保持不变，响应里 `shared_org_plan_unchanged` 为真，`shared_to_org_standard` 为假。教师本人的 `teacher_private` 教案可以追加同一条公开步骤。数轴默认点 a = -3、点 b = 2，范围 [-10, 10]，步进 0.5，超界夹紧，并可复位默认。证据是 `tests/test_m06c_teaching_board.py`、`tests/practice/test_v038_pg.py`、`apps/web/tests/m06c_number_line_and_board.test.jsx` 和本文件。
- 已改文件及原因：`V038__teaching_board_drafts.sql` 与成对 down 新建旁表。`teaching_board.py` 与 `routes_teaching_board.py` 提供读取、暂存和课后处置。`memory_teaching.py` 与 `pg_teaching.py` 对称保存板书。`http_app.py` 注册板书路由。`number_line_widget.jsx` 是数轴与绝对值。`teaching_board_canvas.jsx` 是画笔、橡皮、临时白板和暂存。`teaching_board_recovery.jsx` 是课后恢复。`teaching_present_page.jsx` 接入数轴与白板，非 question 步骤显示「无需答案揭示」。`teaching_page.jsx` 在已选课次下接入恢复面板。`api.openapi.json` 与 `api.types.ts` 由导出脚本重生。`tests/identity/test_migrations.py` 跟上 V038。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。V038 只建新表，不改 `teaching_sessions`。既有教案、课次、演示和公开投影契约不改。机构标准教案不被板书写回。G0 已开工，范围是课堂互动数轴与绝对值、画笔白板与课后板书恢复。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m06c-pg` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m06c_scratch`，认证为 trust。`python -m unittest discover -s tests -v` 第一次即退出码 0，Ran 1093 tests in 233.779s，OK（1093 通过、0 失败、0 跳过）。其中 V038 做了两轮 down → up。测完 `docker rm -f k12-m06c-pg`，55433 的 LISTENING 数为 0。`apps/web` 的 `npm test` 退出码 0，vitest 5.1.1，50 个文件、232 项通过，Duration 16.38s。`npm run build` 退出码 0，vite 6.4.6，181 modules，built in 2.74s。dist 被 gitignore，不提交。无头 Edge 在临时内存服务 `127.0.0.1:8788` 上走查 1920×1080 与 1280×800。两个视口都登录后进入演示，打开「数轴与绝对值」，把点 a 调到越界并夹紧为 10，再复位到 a = -3、b = 2，步进后读到两点距离 4.5，再复位。打开「临时白板」画一笔并暂存「临时一句」。确认停止后回到 `/teaching`，重新选中课次，看到课后板书恢复，完成保留和预览分享。数轴打开时 `.katex` 数量至少为 1。每个视口本地 `KaTeX_*.woff2` 有 2 个状态 200。封面、白板和恢复页的 scrollWidth 减 clientWidth 都是 0。业务 console error 为 0，CSP error 为 0，非预期网络错误为 0，没有 Google 字体请求。测完已停 8788 与调试端口 9333，并删除临时脚本。`python scripts/export_openapi.py` 与 `python scripts/check_api_types.py --write` 已在本批执行，无参 `python scripts/check_api_types.py` 输出 `api types match`。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出写明 `LINT MUST PASS` 与 `M-04 MUST PASS`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M07～M08 未实施。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-16 行记录原话「确认授权开启 M06，按 M06-A → M06-B → M06-C 推进」。该行授权 M06-A、M06-B、M06-C，不含 M07～M08，不替代 DEC-01、02、04、05、06，不构成 G3。`docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支。需要撤回时执行 V038 down，只删除 `teaching_board_drafts`。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI（check、review-import、postgres、deps-audit）全绿，保持 OPEN，不合入 main。不启动 M07～M08。

### 完成说明

- 改了什么：执教教师可以在演示页使用数轴与绝对值，并用画笔或临时白板暂存板书。课后可以保留、追加到本课步骤、预览或清除。板书默认不进入机构共享库，机构标准教案不被写回。
- 对应 US/AC：对应 `04-teaching.md`「内置演示」与 `07-contracts.md`。M07～M08 未实施。
- 命令和退出码：隔离库 `python -m unittest discover -s tests -v` 退出码 0，1093 通过、0 失败、0 跳过。`apps/web` 的 `npm test` 退出码 0，50 个文件、232 项通过。`npm run build` 退出码 0。无头 Edge 两个视口横向溢出、业务 console error、CSP error、非预期网络错误均为 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M07～M08 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。

G0 已开工（课堂互动数轴与绝对值、画笔白板与课后板书恢复）。
G1 未完成。
G2 未合入。
G3 未通过。

### M07-A

- 阶段与需求编号：M07-A。学生登录显式绑定、门户授权开关、学生只读查询与主动回忆调度。对应 `05-student.md`、`06-data.md` 与 `07-contracts.md`。不含 M07-B 统一学生网页，不含 M07-C 教师端账号与开关界面，不含 M08。不新增 Python 或前端依赖。不改 `docs/WAIVERS.md`、`scripts/check.conf`。不另设家长端，不改动既有 parent_share_links。
- 实际基线与分支：基线 `c6c8a4e3c4924f931c888074a743be36a5a81184`。分支 `feat/m07a-student-account-grants-and-review-scheduler`。本段写回时提交尚未产生，因此不写本批 SHA。
- 依赖：按 RULES.md「依赖」。没有新的 Python 包，也没有新的前端包。V039 成对迁移，四张新表无外键。`users.role` 的检查扩展为允许 `student`。down 只在没有学生登录时恢复原来的检查。
- 复现、预期和证据路径：本批不是缺陷修复。预期是管理员发放学生账号后，会话通过 `student_account_links` 读出 `student_id`。停用或重置密码后旧 Cookie 立即 401。学生访问教师或管理接口返回 403 `permission_denied`。未核准、已停用或 `teacher_private` 卡片不能激活，也不出现在学生知识查询里。关闭答案或原图开关时不泄漏。未发布报告不可读。同一 `operation_key` 只产生一条事件。修订不一致返回 409 `conflict`。连续熟悉进入 `stable` 后退出今日队列，且不改 `student_mastery_records` 与 `mistake_records`。证据是 `tests/test_m07a_student_portal.py`、`tests/practice/test_v039_pg.py` 和本文件。
- 已改文件及原因：`V039__student_accounts_grants_and_review.sql` 与成对 down 扩展角色并新建四张表。`student_link.py` 与 `student_accounts.py` 发放、重置和停用账号，密码不进审计。`student_portal.py` 是授权开关和回忆阶梯。`student_portal_desk.py` 与 `student_portal_read.py` 是教师开关、激活卡片和学生只读查询。`memory_portal.py` 与 `pg_portal.py` 对称保存。`routes_student.py` 注册管理与学生路由。`http_gate.py` 把学生挡在非学生接口之外。`login.py` 拒绝未绑定或已停用的学生登录。`api.openapi.json` 与 `api.types.ts` 由导出脚本重生。`tests/identity/test_migrations.py` 跟上 V039。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。V039 不改既有行，不建外键，不撤销存量 `parent_share_links`。学生网页与教师端开关界面未做。G0 已开工，范围是学生账号、门户授权与复习调度后端。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m07a-pg` 使用本机已有的 `postgres:16-alpine`（PostgreSQL 16.16），只绑定 `127.0.0.1:55433`，库名 `k12_m07a_scratch`，认证为 trust。第一次全量有 4 项失败：三处旧用例把无绑定的 `role=student` 当成可登录会话，以及 OpenAPI 尚未导出。补上有效绑定并导出后重跑，`python -m unittest discover -s tests -v` 退出码 0，Ran 1099 tests in 207.545s，OK（1099 通过、0 失败、0 跳过）。其中 V039 做了两轮 down → up，既有教师行仍在。测完 `docker rm -f k12-m07a-pg`，55433 的 LISTENING 数为 0。`python scripts/export_openapi.py` 与 `python scripts/check_api_types.py --write` 已在本批执行，无参 `python scripts/check_api_types.py` 输出 `api types match`。无 K12_PG_DSN、`K12_CHECK_PORT=8776`，且 PATH 上的 python 是 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe` 时，`powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出写明 `LINT MUST PASS` 与 `M-04 MUST PASS`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。本批没有跑前端 `npm test` 或 `npm run build`，因为没有改学生网页。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M07-B、M07-C 与 M08 未实施。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-17 行记录原话「确认授权开启 M07，按 M07-A → M07-B → M07-C 推进」。该行授权 M07-A、M07-B、M07-C，不含 M08，不替代 DEC-01、02、04、05、06，不构成 G3。`docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支。需要撤回时执行 V039 down，删除四张新表，并在没有学生登录时恢复 `users.role` 只允许 admin 与 teacher。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI（check、review-import、postgres、deps-audit）全绿，保持 OPEN，不合入 main。不启动 M07-B。
- 审查修复：`_own_mistakes` 滤掉 `lifecycle_status=invalidated`，`/api/student/mistakes` 与 `/api/student/today` 不再展示已撤销错题。`_strip` 递归清洗 list 及嵌套 list/dict 中的 `_HIDDEN` 键。`python -m unittest tests.test_m07a_student_portal -v` 退出码 0，3 项 OK。隔离容器 `k12-m07a-pg`（PostgreSQL 16，只绑定 127.0.0.1:55433，库 `k12_m07a_scratch`）上 `python -m unittest discover -s tests -v` 退出码 0，Ran 1099 tests in 206.796s，OK（1099 通过、0 失败、0 跳过）。测完 `docker rm -f k12-m07a-pg`，55433 的 LISTENING 数为 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。

### 完成说明

- 改了什么：管理员可以发放、重置和停用学生登录。学生只能读本人获准的今日任务、已核准知识、错题、已发布报告和复习卡。回忆反馈按阶梯改间隔，不改正式掌握和错题验证。
- 对应 US/AC：对应 `05-student.md`、`06-data.md` 与 `07-contracts.md` 的 K05、K08、K09、K10、K11、K12、K15 与 V07 后端部分。M07-B、M07-C 与 M08 未实施。
- 命令和退出码：隔离库 `python -m unittest discover -s tests -v` 退出码 0，1099 通过、0 失败、0 跳过。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M07-B、M07-C 与 M08 未做。学生网页未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。

G0 已开工（学生账号、门户授权与复习调度后端）。
G1 未完成。
G2 未合入。
G3 未通过。

### M07-B

- 阶段与需求编号：M07-B。同一个首页 `/student` 与五个学习入口。对应 `05-student.md` 与 `07-contracts.md`。不含 M07-C 教师端账号与开关界面，不含 M08。不新增 Python 或前端依赖。不新增迁移。不改 `docs/approvals.md`、`docs/WAIVERS.md`、`scripts/check.conf`。不另设家长端，不改动既有 `/share/:token`。
- 实际基线与分支：基线 `b40aae569e8f7c92a53593e4ec54fe32a8da2e32`。分支 `feat/m07b-student-web-portal`。本段写回时提交尚未产生，因此不写本批 SHA。
- 依赖：按 RULES.md「依赖」。没有新的 Python 包，也没有新的前端包。没有新迁移。学生数据与接口沿用 M07-A。
- 复现、预期和证据路径：本批不是缺陷修复。预期是学生登录后进入 `/student`，教师仍回首页，管理员仍去 `/admin`。学生访问教师或管理路由时回到 `/student`，且不渲染教师导航。教师或管理员访问 `/student` 时离开学生外壳。五个入口只调用 `/api/student/*`。今日学习先隐藏正文，点「显示卡片内容」后再自评。反馈携带唯一 `operation_key` 与 `expected_revision`。409 时提示并重新拉取。切换学科先丢掉旧数据。退出登录清空页面状态并回到 `/login`。直接打开或刷新 `/student` 返回 `index.html`。证据是 `apps/web/tests/m07b_student_portal.test.jsx`、`tests/test_m07b_student_page.py` 和本文件。
- 已改文件及原因：`login_page.jsx` 按角色分流。`routes.jsx` 把 `/student` 放在教师外壳之外，并在学生会话进入教师路由前重定向。`http_app.py` 放行 `/student`。`student_portal_page.jsx` 与五个入口组件只通过 `student_portal_shared.js` 调用学生接口。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。无数据迁移。不撤销存量分享页。学生外壳不渲染教师侧边栏。G0 已开工，范围是统一学生网页。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。`apps/web` 的 `npm test` 退出码 0，vitest 5.1.1，51 个文件、238 项通过，开始 2026-12-17 07:32:14，耗时 13.42 秒。其中 `tests/m07b_student_portal.test.jsx` 6 项通过。`npm run build` 退出码 0，vite 6.4.6，188 个模块，built in 2.20s。产物 `dist/assets/index-CQVo6hhr.js`。dist 被 gitignore，不提交。`python -m unittest tests.test_m07b_student_page -v` 已包含在下面的全量发现中。隔离容器 `k12-m07b-pg` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m07b_scratch`，认证为 trust。`python -m unittest discover -s tests -v` 退出码 0，Ran 1100 tests in 216.699s，OK（1100 通过、0 失败、0 跳过）。测完 `docker rm -f k12-m07b-pg`，容器已不在，55433 的 LISTENING 数为 0。无头 Edge 在临时内存服务 `127.0.0.1:8788` 上走查 1920×1080 与 1280×800。两个视口都从 `/login` 用学生账号进入 `/student`，揭示今日卡片并提交一次「记住」，再走知识学习、我的练习、我的错题、我的成长。知识学习 `.katex` 为 1。每个视口本地 `KaTeX_Math-Italic` 与 `KaTeX_Main-Regular` 的 `.woff2` 都是 `127.0.0.1:8788` 的 HTTP 200。刷新 `/student` 为 HTTP 200。访问 `/` 回到 `/student`，页面没有「题库与组卷」或「机构管理中心」。退出后回到 `/login`，页面不再显示学生账号。1920 的 scrollWidth 与 clientWidth 都是 1920。1280 都是 1280。两个视口横向溢出为 0，业务 console error 为 0，CSP error 为 0，非预期网络错误为 0，没有 Google 字体请求。测完已停 8788 与调试端口 9333，并删除临时脚本。这不是真机 8443。无 K12_PG_DSN、`K12_CHECK_PORT=8776`，且 PATH 上的 python 是 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe` 时，`powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出写明 `LINT MUST PASS` 与 `M-04 MUST PASS`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。这次检查跑在写回文档之前的工作区上，父提交仍是 `b40aae569e8f7c92a53593e4ec54fe32a8da2e32`。写回后 `git diff --check` 另记。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M07-C 与 M08 未实施。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-17 行记录原话「确认授权开启 M07，按 M07-A → M07-B → M07-C 推进」。该行授权 M07-A、M07-B、M07-C，不含 M08，不替代 DEC-01、02、04、05、06，不构成 G3。`docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支。本批没有迁移。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI（check、review-import、postgres、deps-audit）全绿，保持 OPEN，不合入 main。不启动 M07-C。

### 完成说明

- 改了什么：学生登录后进入同一个 `/student`。页面有今日学习、知识学习、我的练习、我的错题、我的成长五个入口，只调用学生接口。学生进不了教师界面，教师和管理员也进不了学生外壳。
- 对应 US/AC：对应 `05-student.md` 与 `07-contracts.md` 的学生网页部分。M07-C 与 M08 未实施。
- 命令和退出码：`apps/web` 的 `npm test` 退出码 0，51 个文件、238 项通过。`npm run build` 退出码 0。隔离库 `python -m unittest discover -s tests -v` 退出码 0，1100 通过、0 失败、0 跳过。无头 Edge 两个视口横向溢出、业务 console error、CSP error、非预期网络错误均为 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M07-C 与 M08 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。

G0 已开工（统一学生网页）。
G1 未完成。
G2 未合入。
G3 未通过。

### M07-C

- 阶段与需求编号：M07-C。管理端学生账号发放、重置和停用，教师端门户开关与已核准机构标准卡激活，共用设备退出切号与浏览器返回防回显。对应 `05-student.md` 与 `07-contracts.md`。不含 M08。不新增 Python 或前端依赖。不新增迁移。不改 `docs/approvals.md`、`docs/WAIVERS.md`、`scripts/check.conf`。不另设家长端，不改动既有 parent_share_links。响应、日志和纸卷都不回显学生明文密码。
- 实际基线与分支：基线 `37af3373c76f48367845051391aeb9315857535f`（PR #182 的合并提交）。分支 `feat/m07c-portal-admin-switches-and-shared-device-safety`。本段写回时提交尚未产生，因此不写本批 SHA。
- 依赖：按 RULES.md「依赖」。没有新的 Python 包，也没有新的前端包。没有新迁移。账号、门户开关和复习卡沿用 M07-A，学生网页沿用 M07-B。
- 复现、预期和证据路径：本批不是缺陷修复。预期是管理员在 `/admin` 的「教师与学生授权」里看到未开通、已开通活跃或已停用，并能发放、重置和停用。登录名留空时用学号。页面写明初始密码不会印在纸卷上，请当面交付。教师在 `/students/:studentId` 读到并保存五项分权开关、每日复习卡上限和每日预计分钟数，且只能激活当前学科已核准的机构标准卡。学生退出时调用 `POST /api/logout`、清掉会话，并清掉本机记住的登录名。未登录或浏览器后退回到 `/student` 时立刻去 `/login`，不闪现上一名学生的卡片、错题或报告。`/api/student/*` 与 `/api/session` 的 `Cache-Control` 是 `no-store, private`。其他路径仍是 `no-store`。证据是 `tests/test_m07c_portal_reads.py`、`apps/web/tests/m07c_portal_admin_and_shared_device.test.jsx` 和本文件。
- 已改文件及原因：`student_accounts.py` 增加只读账号视图，不返回密码。`student_portal_desk.py` 增加只读门户开关。`routes_student.py` 挂上两个 GET。`http_app.py` 只对会话和学生接口加 `private`。`admin_student_account_panel.jsx` 与 `student_portal_controls.jsx` 是独立组件。`admin_page.jsx` 与 `student_history_page.jsx` 只嵌入它们。`login_page.jsx` 与 `student_portal_page.jsx` 清登录记忆并挡住后退回显。OpenAPI 与 `api.types.ts` 由既有脚本重新生成。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。无数据迁移。不撤销存量分享页。全局 `Cache-Control: no-store` 保持不变。G0 已开工，范围是管理端学生账号、教师端门户开关与共用设备退出。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。`apps/web` 的 `npm test` 退出码 0，vitest 5.1.1，52 个文件、241 项通过，开始 2026-12-17 19:45:29，耗时 16.15 秒。其中 `tests/m07c_portal_admin_and_shared_device.test.jsx` 3 项通过。`npm run build` 退出码 0，vite 6.4.6，190 个模块，built in 2.21s。产物 `dist/assets/index-CZt04VJK.js` 与 `dist/assets/index-D6LhUnIQ.css`。dist 被 gitignore，不提交。这次前端测试在补回 CSP 响应头之前。该补回只改 `http_app.py`，由下面的全量发现覆盖。登录记忆常量改名后再次 `npm run build`，退出码 0，产物文件名仍是上面两个。隔离容器 `k12-m07c-pg` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，库名 `k12_m07c_scratch`，认证为 trust。`python -m unittest discover -s tests -v` 退出码 0，Ran 1103 tests in 216.249s，OK（1103 通过、0 失败、0 跳过）。测完 `docker rm -f k12-m07c-pg`，容器已不在，55433 的 LISTENING 数为 0。无头 Edge 在临时内存服务 `127.0.0.1:8788` 上走查 1920×1080 与 1280×800。两个视口都由管理员在 `/admin` 为学生 A 与学生 B 发放登录账号，教师在 `/students` 为学生 A 打开错题答案开关并激活 1 张已核准标准卡，学生 A 进入 `/student` 看到自己的今日卡片，退出后 `history.back()` 停在 `/login`，页面没有学生 A 的账号名或卡片内容，学生 B 再登录只看到自己的空队列。两个视口横向溢出都是 0。业务 console error、CSP error、非预期网络错误和 Google 字体请求都是 0。测完已停 8788 与调试端口 9333，并删除临时脚本。这不是真机 8443。无 K12_PG_DSN、`K12_CHECK_PORT=8776`，且 PATH 上的 python 是 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe` 时，`powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。同一次输出写明 `LINT MUST PASS` 与 `M-04 MUST PASS`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。这次检查跑在写回本句时的工作区上，父提交仍是 `37af3373c76f48367845051391aeb9315857535f`。写回后 `git diff --check` 另记。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M08 未实施。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-17 行记录原话「确认授权开启 M07，按 M07-A → M07-B → M07-C 推进」。该行授权 M07-A、M07-B、M07-C，不含 M08，不替代 DEC-01、02、04、05、06，不构成 G3。`docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支。本批没有迁移。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI（check、review-import、postgres、deps-audit）全绿，保持 OPEN，不合入 main。不启动 M08。该句写于 M07-C 合入前。2026-12-17 已另行授权 M08，当前批次见下一节。

### M08-A

- 阶段与需求编号：M08-A。V08 与 V09 的自动化验收，加上 V001–V039 空库演练证据。范围是五人一课两轮、两个行政班的可比分母、历史缺图不补造、AI 失败后人工批改不阻塞、账号停用、最后一名管理员保护、审计不含明文和学生姓名学号。不含 M08-B。不新增迁移，不新增依赖，不扩 `scripts/check.conf` 的 PHASE_SLICES，不新增产品路由。
- 实际基线与分支：基线 `4ce80f6bd1a6f678d059d5f14475b32d679ba82d`（PR #183 的合并提交）。分支 `feat/m08a-e2e-acceptance-and-v039-drill`。本段写回时提交尚未产生，因此不写本批 SHA。
- 依赖：按 RULES.md「依赖」。没有新的 Python 包，也没有新的前端包。没有新迁移。教学、组卷、错题、报告、学生门户和账号都沿用已合入的 M05～M07。
- 复现、预期和证据路径：本批不是缺陷修复。预期是五名合成学生分在两个行政班，临时小班不改 `class_name`，备课预览不写教学记录，公开投影在揭示前没有答案和教师私有字段，课后板书不改机构标准教案，五份卷同时含共同题和个性题且不完全相同。一张卷不上传，一张卷批完后换图进入待复核，这两张都不进班级正式趋势，两个行政班的分母分开。识别超时后手评仍成功。原题订正不到掌握，同题验证被拒绝，换题做对后再由教师确认掌握。学生回忆反馈不改变正式掌握。学生 A 访问学生 B 或教师接口为 403。退出和停用都使旧会话 401。最后一名管理员不能被停用或改成教师。审计正文不含明文密码和学生姓名、学号。正式报告 v2 取代 v1 后，学生列表和 PDF 都是当前发布版，既有 parent_share_links 不自动撤销。空库演练打印 PHASE 1 到 6 和 `migrations=39`。证据是 `tests/test_m08a_five_student_two_rounds.py`、`docs/evidence/trial-pack-drill-v039-2026-12-17.md` 和本文件。
- 已改文件及原因：新增上述验收测试。`scripts/drill_trial_v2.py` 在批量卷写入「部分对」之前先上传一张校验和不同的合成页。无图时正式结论返回 `intake_photo_required`，同一字节再归到另一张卷返回 `intake_ownership_conflict`。`scripts/drill_trial_pack.py` 未改。没有放宽演练通过条件。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。无数据迁移。不撤销存量分享页。G0 已开工，范围是五人一课两轮的 HTTP 验收与空库演练。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：解释器 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe`。隔离容器 `k12-m08a-pg` 使用本机已有的 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，认证为 trust。演练调用库是 `k12_m08a_caller`，全量发现使用 `k12_m08a_scratch`。`python scripts/drill_trial_pack.py --container k12-m08a-pg` 退出码 0。标准输出是 PHASE 1 ok 到 PHASE 6 ok，以及 `TRIAL PACK DRILL PASS migrations=39 books=1 papers=2 backup_verified=yes restored_match=yes v2_restored=yes archived=1 elapsed_ms=18250`。`python -m unittest discover -s tests -v` 退出码 0，Ran 1105 tests in 239.154s，OK（1105 通过、0 失败、0 跳过）。测完 `docker rm -f -v k12-m08a-pg`，容器已不在，55433 的 LISTENING 数为 0。没有跑 `apps/web` 的 `npm test` 或 `npm run build`，也没有打开浏览器。无 K12_PG_DSN、`K12_CHECK_PORT=8776`，且 PATH 上的 python 是 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe` 时，`powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS (machine checks that apply now)`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过；0 跳过只记隔离库那一次全量发现。这次检查跑在写回本句时的工作区上，父提交仍是 `4ce80f6bd1a6f678d059d5f14475b32d679ba82d`。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。M08-B 未实施。教师实操时长、真实成本、真实错误回执、真机 8443、真实手写样张和试用容器重建都未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。四项 CI 在开 PR 后另记。
- 指标对比：无。本批不重跑 M03 采样。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-17 新增一行，原话是「确认授权开启 M08。按 M08-A → M08-B 推进」。该行不替代 DEC-01、02、04、05、06，不构成 G3。`docs/WAIVERS.md` 本批没有修改。
- 回滚或关闭办法：不合并本分支。本批没有迁移。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI（check、review-import、postgres、deps-audit）全绿，保持 OPEN，不合入 main。不启动 M08-B。

### 完成说明

- 改了什么：管理员可以在教师与学生授权里发放、重置和停用学生登录。教师可以保存学生门户开关，并把已核准的机构标准卡放进今日队列。学生退出后，共用设备上的后退不再显示上一名学生。
- 对应 US/AC：对应 `05-student.md` 与 `07-contracts.md` 的账号发放、门户开关和共用设备部分。M08 未实施。
- 命令和退出码：`apps/web` 的 `npm test` 退出码 0，52 个文件、241 项通过。`npm run build` 退出码 0。隔离库 `python -m unittest discover -s tests -v` 退出码 0，1103 通过、0 失败、0 跳过。无头 Edge 两个视口横向溢出、业务 console error、CSP error、非预期网络错误均为 0。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M08 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443 未打开。浏览器未打开试用页。四项 CI 在开 PR 后另记。

G0 已开工（管理端学生账号、教师端门户开关与共用设备退出）。
G1 未完成。
G2 未合入。
G3 未通过。

上面四行写于 M07-C。M08-A 的收尾如下。

### M08-A 完成说明

- 改了什么：新增五人一课两轮的 HTTP 验收，覆盖两个行政班的可比范围、缺图与 AI 失败、账号停用和最后一名管理员保护。空库演练核对 V001–V039。批量卷在手评前补了一张校验和不同的合成页。
- 对应 US/AC：对应 `09-validation.md` 的 V08、V09 中可自动化的部分，以及 `10-delivery.md` 的五人一课两轮和多班可比范围。M08-B、实机与运营签收未做。
- 命令和退出码：`python scripts/drill_trial_pack.py --container k12-m08a-pg` 退出码 0，`TRIAL PACK DRILL PASS migrations=39 books=1 papers=2 backup_verified=yes restored_match=yes v2_restored=yes archived=1 elapsed_ms=18250`。隔离库 `python -m unittest discover -s tests -v` 退出码 0，1105 通过、0 失败、0 跳过。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS (machine checks that apply now)`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。M08-B 未做。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 未改。真机 8443、真实手写样张、教师实操时长、真实成本和真实错误回执未做。`npm test` 与 `npm run build` 未跑。四项 CI 在开 PR 后另记。

G0 已开工（五人一课两轮的 HTTP 验收与空库演练）。
G1 未完成。
G2 未合入。
G3 未通过。

上面四行写于 M08-A 合入前。M08-B 的收尾如下。

### M08-B

- 阶段与需求编号：M08-B。纯文档。同步 CHANGELOG 里 M00～M08-A 的摘要，写下 V01～V09 已有机器证据的总表，以及真机实操和机构签字仍待勾选的手册。不含新功能。不改业务代码、测试、迁移、`docs/approvals.md` 和 `docs/WAIVERS.md`。
- 实际基线与分支：基线 `4320de9616a5507342c34211d61b82affac1f31e`（PR #184 的合并提交）。分支 `docs/m08b-g1-closure-and-field-signoff-pack`。本段写回时提交尚未产生，因此不写本批 SHA。
- 依赖：按 RULES.md「依赖」。没有新的 Python 包，也没有新的前端包。没有新迁移。证据沿用已经写进 main 的交接，不把没跑过的命令写成通过。
- 复现、预期和证据路径：本批不是缺陷修复。预期是变更日志能按 PR #161 至 PR #184 读到 M00～M08-A，签收手册把已跑过的隔离库、Vitest、无头 Edge 和 V039 演练与尚未勾选的真机项分开。手册在 [field-acceptance-and-signoff-2026-12-17.md](../../../ops/field-acceptance-and-signoff-2026-12-17.md)。空库演练页是 [trial-pack-drill-v039-2026-12-17.md](../../../evidence/trial-pack-drill-v039-2026-12-17.md)。
- 已改文件及原因：`CHANGELOG.md` 补 M00～M08-A，并写明未触发 G3、未移动 git tag。新建签收手册。试用交接清单加上这两页的相对链接。`00-index.md`、`10-delivery.md`、本文件和 `progress.csv` 把 M08-A 标成已合入，把 M08-B 标成待合入的纯文档，把真机和 G3 标成待人工签收。
- 状态、数据迁移及兼容：开发状态为当前批次，待合入。无数据迁移。无行为变化。G0 已开工，范围是自动化验收的文档收口。G1 未完成。G2 未合入。G3 未通过。
- 测试命令与退出码：本批不跑 `npm test`、`npm run build`，也不跑隔离库全量发现。那些数字只引用已经记在 M07-C 与 M08-A 交接里的实测。无 K12_PG_DSN、`K12_CHECK_PORT=8776`，且 PATH 上的 python 是 `G:\BaseWare\Anaconda\envs\k12-qbank\python.exe` 时，`powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1` 退出码 0，`RESULT: PASS (machine checks that apply now)`。服务探针原文：`ok ready, smoke passed, process stopped cleaned=True`。M-01 与 M-08 的 MANUAL 行是既有说明，不是失败。`check.ps1` 自身的发现不带数据库，其中的 PostgreSQL 用例会跳过。这次检查跑在写回本句时的工作区上，父提交仍是 `4320de9616a5507342c34211d61b82affac1f31e`。
- 未验证及阻塞：G1 未完成。G2 未合入。G3 未通过。真机 8443、实体纸卷、教室投影、共用设备换号、真实 AI 盲评、外部错误回执和备份恢复耗时都还没有人工签字。试用三容器、三个 git tag、本地库 k12、试用库 k12_trial、`.env.trial` 和端口 8765 本批不改。DEC-01、02、04、05、06 仍待机构正式签字。
- 指标对比：无。本批不重跑 M03 采样，也不重跑 M08-A 的演练。
- 人工复核与批准位置：`docs/approvals.md` 2026-12-17 行已经记录原话「确认授权开启 M08。按 M08-A → M08-B 推进」。本批不改该文件，也不改 `docs/WAIVERS.md`。该授权不替代 DEC-01、02、04、05、06，不构成 G3。
- 回滚或关闭办法：不合并本分支。本批没有迁移。不移动 git tag，不重建试用容器，不改 `.env.trial`，不碰本地库 k12、试用库 k12_trial 与端口 8765。
- 下一个最小可执行任务：开 PR 后等四项 CI（check、review-import、postgres、deps-audit）全绿，保持 OPEN，不合入 main。

### 完成说明

- 改了什么：变更日志补上 M00～M08-A。新建真机实操与机构签收手册，把已经跑过的机器证据和尚未勾选的人工项分开。交接清单和进度台账改到 M08-B。
- 对应 US/AC：对应 `09-validation.md` 的 V01～V09 总表，以及 `10-delivery.md` 的实机与运营验证。人工项未签收。
- 命令和退出码：本批没有新的业务测试。隔离库 1105 项、Vitest 241 项、无头 Edge 双视口和 V039 演练都是先前批次的记录，见签收手册。无 K12_PG_DSN、`K12_CHECK_PORT=8776` 的 `scripts/check.ps1` 退出码 0，`RESULT: PASS (machine checks that apply now)`。
- 没验证什么：G1 未完成。G2 未合入。G3 未通过。真机 8443、实体纸卷、教室投影、真实 AI 盲评、外部错误回执和机构签字未做。试用三容器、三个 git tag 和端口 8765 未改。`npm test` 与 `npm run build` 未跑。

G0 已开工（自动化验收的文档收口）。
G1 未完成。真机与机构签字待人工签收。
G2 未合入。M08-A 已在 main。本批 PR 保持 OPEN。
G3 未通过。
