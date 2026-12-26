# 03 架构与代码

## 总体判断

**保持模块化单体，不拆服务。** 切片边界清楚，并且有脚本检查。内存和 PostgreSQL 两套适配器让测试很快。这些都值得留下。

要改的是三处：授权判断写了好几份，部分读取随数据量变慢，少数写入没有加锁。

## 安全

### SEC-01 撤销授权后仍能访问

**P0，已修。** 批改、收卷照片、AI 识别只比对「是不是出卷老师」，没有查当前授权。撤销后，8 个入口都还能用。

现在每个入口都查 `auth.allow(...)`，并且 `auth` 是必传参数，漏传会直接报错。

### SEC-02、SEC-03 家长分享的并发问题

**P0，已修。** 原来先读出整行，改完再整行写回，两个请求会互相覆盖。复现结果：

- 12 个错误访问码同时到达，全部放行，没有触发 5 次锁定。访问码只有 4 位，这会让猜码变得可行。
- 有人正在输入访问码时撤销链接，撤销会被覆盖，链接重新可用。

现在的读和写在同一把行锁里完成，见 `backend/practice/adapters/pg_parent_shares.py` 的 `change`。

### SEC-04 清除学生时有遗漏

**P0，已修。** 管理员清除一名学生后，部分记录和文件还留着。现在一起删除。有文件没删掉时，接口用 `files_left` 说明还剩几个，不再当成全部成功。

备份里的数据不受影响，仍按备份策略处理。

### SEC-05 归档后账号仍能登录

**P0，已修。** 归档学生时，同时停用学生账号，并让已登录的会话失效。

### SEC-06 授权判断收成一份

**P1，待做。** SEC-01 的根源是同一条规则写了多份：

| 位置 | 函数 |
| --- | --- |
| `practice/application/intake_photo.py` | `_allows` |
| `ai/application/recognize.py` | `_allows` |
| `practice/application/decide.py` | `_paper` |
| `practice/application/mistake_query.py` | `_can` |
| `practice/application/student_history.py` | `_granted` |

- 改法：在 practice 切片的公开接口里提供一个 `can_open_paper(actor, paper, auth)`，各处改为调用它。`ai` 通过公开接口使用，不直接导入内部模块。
- 顺序：先为每处补「撤销后拒绝」的测试，再逐处替换，一次一处。
- 验收：上表五个函数不再自己写授权规则，SEC-01 的测试不改就通过。

### 上传大小

已核对，不用改。知识包、名册和教材导入都有大小或条数上限，照片默认上限是 10 MiB（`K12_INTAKE_MAX_BYTES`）。

## 可靠性

### REL-01 连接池互相等待

**P0，已修。** 一个请求先占一个连接开事务，再向同一个池要第二个连接。请求一多，大家都在等第二个，服务就停住。现在总给第二步留一个连接，`K12_PG_POOL_MAX` 的默认值也调到 10。

### REL-02 等 AI 时服务停住

**P0，已修一部分。** 分享、收卷和 AI 草稿的阻塞操作已移到线程池。

**剩余，P1，待做。** 下面这些路由仍是 `async def`，里面直接做数据库或文件操作：

- `routes_branding`、`routes_ai_slots`、`routes_import`
- `routes_knowledge`（`pack_import`）、`routes_knowledge_review`
- `routes_teaching`（`evidence_post`）、`routes_teaching_presentation`、`routes_teaching_board`

- 改法：只在 `async def` 里读上传内容，其余放进 `run_in_threadpool`。不读上传内容的，直接改成 `def`。
- 验收：照 `tests/test_n01_runtime.py` 的写法，操作进行时 `/health` 仍能在 1 秒内应答。

### REL-03 判定和错题不同步

**P1，待做。** 老师保存判定后，错题记录在另一个事务里更新。第二步失败时，要等下次打开错题列表才补上。报告在这之前可能少算。

- 改法：把错题更新放进判定的同一个事务。两张表都在 practice 切片，不违反「跨切片不共享事务」。
- 验收：让错题写入失败，判定也不落库，接口返回失败，老师可以重试。

## 性能

现在 100 名学生没有问题。下面按「数据多了会慢」排序，数字要先测再定，沿用 [08 的测量方法](../qbank-2026-12-13/08-defects-performance.md)。

### PERF-N1 打开错题列表会写库并读全表

**P1，待做。** `GET` 错题列表时，`_materialize` 会补写缺少的记录，还会调用 `all_records` 和 `all_current` 读整张表。

- 改法，分两步：
  1. 先完成 REL-03，错题在判定时就写好，列表不再补写。
  2. 查询按学生和学科过滤，放进 SQL，加分页。
- 历史数据：写一个可重复运行的一次性补齐脚本，先试运行，再正式写。
- 验收：
  1. `GET` 不产生任何写入。
  2. 300 名学生时查询次数不随总记录数增长。
  3. 新旧两种算法的结果一致。

### PERF-N2 其他全量读取

**P2，待做。** 同样的写法还在 `personalized_compose.py`、`student_portal_read.py` 和 `ai/application/accuracy.py`。PERF-N1 完成后，复用同一个按学生过滤的查询。

## 代码结构

### ARC-01 接近行数上限的文件

**P1，待做。** `backend/**/*.py` 每个文件上限 800 行，由脚本检查。`teaching_desk.py` 已经正好 800 行，下一次改动就过不了检查。

| 文件 | 行数 | 怎么拆 |
| --- | --- | --- |
| `teaching_desk.py` | 800 | 教案、小班、课次各一个文件 |
| `import_book.py` | 793 | 读取、校验、写入分开 |
| `formula.py` | 785 | 解析和绘制分开 |
| `pack_io.py` | 749 | 导入和导出分开 |
| `decide.py` | 741 | 单题判定和批量采纳分开 |
| `roster.py` | 725 | 名册和升级分开 |

- 做法：只搬代码，不改行为，每个文件一个 PR。
- 验收：测试一行不改就全部通过。

### ARC-02 前端大页面

**P2，待做。** `grade_page.jsx` 约 970 行，`teacher_page.jsx` 约 880 行，状态和界面混在一起。

- 做法：把取数和写入放进自定义 hook，例如 `use_grade_paper.js`。页面只管显示。快捷键单独一个文件。
- 时机：和 PRD-02、UX-05 一起做，不单独重写。

### ARC-03 前端缺静态检查

**P2，待定。** 前端是纯 JSX，没有 ESLint。引入要先按规则写明用途和许可证（ESLint 是 MIT）。

- 建议只开两类规则：未使用变量，以及 React hook 依赖。先只报警告，清零后再设为失败。
- 接口字段已有生成的 `api.types.ts`，可以在新文件里用 JSDoc 引用，不急着全部改成 TypeScript。

## 部署

### OPS-01 代理后的真实地址

**P0，已修。** 登录按地址限流，但应用只看到 nginx 的地址。结果是一个人输错几次，全机构都被限流。现在 nginx 会覆盖写入真实地址，应用信任它。

应用容器不能直接对外开放端口，否则来访者可以伪造地址。`docker/compose.trial.yml` 目前没有开放。

### OPS-02 静态文件缓存

**P2，已修。** `/assets/*` 文件名带哈希，现在允许浏览器长期缓存。首页 HTML 不长期缓存，更新后刷新就能拿到新版本。
