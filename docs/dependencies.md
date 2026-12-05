# 锁定依赖

日期：2026-11-16。这一页记录已经锁进仓库的依赖。运行依赖在仓库根的 `requirements.txt`，用 `==` 钉死。构建依赖在 `apps/web/package.json`，锁文件是 `apps/web/package-lock.json`。

2026-11-18 增加构建期的 `openapi-typescript`。再加包时，同一改动里要有 ADR，许可证要在 MIT、BSD、Apache-2.0 里。见 ADR 0023。

2026-11-18 增加页面路由 `react-router-dom`。四个页面测试使用 `vitest` 和 `jsdom`，二者不进页面运行，也不进 Python 进程。见 ADR 0031。

2026-11-24 增加 `jsqr` 1.4.0。老师页在浏览器里读收卷二维码。没有运行依赖。见 ADR 0044。后端不加图片库。

2026-11-24 R6 不新增包。火山引擎适配器用已钉死的 httpx 0.28.1。见 ADR 0045。

2026-12-05 增加构建期 `tailwindcss` 3.4.19、`postcss` 8.5.34、`autoprefixer` 10.7.1、`@tailwindcss/forms` 0.5.11。见 ADR 0052。四者与它们的传递依赖只在构建网页时使用，不进 Python 运行时。`caniuse-lite` 随这次锁文件变为 1.0.30001830。新出现的 ISC 传递依赖是 `anymatch` 3.1.3、`fastq` 1.20.3、`glob-parent` 6.0.2，待人审。

2026-12-05 增加运行依赖 `cryptography` 51.0.1，许可证是 Apache-2.0 OR BSD-3-Clause，用于服务端 AES-256-GCM。它复用已在锁里的 `cffi`。当时增加的构建依赖 `@heroicons/react` 2.2.0 已在 2026-12-06 卸下。见 ADR 0053 与 ADR 0054。

2026-12-06 构建依赖改为 `@tabler/icons-react` 3.55.0（MIT）。传递依赖 `@tabler/icons` 3.55.0 也是 MIT。只在网页构建期按单个图标文件引入，不进 Python 运行时。见 ADR 0054。没有新的 Python 包。

名单以外的许可证标为待人审。这项决定不挡住其余合成路径上的修复。

## 运行依赖

这些包随合成 HTTP 进程安装。FastAPI 是 ADR 0012 已经采纳的网页框架。其余多为它和 uvicorn 带进来的传递依赖。标准库 `http.server` 能回一句健康检查，但不能替换已经采纳的框架。冒烟脚本本身用的是标准库 `urllib`。

| 包 | 版本 | 用途 | 许可证 | 更小的标准库做法 |
| --- | --- | --- | --- | --- |
| fastapi | 0.115.6 | 合成 HTTP 入口 | MIT | 已采纳，不用 `http.server` 替换 |
| starlette | 0.41.3 | FastAPI 的下层 | BSD-3-Clause | 同上 |
| uvicorn | 0.34.0 | 本机进程 | BSD-3-Clause | 同上 |
| pydantic | 2.14.3 | 请求体 | MIT | 手写解析能做这几个字段，但框架已经采纳 |
| pydantic_core | 2.50.4 | pydantic 的底层 | MIT | 同上 |
| annotated-types | 0.8.0 | pydantic 传递依赖 | MIT | 同上 |
| typing-inspection | 0.4.5 | pydantic 传递依赖 | MIT | 同上 |
| typing_extensions | 4.16.0 | 类型传递依赖 | PSF-2.0 | 3.12 已有一部分，这个钉死版本仍在锁里。PSF-2.0 不在 MIT、BSD、Apache-2.0 名单里，待人审 |
| anyio | 4.16.0 | Starlette 传递依赖 | MIT | 不单独调用 |
| click | 8.5.1 | uvicorn 传递依赖 | BSD-3-Clause | 不单独调用 |
| h11 | 0.16.0 | HTTP/1.1 解析 | MIT | 不单独调用 |
| idna | 3.20 | 主机名编码 | BSD-3-Clause | 不单独调用 |
| httpx | 0.28.1 | 测试客户端传递依赖。2026-11-24 起火山引擎适配器也用它，见 ADR 0045 | BSD-3-Clause | 冒烟已经用 `urllib`。测试客户端仍需要它 |
| httpcore | 1.0.9 | httpx 传递依赖 | BSD-3-Clause | 同上 |
| certifi | 2026.10.23 | httpx 的证书包 | MPL-2.0 | 本机合成回环不发到外网。MPL-2.0 不在名单里，待人审。不因为这项停掉其余修复 |
| argon2-cffi | 25.1.0 | 口令哈希 argon2id。见 ADR 0027 | MIT | 标准库哈希没有这次定下的内存成本 |
| argon2-cffi-bindings | 26.2.0 | argon2-cffi 的绑定 | MIT | 不单独调用 |
| cffi | 2.1.1 | argon2 绑定的传递依赖 | MIT | 不单独调用 |
| pycparser | 3.12 | cffi 的传递依赖 | BSD-3-Clause | 不单独调用 |
| psycopg | 3.2.13 | PostgreSQL 驱动。用户已预批准 `psycopg[binary]`。见 ADR 0028 | LGPL-3.0 | 已审。用户已于 2026-11-18 接受 LGPL-3.0。按未修改的依赖使用。不改仓库许可证 |
| psycopg-binary | 3.2.13 | psycopg 的二进制包 | LGPL-3.0 | 已审。用户已于 2026-11-18 接受 LGPL-3.0。按未修改的依赖使用 |
| psycopg-pool | 3.2.8 | 连接池。ADR 0028 把它视为该驱动的池 | LGPL-3.0 | 已审。用户已于 2026-11-18 接受 LGPL-3.0。按未修改的依赖使用 |
| tzdata | 2026.6 | psycopg 在部分系统上的时区数据 | Apache-2.0 | 不单独调用 |
| cryptography | 51.0.1 | 服务端 AES-256-GCM，加密机构 AI API Key。见 ADR 0053 | Apache-2.0 OR BSD-3-Clause | 标准库没有 AES-GCM |

## 构建依赖

只在构建网页时使用。构建结果是静态文件，由上面的 Python 进程送出。这些包不是 Python 运行时的一部分。

| 包 | 锁里的版本 | 用途 | 许可证 |
| --- | --- | --- | --- |
| react | 19.3.1 | 页面 | MIT |
| react-dom | 19.3.1 | 页面 | MIT |
| vite | 6.4.6 | 构建 | MIT |
| @vitejs/plugin-react | 4.7.0 | 构建 | MIT |
| openapi-typescript | 7.13.0 | 生成 `apps/web/src/api.types.ts`。只在检查时用，不进页面运行 | MIT |
| react-router-dom | 7.18.5 | 页面路由 `/login`、`/`、`/admin`。见 ADR 0031 | MIT |
| vitest | 5.1.1 | 四个页面测试。不进页面运行 | MIT |
| jsdom | 29.1.1 | 页面测试的浏览器环境。不进页面运行 | MIT |
| jsqr | 1.4.0 | 老师页在浏览器里读收卷照片上的二维码。见 ADR 0044。没有运行依赖 | Apache-2.0 |
| tailwindcss | 3.4.19 | 构建期把 Stitch 类名编译成静态 CSS。见 ADR 0052。不进页面运行，也不进 Python 进程 | MIT |
| postcss | 8.5.34 | Tailwind 的构建期编译器。见 ADR 0052。不进页面运行 | MIT |
| autoprefixer | 10.7.1 | 构建期给静态 CSS 加浏览器前缀。见 ADR 0052。不进页面运行 | MIT |
| @tailwindcss/forms | 0.5.11 | 构建期表单基础样式。见 ADR 0052。不进页面运行 | MIT |
| @tabler/icons-react | 3.55.0 | 构建期按单个图标文件打包线性图标，stroke 1.75。见 ADR 0054。不进 Python 进程 | MIT |

没有加入 reportlab 或 WeasyPrint。合成 PDF 仍由标准库写成一页 Helvetica，字体编码是 WinAnsi。中文用部署环境提供的字体，见 ADR 0024。字体文件不进仓库。

锁文件里还有这些构建期传递依赖。它们不进入 Python 进程。Apache-2.0 的 `baseline-browser-mapping` 和 BSD-3-Clause 的 `source-map-js` 在允许的许可证名单里。下面这些不在 MIT、BSD、Apache-2.0 名单里，待人审。这项决定不挡住其余修复，也没有为它增删包。

| 包 | 锁里的版本 | 用途 | 许可证 |
| --- | --- | --- | --- |
| caniuse-lite | 1.0.30001830 | `browserslist` 的浏览器数据。`@babel/helper-compilation-targets` 与 autoprefixer 在构建时用它 | CC-BY-4.0，待人审 |
| anymatch | 3.1.3 | Tailwind 传递依赖 chokidar 的文件匹配。只在构建期使用 | ISC，待人审 |
| fastq | 1.20.3 | Tailwind 传递依赖的队列。只在构建期使用 | ISC，待人审 |
| glob-parent | 6.0.2 | Tailwind 传递依赖 fast-glob 的路径处理。只在构建期使用 | ISC，待人审 |
| electron-to-chromium | 1.5.486 | `browserslist` 把 Electron 版本对应到 Chromium。构建时使用 | ISC，待人审 |
| semver | 6.3.2 | Babel 编译目标比较版本。构建时使用 | ISC，待人审 |
| lru-cache | 5.1.1 | `@babel/helper-compilation-targets` 的缓存。构建时使用 | ISC，待人审 |
| yallist | 3.1.1 | `lru-cache` 的传递依赖。构建时使用 | ISC，待人审 |
| picocolors | 1.1.1 | Babel 和 Vite 在构建输出里上色。构建时使用 | ISC，待人审 |
