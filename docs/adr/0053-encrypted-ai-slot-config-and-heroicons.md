# ADR 0053 加密的多槽位 AI 配置与 Heroicons

状态：accepted，切片：ai、web

## 背景

机构要在网页里维护四条 AI 通道：多模态批改、学情文本、整书入库和助教对话。后两条先留接口。API Key 不能明文进库、进日志、进响应。视觉批改保存后要马上生效，不必重启进程。页面上的手写图标线条不齐，需要一套可按需打包的线性图标。

## 选项

1. 继续只读环境变量。网页不能改模型，也不能给不同槽位用不同平台的 Key。
2. 把 API Key 明文写进 PostgreSQL，由管理页回显。
3. 用服务端 `K12_CONFIG_KEY` 做 AES-256-GCM，库里只留密文和末四位提示。视觉槽位启用后优先于环境变量。图标用 `@heroicons/react` 的 24/outline，按需打进网页包。

## 决定

不选 1。四个槽位和「共用主通道 Key / 独立 Key」是这次要交付的管理能力。

不选 2。明文落库和回显都会把密钥带进备份、审计和浏览器。

选 3。`cryptography` 51.0.1（Apache-2.0 OR BSD-3-Clause）只在服务端加密。`@heroicons/react` 2.2.0（MIT）只在网页构建期打包用到的 outline 图标，不进 Python 进程。机构标记 `BrandMark` 仍是本地图形。生产环境没有 `K12_CONFIG_KEY` 时进程照常启动，但不接受新的明文 Key。开发环境没有该变量时用进程内临时密钥，并标明 `dev_ephemeral`。接口地址只允许公网 https；开发环境可以填写 `http://127.0.0.1`。测试连接不跟随重定向。

## 后果

- 迁移 V026 建 `ai_slot_configs`。内存适配器 `MemoryAiSlotConfigs`，PostgreSQL 适配器 `PgAiSlotConfigs`。
- 管理员路由是 `GET /api/admin/ai/slots`、`PUT /api/admin/ai/slots/{slot_key}`、`POST /api/admin/ai/slots/{slot_key}/test`。第一句是 `admin_only`。审计不写密钥明文。
- 已有的 `GET /api/ai/status` 和 `POST /api/admin/ai/test-connection` 保留。
- `K12_CONFIG_KEY` 由部署环境提供。仓库里的示例是空值。生成方式见 `docs/ops/ai.md`。
