# 批准

没记在这里的，不算批准。

| 时间 | 原话 | 批了什么 | 落点 |
| --- | --- | --- | --- |
| 2026-11-14 | 用户要求按从想法到架构的流程，把方案写入 `D:\Qbank`。 | 用方案 1.1 作为需求基线写约束文档。 | PRD、ARCHITECTURE、RULES、ADR。 |
| 2026-12-13 | 确认 2026-12-13 整册规格，授权按你的建议推进 M00～M03，先按 M00-A / M00-B 拆分启动 | 确认 2026-12-13 整册规格为产品蓝图，授权在工作分支按 M00-A → M00-B → M01 → M02 → M03 推进单班核心缺陷修复与性能优化；不含 M04～M08 编码授权，不替代机构对 DEC-01/02/04/05/06 的签字，不构成真机验收或对外发布（G3）放行。 | PRD.md、ARCHITECTURE.md、docs/spec-changelog.md、docs/exec-plans/active/qbank-2026-12-13/（含 progress.md）。 |
| 2026-12-14 | 用户确认 M00～M03 升级与实测通过，授权开启第二步 M04（先按 M04-A → M04-B → M04-C 推进知识库可维护架构与有理数样本）。 | 授权在工作分支按 M04-A（数据合同、V033 迁移与后端 API）→ M04-B（七上数学「有理数」前端左树右编 CRUD 与知识包闭环）→ M04-C（OCR/AI 草稿箱与左图右文核验工作台）推进知识库可维护架构；不含 M05～M08 编码授权，不替代机构对 DEC-01/02/04/05/06 的签字，不构成对外发布（G3）放行。 | docs/exec-plans/active/qbank-2026-12-13/（04、05、06、07、10、progress.md、progress.csv）与 backend/knowledge/。 |
| 2026-12-15 | 确认授权开启 M05，按 M05-A → M05-B → M05-C 推进 | 授权在工作分支按 M05-A（一级错题中心与独立验证闭环）→ M05-B（个性化组题与共同+个性差异化发卷）→ M05-C（L1–L5 掌握度、新六维能力与固定发布版报告）推进；不含 M06～M08 编码授权，不替代机构对 DEC-01/02/04/05/06 的签字，不构成对外发布（G3）放行。 | docs/exec-plans/active/qbank-2026-12-13/（03、06、07、10、progress.md、progress.csv）与 backend/practice/、apps/web/src/mistakes_page.jsx。 |
| 2026-12-16 | 确认授权开启 M06，按 M06-A → M06-B → M06-C 推进 | 授权在工作分支按 M06-A（备课教案、课程小班、课次与课堂练习）→ M06-B（同窗口课堂内置演示与公开安全投影）→ M06-C（互动数轴/绝对值组件与临时板书恢复）推进；不含 M07～M08 编码授权，不替代机构对 DEC-01/02/04/05/06 的签字，不构成对外发布（G3）放行。 | docs/exec-plans/active/qbank-2026-12-13/（04、06、07、10、progress.md、progress.csv）与 backend/practice/、apps/web/src/teaching_page.jsx。 |
| 2026-12-17 | 确认授权开启 M07，按 M07-A → M07-B → M07-C 推进 | 授权在工作分支按 M07-A（学生账号、门户授权与复习调度的迁移和后端 API）→ M07-B（统一学生网页）→ M07-C（教师端账号与开放开关界面）推进；不含 M08 编码授权，不替代机构对 DEC-01/02/04/05/06 的签字，不构成对外发布（G3）放行。 | docs/exec-plans/active/qbank-2026-12-13/（05、06、07、10、progress.md、progress.csv）与 backend/identity/、backend/practice/。 |
| 2026-12-17 | 确认授权开启 M08。按 M08-A → M08-B 推进 | 授权在工作分支按 M08-A（V08、V09 的自动化验收：五人一课两轮、多班可比范围、安全与恢复校验，以及 V001–V039 空库演练证据）→ M08-B 推进；不含 M09，不替代机构对 DEC-01/02/04/05/06 的签字，不构成对外发布（G3）放行。 | docs/exec-plans/active/qbank-2026-12-13/（00、09、10、progress.md、progress.csv）、docs/evidence/trial-pack-drill-v039-2026-12-17.md 与 tests/test_m08a_five_student_two_rounds.py。 |

这不是机构对 DEC-01 到 DEC-06 的确认，也不是对技术栈的确认。

2026-12-13 这一行仍不代表机构对 DEC-01、02、04、05、06 的确认，也不代表对外发布许可。
