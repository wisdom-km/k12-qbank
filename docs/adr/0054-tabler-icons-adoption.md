# ADR 0054 网页图标改用 Tabler Icons

状态：accepted，切片：web

## 背景

ADR 0053 把网页线性图标定成 `@heroicons/react` 的 24/outline。教学闭环继续加长之后，核验、停用、名册、学期档案、数据治理和扫码都要有各自的图形。Heroicons 的教育、数学和教务图形不够用，全站笔画也不统一。

## 选项

1. 继续用 `@heroicons/react`，缺的图形用手写 SVG 补。
2. 换成 `@tabler/icons-react`。它是 MIT，五千九百多个线性图标里有书本、学期、表格、机器人和学籍这一类图形。统一 `stroke=1.75`，和现有 Apple 式细线一致。只在网页构建期使用。

## 决定

不选 1。手写图形会和现有图标的线宽、圆角再次分开。

选 2。`@tabler/icons-react` 3.55.0（MIT）只进 `apps/web` 的 devDependencies。页面按单个图标文件具名引入，不使用 `import *`，避免把整库打进产物。`BrandMark` 仍是本地图形。Python 运行时不安装这个包。ADR 0053 里关于加密槽位的决定不变。本条只替换图标库。

## 后果

- `@heroicons/react` 从 `package.json` 和锁文件移除。
- 图标组件统一 `className="icon"` 与 `stroke={1.75}`。
- 构建期传递依赖 `@tabler/icons` 3.55.0 也是 MIT，不进 Python 进程。
