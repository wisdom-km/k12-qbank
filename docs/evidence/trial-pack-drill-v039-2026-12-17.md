# V039 空库试用包演练

日期：2026-12-17。仓库是 `D:\Qbank`，分支 `feat/m08a-e2e-acceptance-and-v039-drill`，起点是 main 的 `4ce80f6bd1a6f678d059d5f14475b32d679ba82d`（PR #183 的合并）。演练跑的是该工作区里的 `scripts/drill_trial_pack.py`。该脚本在第 3 段之后调用 `scripts/drill_trial_v2.py`。解释器是 conda 环境 `k12-qbank`。本页只记录这次空库演练实际打印的结果。没有真实学生姓名、学号或密钥明文。

调用方库是 `k12_m08a_caller`，只用来读取主机、端口和角色，并核对 `current_database()`。容器是临时的 `k12-m08a-pg`，镜像 `postgres:16-alpine`，只绑定 `127.0.0.1:55433`，认证为 trust，用户是 postgres。演练新建 `k12_r11_src` 与 `k12_r11_dst`，结束后删除。没有连接本机库 `k12`，没有连接试用库 `k12_trial`，没有执行 migrate down，没有碰数据卷 `k12_trial_pg`、`k12_trial_files` 或 `k12_trial_logs`，没有重启试用容器。没有调用火山引擎，没有跑 `scripts/ai_probe.py`。没有读取 `.env.trial`。夹具书号仍是 `synth-r11-book`。机构名、标语、学生显示名和 API Key 都是合成值，只存在于那两个临时库，标准输出不打印它们。

## 命令和结果

```text
python scripts/drill_trial_pack.py --container k12-m08a-pg
```

调用方库名是 `k12_m08a_caller`。退出码 0。脚本自己的 `elapsed_ms` 是 18250。标准输出：

```text
PHASE 1 ok
PHASE 2 ok
PHASE 3 ok
PHASE 4 ok
PHASE 5 ok
PHASE 6 ok
TRIAL PACK DRILL PASS migrations=39 books=1 papers=2 backup_verified=yes restored_match=yes v2_restored=yes archived=1 elapsed_ms=18250
```

`migrations=39` 来自 `backend.bootstrap.migrate.discover`，没有写死 39。空库 `k12_r11_src` 的 `schema_migrations` 与仓库 V001–V039 逐条一致，其中包含 V039。PHASE 4 只有在 `restore_trial.py --verify-only` 的输出含 `VERIFIED` 时才打印。PHASE 6 只有在归档核对输出含 `ARCHIVE VERIFIED` 时才打印。这两行都打印了。

演练结束后，`pg_database` 里没有 `k12_r11_src` 和 `k12_r11_dst`。调用库 `k12_m08a_caller` 没有 `schema_migrations`，没有被这次演练升级。试用容器没有为这次演练重建：`k12-trial-app-1` 仍是 `6181ac92a101adcdb990490e313a58698eb4ba04221bb818be9c7a7bc85b7624`（2026-12-17T12:47:04.942276916Z），`k12-trial-postgres-1` 仍是 `c885a7820b08eab908260f80e62b69ed08fd89e5fb11964b8f003403399e0df3`（2026-12-17T11:17:40.587540271Z），`k12-trial-nginx-1` 仍是 `d2a001eeb362f96032ec0485516a8cecb2e5a6f61493b25536c82e95f82362d9`（2026-12-17T11:17:40.61606783Z）。主机端口 8765 没有监听。git tag 没有变动。`draft-contract-1` 的 peel 是 `9ed0d392efcf55d28009405cee903b195566e04b`。`v0.2.0` 的 peel 是 `925bc36a95dc9c3b61709c21cfddc31fb4dbe5fd`。`v0.3.0` 的 peel 是 `dffee8e73cfe8ddb7a54026a5912b69e3ba47f96`。

## 这次核对了什么

脚本在 `try ... finally` 里跑。失败也会停掉它自己启动的 uvicorn，并删除两个临时库和临时目录。通过行只在清理之后、两个临时库都已不在时打印。

1. 空库以 `K12_ENV=production` 和 `K12_AI_PROVIDER=mock` 启动。已应用迁移与仓库一致，共 39 个，其中包括 V028、V030 与 V039。引导管理员改密前写操作被拒绝，改密后放行。合成三目录书先预演再写入。
2. 管理员建立老师和学生并授权数学。老师核准并发布后出卷，mock 识别，批改至少一题采用、一题改判为错，再出一份练习。识别率对账计数不小于 1。
3. 2.0 路径仍由 `scripts/drill_trial_v2.py` 跑完，再取指纹。加密联合备份在这些数据写入之后进行。恢复到空库 `k12_r11_dst` 后，原有快照与 2.0 指纹都与备份前一致。通过行里的 `v2_restored=yes` 表示这组行与备份前完全一致。比较包含 `schema_migrations`，因此恢复后的库也是 V001–V039。
4. 到期收卷照片先预演再加密归档。`archived=1`。恢复后的服务上，该照片为 410。两份 PDF 仍是 200。

第 3 段第一次停在 `phase=3 code=partial`。正式结论自 M01-B 起要求该题所在页已有收卷照片，无图时返回 `intake_photo_required`。补上合成页之后，又停在 `phase=3 code=batch_intake`，响应是 `409 intake_ownership_conflict`：试用包前面已经用同一张样张收过另一张卷，同一字节不能再归到批量卷。最小修复只在 `scripts/drill_trial_v2.py`：批量卷写入「部分对」之前，先上传一张校验和不同的合成 JPEG，并仍断言结论是 `partial`。`scripts/drill_trial_pack.py` 没有改。没有放宽通过条件，没有改产品规则，没有新迁移。

口令、配置密钥和槽位密钥只放在子进程环境变量或临时库密文里。标准输出没有连接串、备份口令、引导口令、老师口令或 API Key。

## 这次没有覆盖

- R6a 的 20–50 页真实学生手写样张，以及火山引擎实测和阈值、模型拍板。
- 真卷打印实拍后的版式微调。
- 机构操作录屏。分镜在 `docs/ops/trial-recording-script.md`，片子由人来录。
- 正式 CA 证书。
- 规模化备份策略。
- 外部错误接收方，以及真实错误回执。
- 试用容器上的再次重建。试用库里的 V039 来自合入 PR #183 之后的试用升级，不是这次临时库演练。
- V08、V09 的教师实操时长、真实成本、真实部署签收。这些不由这次空库演练代替。五人一课两轮的 HTTP 验收在 `tests/test_m08a_five_student_two_rounds.py`，另记。

演练之后，同一个临时容器里的库 `k12_m08a_scratch` 跑了 `python -m unittest discover -s tests -v`。退出码 0。`Ran 1105 tests in 239.154s`，`OK`（1105 通过、0 失败、0 跳过）。测完执行 `docker rm -f -v k12-m08a-pg`。容器名已不在。主机端口 55433 的 LISTENING 数为 0。调用库和两个演练库都随容器删除。

核对清单在 `docs/ops/trial-handoff-checklist.md`。2026-12-06 那次 30 个迁移的记录仍在 `docs/evidence/trial-pack-drill-v030-2026-12-06.md`。本页不改那一页。
