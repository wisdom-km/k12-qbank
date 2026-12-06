# V030 空库试用包演练

日期：2026-12-06。仓库是 `D:\Qbank`，分支 `feat/b17-v030-trial-drill-and-nav-copy-sync`，起点是 main 的 `4443aca`（PR #154 的合并）。演练跑的是该工作区里的 `scripts/drill_trial_pack.py`。该脚本在第 3 段之后调用 `scripts/drill_trial_v2.py`。解释器是 conda 环境 `k12-qbank`。本页只记录这次空库演练实际打印的结果。没有真实学生姓名、学号或密钥明文。

调用方连接串指向 `k12_d5_schema`，只用来读取主机、端口、角色和口令，并核对 `current_database()`。演练新建 `k12_r11_src` 与 `k12_r11_dst`，结束后删除。没有连接本机库 `k12`，没有执行 migrate down，没有连接试用库，没有碰数据卷 `k12_trial_pg`，没有重启试用容器。没有调用火山引擎，没有跑 `scripts/ai_probe.py`。夹具书号是 `synth-r11-book`。机构名、标语、学生显示名和 API Key 都是合成值，只存在于那两个临时库，标准输出不打印它们。

## 命令和结果

```text
python scripts/drill_trial_pack.py
```

退出码 0。脚本自己的 `elapsed_ms` 是 17070。标准输出：

```text
PHASE 1 ok
PHASE 2 ok
PHASE 3 ok
PHASE 4 ok
PHASE 5 ok
PHASE 6 ok
TRIAL PACK DRILL PASS migrations=30 books=1 papers=2 backup_verified=yes restored_match=yes v2_restored=yes archived=1 elapsed_ms=17070
```

`migrations=30` 来自 `backend.bootstrap.migrate.discover`。空库 `k12_r11_src` 的 `schema_migrations` 与仓库 V001–V030 逐条一致，其中包含 V030。PHASE 4 只有在 `restore_trial.py --verify-only` 的输出含 `VERIFIED` 时才打印。PHASE 6 只有在归档核对输出含 `ARCHIVE VERIFIED` 时才打印。这两行都打印了。

演练结束后，`pg_database` 里没有 `k12_r11_src` 和 `k12_r11_dst`。调用库 `k12_d5_schema` 的 `schema_migrations` 仍是 20 行，没有被这次演练升级。主机 `postgres` 容器 `f2e4d9a40d01` 仍是 2026-11-25T05:46:40Z 启动。试用容器没有为这次演练重建：`k12-trial-app-1` 仍是 `db61e015`（2026-12-06T14:27:01Z），`k12-trial-postgres-1` 仍是 `c885a782`（2026-12-04T06:26:24Z），`k12-trial-nginx-1` 仍是 `d2a001ee`（2026-11-28T06:12:30Z）。临时目录已删除。没有残留的演练 uvicorn 进程。主机端口 8765 没有被占用。git tag 没有变动。

## 这次核对了什么

脚本在 `try ... finally` 里跑。失败也会停掉它自己启动的 uvicorn，并删除两个临时库和临时目录。通过行只在清理之后、两个临时库都已不在时打印。

1. 空库以 `K12_ENV=production` 和 `K12_AI_PROVIDER=mock` 启动。已应用迁移与仓库一致，共 30 个，其中包括 V028 与 V030。引导管理员改密前写操作被拒绝，改密后放行。合成三目录书先预演再写入。
2. 管理员建立老师和学生并授权数学。老师核准并发布后出卷，mock 识别，批改至少一题采用、一题改判为错，再出一份练习。识别率对账计数不小于 1。
3. 2.0 路径仍由 `scripts/drill_trial_v2.py` 跑完，再取指纹。加密联合备份在这些数据写入之后进行。恢复到空库 `k12_r11_dst` 后，原有快照与 2.0 指纹都与备份前一致。通过行里的 `v2_restored=yes` 表示这组行与备份前完全一致。比较包含 `schema_migrations`，因此恢复后的库也是 V001–V030。
4. 到期收卷照片先预演再加密归档。`archived=1`。恢复后的服务上，该照片为 410。两份 PDF 仍是 200。

口令、配置密钥和槽位密钥只放在子进程环境变量或临时库密文里。标准输出没有连接串、备份口令、引导口令、老师口令或 API Key。

## 这次没有覆盖

- R6a 的 20–50 页真实学生手写样张，以及火山引擎实测和阈值、模型拍板（`#103`）。
- 真卷打印实拍后的版式微调（`#98`）。
- 机构操作录屏。分镜在 `docs/ops/trial-recording-script.md`，片子由人来录。
- 正式 CA 证书（`#28`）。
- 规模化备份策略（`#35`）。
- 外部错误接收方（`#47`）。
- 试用容器上的再次重建。试用库里的 V030 来自合入 PR #153 后的 app 启动，不是这次临时库演练。

核对清单在 `docs/ops/trial-handoff-checklist.md`。同日较早的 28 个迁移记录仍在 `docs/evidence/trial-pack-drill-2026-12-06.md`。2026-11-28 那次 20 个迁移的记录仍在 `docs/evidence/trial-pack-drill-2026-11-28.md`。本页不改那两页。
