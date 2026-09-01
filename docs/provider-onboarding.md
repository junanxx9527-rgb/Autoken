# Provider 接入

Autoken 不接受把 API Key 写入配置文件、源码、数据库、日志或任务成果。配置文件只保存环境变量名。

## 准备本地配置

复制 config/providers.example.json 为 config/providers.local.json，修改模型、额度、保留仓位、数据政策和 enabled。不要增加 api_key、token 或 secret 字段，解析器会拒绝明文密钥。

## 在当前 PowerShell 会话提供密钥

    $env:AUTOKEN_OPENAI_API_KEY = "your-key"

关闭终端后该进程环境失效。若以后需要长期运行，应使用操作系统密钥库或专用 Secret Manager 注入环境变量，而不是把密钥写入仓库。

## 验证配置与仓位

    python -m autoken providers --providers config/providers.local.json
    python -m autoken plan-live --providers config/providers.local.json --db state/live.db

providers 只报告环境变量是否存在，不会打印密钥。plan-live 只形成调度计划，不调用模型。

## 显式消耗真实额度

    python -m autoken run-live --providers config/providers.local.json --db state/live.db --confirm-spend

run-live 是唯一会调用真实 Provider 的当前入口。执行前必须显式提供 confirm-spend。报名、提交、发布、付款、收款和接受协议仍不在该入口授权范围内。

## 数据分级

- high：可处理用户明确允许发送的材料。
- medium：仅处理普通项目材料。
- low 或匿名来源：只处理公开、非敏感、可独立验证的任务。

Provider 的赠送或免费额度必须有合法来源和明确条款。无法确认来源、用途或数据处理方式时保持 disabled。

