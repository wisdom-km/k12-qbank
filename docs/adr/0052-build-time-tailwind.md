# ADR 0052 本地构建期 Tailwind CSS

状态：accepted，切片：全库/web

## 背景

新版 Stitch 导出稿用 Tailwind 工具类描述登录、老师工作台、收卷、批改台和管理员控制台的层级与间距。页面运行时不能请求外网 CDN，也不能为了看起来接近而另写一套手写布局 CSS。Windows 本机、Ubuntu CI 和 `docker/Dockerfile` 里的 `node:22-alpine` 必须能用同一份 `npm ci` 编出同一份静态 CSS。

## 选项

1. 继续用手写 CSS 近似 Stitch 的颜色、圆角和栏宽。
2. 在页面里加载 `cdn.tailwindcss.com`，运行时再编译类名。
3. 把 Tailwind 放进网页的构建期依赖，产物是纯静态本地 CSS。

## 决定

不选 1。手写近似会把稿里的类名和嵌套改掉，双视口对不上。

不选 2。运行时 CDN 要出网，也把未使用的类编译留到浏览器里。字体如果再去拉 Google Fonts，同样出网。

选 3。`apps/web` 的 devDependencies 使用纯 JavaScript 的 Tailwind CSS v3 系列：`tailwindcss`、`postcss`、`autoprefixer`、`@tailwindcss/forms`。四者都是 MIT。它们没有原生二进制，Windows、Ubuntu CI 和 Alpine 的 `npm ci` 走同一条路径。`docker/Dockerfile` 的网页阶段在 Vite 构建前执行 `npm ci`，不省略 devDependencies，因此不改 Dockerfile。构建产物是静态 CSS，由已有的 Python 进程送出。字体继续用系统无衬线栈和等宽栈。图标继续用内联 SVG。不请求 `cdn.tailwindcss.com`、`fonts.googleapis.com`、`fonts.gstatic.com` 或 Material Symbols。

## 后果

- 网页源码按 Stitch 稿保留类名字符串。条件状态用两段完整字符串，不在运行时拼接类名。
- 这些包和它们的传递依赖只在构建网页时使用，不进 Python 运行时。
- 传递依赖里新出现的 ISC 与 CC-BY-4.0 包记在 `docs/dependencies.md`，待人审。不因为这项停掉本批界面。
- 不改后端 Python、SQL 迁移或 OpenAPI。
