# 卷面版式参数

新卷按题目高度往下排。参数在 `backend/practice/domain/paper_layout.json`。要换一份，把 `K12_PAPER_LAYOUT_PATH` 指到另一份 JSON。空着就用仓库里的这一份。

已发出的卷用出卷时抄进 `papers.layout_params` 和 `practice_item_box` 的坐标。改这个文件，或改环境变量指向的文件，都不移动那些卷。下一份新卷才用新参数。

`slots_per_page` 为 1 或 4 的旧卷不读这份参数，仍按槽位打开。

## 参数

单位是 PDF 点。1 点 = 2.54 / 72 cm，约 0.0353 cm。A4 是 595 × 842 点。

| 字段 | 默认 | 约合 | 下限 |
| --- | --- | --- | --- |
| page_width | 595 | 21.0 cm | 不小于 0 |
| page_height | 842 | 29.7 cm | 不小于 0 |
| margin_left / margin_right | 48 | 1.69 cm | 不小于 0 |
| margin_top | 36 | 1.27 cm | 不小于 0 |
| margin_bottom | 42 | 1.48 cm | 不小于 0 |
| font_size | 11 | 0.39 cm | 不小于 0 |
| line_height | 16 | 0.56 cm | 不小于 font_size |
| header_x | 48 | 距左 1.69 cm | 不小于 0 |
| header_y | 812 | 基线距底 28.6 cm | 不小于 0 |
| header_font_size | 10 | 0.35 cm | 不小于 9 pt |
| qr_module | 1.8 | 0.0635 cm | 不小于 1.7 pt |
| qr_quiet_modules | 4 | 静区每边 0.25 cm | 整数，不少于 4 |
| mark_size | 14 | 0.49 cm | 不小于 12 pt |
| mark_inset | 16 | 0.56 cm | 不小于 0 |
| letter_width | 36 | 1.27 cm | 不小于 28 pt |
| letter_height | 24 | 0.85 cm | 不小于 20 pt |
| blank_width | 156 | 5.50 cm | 不小于 0 |
| blank_height | 24 | 0.85 cm | 不小于 0 |
| blank_gap | 10 | 0.35 cm | 不小于 0 |
| small_height | 80 | 2.82 cm | 不小于 0 |
| medium_height | 160 | 5.64 cm | 不小于 0 |
| large_height | 240 | 8.47 cm | 不小于 0 |
| item_gap | 12 | 0.42 cm | 不小于 0 |
| box_top_gap | 6 | 0.21 cm | 不小于 0 |

二维码固定 29 × 29 个模块。默认码面 52.2 点，约 1.84 cm。加上四周各 4 个模块的静区，整块 66.6 点，约 2.35 cm。默认放在右上角页边之内：原点 x = 487.6 点，y = 746.6 点。页眉在左上角，和这块不重叠。

`letter` 是选择题字母框，画在题号那一行的右侧，不加 `box_top_gap`。`blanks` 是填空小框，个数等于题干里连续下划线（至少两个 `_`）的段数；一段都没有时仍画一个。默认宽 156 点、高 24 点、框间距 10 点。正文宽 499 点时一行排 3 个：3×156 + 2×10 = 488。框宽不随标准答案的字数变化。`small`、`medium`、`large` 是通栏大框。`large` 默认高 240 点。`full` 从题干下沿再留出 `box_top_gap` 之后占到正文区底边，底边仍是 `margin_bottom`，高度不是表里的固定数。

`box_top_gap` 是题干最后一行的下沿到下方答题框上沿的留白。`blanks`、`small`、`medium`、`large`、`full` 都留这一段。

## 选择题选项

2 到 4 个选项时，按不折行的实测宽度自动分栏。列间距是 max(字号, 12) 点。先试排成一行，列数等于选项个数。放不下，且选项至少 3 个时，再试两列。仍放不下，则每项单独占满正文宽，并按宽度折行。选项里有换行符时不进多列。少于 2 个或多于 4 个选项时，每项单独一行。

同一行的多列共用一条基线。含分数的选项，这一行的高度取各列里最高的一块。

单题可以传 `option_cols`：`auto`（默认）、`4`、`2`、`1`。指定的列数放不下时，降到更少的列，文字不重叠、不截断。这个参数不在 JSON 里。多写进 JSON 会被拒绝。

`qr_x` 与 `qr_y` 可以省略，也可以同时为 null。省略时二维码仍在右上角，原点 x = 487.6，y = 746.6。两个都给出时，原点就是这两个数。正文区上界同时避开页眉，以及位于上半页的二维码（含四周静区）。只给其中一个会被拒绝。给出的值必须是有限非负数字。除此之外，未列出的字段会被拒绝。布尔值不当成数字。

## 公式

公式的字号跟随上面的 `font_size`。流式新卷默认 11。槽位卷和单题旧版式里的公式用 12，不读这份 JSON。

下面的比例写在 `backend/practice/domain/formula.py`，不是本文件的字段。多写进 JSON 会被拒绝。

| 名字 | 值 | 含义 |
| --- | --- | --- |
| SCRIPT_SCALE | 0.7 | 上标和下标相对正文字号 |
| SUPERSCRIPT_RISE | 0.45 | 上标基线相对正文基线上移，乘字号 |
| SUBSCRIPT_DROP | 0.22 | 下标基线相对正文基线下移，乘字号 |
| FRACTION_GAP | 0.16 | 分子、分母到分数线的间距，乘字号 |
| FRACTION_AXIS | 0.22 | 分数线相对正文基线上移，乘字号 |

一行里有分数时，这一行的高度取这一行里最高的一块，且不小于 `line_height`。下一道题从这个高度之后再排。一个公式不拆到两行。比整行还宽时出卷返回 `formula_too_wide`。

## 校验

production：文件读不出、不是对象、缺字段、多字段、不是数字、或低于下限，进程启动失败。标准输出一条 `startup_refused`，`outcome` 是 `layout_invalid:` 加字段名。说明写在标准错误，并写出是哪个字段。

development：同样的文件不阻止启动。出卷时返回 `layout_invalid`，说明里有字段名。卷不会写入。

一道题的题干加答题区超过一整页正文区：出卷返回 `item_too_long`，说明是第几题、哪个 `question_version_id`。没有任何一行被丢掉。卷不会写入。

## 换一份参数

1. 复制 `backend/practice/domain/paper_layout.json`。
2. 只改要试的数字，保持字段名不变。
3. 设置 `K12_PAPER_LAYOUT_PATH` 为这份文件的绝对路径。
4. 重新启动进程。production 会在启动时检查；development 在下一次出卷时检查。

## 实测微调

1. 用当前参数出一份卷，打印。
2. 用手机拍这一页。
3. 看右上角二维码能不能扫出卷号和页码。扫不出时，先把 `qr_module` 加大，仍不要小于 1.7。静区保持至少 4 个模块。
4. 看 `letter` 框够不够写一个字母，大框够不够写步骤。不够就加大对应的宽或高，不要低于表里的下限。
5. 页眉若和二维码挤在一起，改 `header_x`、`header_y` 或页边距，再出一份新卷。
6. 已发出的卷不要重出。改完参数后出的下一份才用新数字。对照时打开两份 PDF，看旧卷的框没有跟着动。

## 命名卷面模板

上表是 JSON 文件的下限。`K12_PAPER_LAYOUT_PATH` 指向的文件仍按上表检查，四边距可以小于 24 pt。写入 `paper_layout_template` 时更严：

- `blank_width` 不小于 36，`blank_height` 不小于 20。
- `mark_inset` 不小于 16。四边 `margin_*` 都不小于 24。
- 正文宽不小于 200。正文高必须放得下一道大解答题（大于 `large_height + line_height + box_top_gap + item_gap`）。
- 二维码含静区的整块、页眉外框，都要落在距纸边至少 16 pt 的安全区内。
- 二维码含静区不与四个定位块重叠。页眉外框不与四个定位块重叠，也不与二维码含静区重叠。

管理员打开 `/admin` 的「卷面模板」。可以载入已有模板，基于当前复制一份新的，改名称和全部版式参数，用目录里的 1 到 3 道题预览整页 PDF。预览带上尚未保存的 `draft_params`，不写库。保存、设为默认、删除非默认模板都在这一页。

已登录的老师和管理员都可以 `GET /api/layout/templates`。这条不写审计。写操作只有管理员，并且受 CSRF 保护：

- `GET /api/admin/layout/templates`
- `POST /api/admin/layout/templates` 创建，成功 201，审计 `layout_template_created`
- `PUT /api/admin/layout/templates/{template_id}` 更新，审计 `layout_template_updated`。`builtin-default` 不能改。
- `POST /api/admin/layout/templates/{template_id}/default` 设为全局默认，审计 `layout_template_default_set`。把 `builtin-default` 设为默认时，清掉库里所有 `is_default`。
- `DELETE /api/admin/layout/templates/{template_id}` 删除非默认模板，审计 `layout_template_deleted`。删除 `builtin-default` 或当前默认模板返回 409 `default_template_protected`。

校验失败是 400 `validation_failed`，说明里有字段或碰撞原因。不存在是 404 `not_found`。老师写管理员路由是 403 `permission_denied`。

`POST /api/admin/layout/preview` 在原有 `question_version_ids` 和 `draft_overrides` 之外，可以再带 `template_id` 或 `draft_params`。有 `draft_params` 时先按模板规则校验，再画整页。仍返回 `application/pdf`，不写库、不写文件、不写审计。优先级是未保存的 `draft_params`，然后 `template_id`，然后当前默认模板，最后是 JSON 文件。

老师在出卷区选择「版式模板」。发卷把选中的 `template_id` 交给 `POST /api/practice/papers`。新卷把当时的参数抄进 `papers.layout_params`，把答题框抄进 `practice_item_box`。之后改模板或删模板，不移动已经发出的卷。页眉仍只印外部学号和页码。

## 拖拽画布（Batch L3b）

`/admin` 的「卷面模板」是一张 A4 画布。二维码、页眉和边距可以拖。画布提供 3 套快捷预设。松手或改数字之后，页面等一小段时间再请求已有的预览接口，取回真实 PDF。预览仍不写库。挂载页面或只切换模板时不自动出 PDF。

## 混合自然流与逐题复核（Batch L4）

V022 给 `question_layout_override` 增加可空的 `answer_style`，取值是 `auto`、`inline`、`box`。不回填，没有外键。

- `auto`：选择题的空括号加宽后留在行内（`letter_inline`）。短填空在行内画横线（`blank_inline`）。长填空和解答仍单独占一个框。
- `inline`：强制把能放进行内的空留在题干里。
- `box`：强制单独画框，即使题干里已经有空括号。

单独的框用灰色 `0.55 0.55 0.55`、线宽 `0.6` 描边，不填实心。定位标记、二维码、题干和横线仍是黑色。`/admin` 的单题覆写是逐题排版复核台：可按课时和是否已覆写筛选，改完看真实 PDF。已发出的卷不因这次覆写而移动。

## 分数行距（Batch P3a）

一行里的公式若高于普通行高，这一行的高度取 `max(line_height, 公式自身高度 + 6 pt)`。普通文字行仍用 `line_height`。题干和选项同时存在时，选项第一行的 ascent 再加 4 pt，分数的分子不再贴到上一行括号。

## 打印防缩放提示与后续傻瓜化适配待办

打印这份 PDF 时选择「实际大小」或「100%」。不要选「适应纸张」或「缩放到可打印区域」。缩小会改二维码模块的尺寸，也会改答题框的高度，手机可能扫不出码，手写也会挤出框外。

家用或机构打印机的连接，以及一键傻瓜化打印，仍是后续待办。这一节只记下提示，不在本批接打印机。
