# M03-A 性能基线与 N+1 前后对照（2026-12-14）

隔离合成库上的 PERF-01 / PERF-02 / PERF-03 实测。不包含真实学生、密钥或试用库。先前「95.7% / 11.7 倍」来自空题明细实验，只作对照，不作为本次结论。

原始样本在 `docs/evidence/m03a-before.json` 与 `docs/evidence/m03a-after.json`。两边都是同一种子 `20261214`、同容器、各 30 个有效 HTTP 样本。百分位：成功样本升序，`rank = ceil(p * n)`（1 起算）。失败单独列出，不混进百分位。n=30 时 p50 取第 15 名，p95 取第 29 名。本轮 HTTP 失败数都是 0。

## 环境

| 项 | 值 |
| --- | --- |
| 机器 | Windows-11-10.0.26200-SP0，Intel64 Family 6 Model 183 Stepping 1 |
| Python | 3.12.16（Anaconda k12-qbank，MSC v.1942 64 bit） |
| PostgreSQL | 16.16，`postgres:16-alpine`，x86_64-pc-linux-musl |
| 容器 | `k12-m03a-pg`，只绑定 `127.0.0.1:55433`，trust，用户 postgres |
| 库 | `k12_m03a_bench`、`k12_m03a_n30`、`k12_m03a_n100`、`k12_m03a_n1000`。没有使用 `k12` 或 `k12_trial` |
| 采样时 HEAD | `fd201ec31f91ae79468734cc832210eada492967`（PR #167 合入 main）。优化后样本跑在该提交之上的未提交改动上，JSON 里的 commit 字段因此仍是这个 SHA |
| 种子 | `20261214` |
| HTTP | 本机 uvicorn，`127.0.0.1:8791`。冷启动 1 次，预热 1 次不计入样本，然后 30 次 |

场景 A：30 名有权学生，分在 `m3a` / `m3b`，其中 s29、s30 当前班是 `m3b`、发卷快照是 `m3a`。每人 3 卷 × 9 题，共 90 张有权卷、810 题。题目快照、课次、收卷页和老师判定都在。判定覆盖全对、部分对、错、空白，第 3 卷有待复核。另有 5 名已撤权或无权学生和 5 张物理卷，不进入有权结果。场景 B：30 / 100 / 1,000 张有权卷，另各加 5 张无权学科卷。

优化前班级汇总：学生 30，应判 810，已确认 660，应页 810，实收 600，完整卷 30，班级平均完全正确率 25.1，总体完全正确率 25.2。优化后这些数字不变。

## 班级统计与学生学情

诊断层是应用用例直接执行，只计启用计数器之后的 SQL `execute`。墙钟包含用例本身。HTTP 字节是响应体长度。

| 指标 | 优化前 | 优化后 |
| --- | --- | --- |
| 班级统计 SQL execute（两次） | 14756 / 14756 | 44 / 44 |
| 班级统计 SQL 耗时 | 6.568887s / 6.535720s | 0.050324s / 0.032274s |
| 班级统计墙钟 | 9.000825s / 8.941097s | 0.113847s / 0.083288s |
| 学情 s01 SQL / 墙钟 | 190 次 / 0.139520s | 13 次 / 0.021006s |
| 已撤权 s31 | 2 次，403 `permission_denied` | 2 次，403 `permission_denied` |
| 历史班 `g7\|m3a` SQL / 墙钟 | 12863 次 / 7.148942s | 44 次 / 0.080086s |
| 当前班 `g7\|m3b` SQL / 墙钟 | 8803 次 / 4.963322s | 44 次 / 0.085602s |
| 班级 HTTP 冷启动 | 8.805629s，3280 字节 | 0.088976s，3280 字节 |
| 班级 HTTP 暖 p50 / p95 | 8.535763s / 8.880852s | 0.081399s / 0.107695s |
| 班级 HTTP 最小 / 最大 | 8.316926s / 8.982072s | 0.075712s / 0.109717s |
| 学情 HTTP 冷启动 | 0.165890s，7535 字节 | 0.025568s，7535 字节 |
| 学情 HTTP 暖 p50 / p95 | 0.163263s / 0.187348s | 0.024193s / 0.030755s |
| 失败数 | 0 | 0 |

班级统计 execute 从 14756 次降到 44 次，减少 99.70%（14756 的一成是 1476，44 低于这条线）。暖 p50 从 8.535763 秒降到 0.081399 秒，约 104.9 倍。暖 p95 从 8.880852 秒降到 0.107695 秒，约 82.5 倍。学情 execute 从 190 次降到 13 次，减少 93.16%。这些倍数只描述这一台机器、这一份种子上的 30 个样本。

指纹（规范化 SHA-256）优化前后一致：

| 结果 | 指纹 |
| --- | --- |
| 班级统计默认视角（诊断与 HTTP） | `82d316ec355c6e3c6b37e61c0d2590260cd0f97ea63246cb8c4f386b51886cf2` |
| 学情 s01（诊断与 HTTP） | `216ee34f9b6b029d34c9bc39cf13040f7e5a5efd56dbff83d552fffe0bda491e` |
| 历史班 `g7\|m3a` | `fedaee8b89c87db9c6fed18daa7646e1bf05c775412926df94bf0f566b718e47` |
| 当前班 `g7\|m3b` | `3a59fed9bcce31b967a4ea735926e35adb5d39fe2577383d30b77edfbf62e3c1` |
| 转班生 s29 学情 | `2daff8d95c30abc1de02ef0aced47805c166d727ea9df1f2728ad7d563e11b7f` |

`compare()` 核对了班级默认、学情 s01，以及纸卷列表核心字段投影。三项都是 true。

## 纸卷列表与首屏请求

核心字段投影（不含新摘要字段，按 `paper_id` 排序）的指纹不变。省略 `limit` 时仍返回全部可见卷。传入 `limit` 后才分页，所以优化前 `limit=20` 与全量同字节、同指纹；优化后 `limit=20` 是真分页，指纹允许不同。

| 规模 | 优化前全量冷启动 / 字节 | 优化后全量冷启动 / 字节 | 优化后 limit=20 冷启动 / 字节 | 优化前首屏请求（逐卷 intake） | 优化后首屏请求（逐卷 intake） |
| --- | --- | --- | --- | --- | --- |
| 场景 A，90 张有权卷 | 0.331134s / 58523 | 0.097654s / 68653 | 0.077226s / 15360 | 脚本仍按旧客户端计 92 次，其中 intake 90 | 见下方说明 |
| 30 | 0.128408s / 18293 | 0.033611s / 21762 | 0.023842s / 14559 | 32 次，intake 30 | 4 次，intake 1 |
| 100 | 0.355402s / 60924 | 0.033346s / 72167 | 0.021496s / 14563 | 102 次，intake 100 | 4 次，intake 1 |
| 1,000 | 3.487111s / 609025 | 0.137908s / 720172 | 0.070034s / 14567 | 1002 次，intake 1000 | 4 次，intake 1 |

全量字节变大，是因为每张卷多了 `received_pages`、`missing_pages`、`has_received`、`confirmed_items`、`total_items`、`recheck_count`。核心投影指纹仍是：

| 规模 | 核心指纹 |
| --- | --- |
| 场景 A 全量 | `52633ad793420e0361b45413cdf1356d084c7479249bee783f6cebbc02ca332c` |
| 30 | `0ba6167e045a9bf4a3a14e0c5a8e96cc78eba87add76a4387b7852e2846c2f43` |
| 100 | `a975666dc6e448c49a9870f0960b48b4b47042d0f97cc2eb59560723eefa29a9` |
| 1,000 | `3f8fc873b5673d45f54154813a28c0c7b5bca8cf0e3739d681e0f9f362877634` |

1,000 卷全量暖 p50 / p95：优化前 3.342419s / 3.512787s，优化后 0.117721s / 0.142378s。`limit=20` 暖 p50 / p95：优化前 3.368409s / 3.565102s（当时参数被忽略，字节仍是 609025），优化后 0.068541s / 0.098440s，字节 14567。失败数都是 0。

优化后首屏模拟（`client_profile=summary`）在 30、100、1,000 卷上相同：导航 1 次 `limit=1`，intake 0 次；批改列表 1 次分页，intake 0 次；收卷台 1 次分页加 1 次当前卷 intake，再加 1 次学生列表，合计 3 次，其中 intake 1 次。合计 4 次 HTTP，不随卷数增长。场景 A 的 `legacy_open` 在两份 JSON 里都按旧客户端逐卷计，用来对照旧行为，不是优化后的页面。

## EXPLAIN（M03-B / PERF-04 的输入）

在同一套 PostgreSQL 16 上执行 `EXPLAIN (ANALYZE, BUFFERS)`。本批没有加索引。下面是计划第一行。完整文本在 `m03a-after.json` 的 `explain`。小数组探测用的是 `p-s01-1`、`p-s01-2` 和 `q1`、`q2`，行数少，规划器选择顺序扫描不代表大列表一定该加索引。

| 语句 | 计划开头 |
| --- | --- |
| `papers_order` | Sort，实际 0.069..0.072 ms，100 行；其下是 `papers` 顺序扫描 |
| `papers_for_students` | Sort，实际 0.022..0.023 ms，8 行；`student_id = ANY` 顺序扫描 |
| `items_one_paper` | Bitmap Heap Scan `practice_item`，9 行 |
| `items_many` | Sort `paper_id, order_no`，18 行 |
| `decisions_one_paper` | Bitmap Heap Scan `teacher_decision`，9 行 |
| `decisions_many` | Sort，15 行 |
| `intake_one_paper` | Bitmap Heap Scan `intake_page`，9 行 |
| `intake_many` | Seq Scan `intake_page`，滤掉 607 行，留下 13 行 |
| `snapshot_one` | Index Only Scan `approvals_pkey`，1 行 |
| `snapshots_many` | Seq Scan `approvals`，`question_version_id = ANY`，2 行 |
| `grant_one` | Seq Scan `teacher_grants`，1 行 |
| `lessons_many` | Sort `book_id, lesson_order`，3 行 |

`intake_many` 与 `snapshots_many` 在这份小探测上是顺序扫描。是否加组合索引留到 M03-B，用完整授权 id 列表再比选择性和写放大。

## 回退

没有新迁移，最新迁移仍是 V032。没有新索引。回退本分支即可回到 `fd201ec` 的查询和列表形状。不需要删索引，不需要降级数据库。隔离容器 `k12-m03a-pg` 在全量测试结束后删除，不进入试用环境。
