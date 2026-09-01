# Autoken

Autoken 是一个本地优先的多模型算力调度器。它把合法持有的闲置推理额度分配给高价值任务，并把结果沉淀为可验证、可复用的资产。

当前最小闭环只启用两个任务方向：

- 竞赛：发现、筛选和准备高适配度比赛机会。
- 赚钱：验证工具、自动化服务、数字产品和公开悬赏等可持续收入机会。

## 产品契约

用户提供合法可用的 API 或剩余额度，Autoken 根据仓位、模型能力和任务价值自动分配，在竞赛与赚钱两个方向产出可验收资产。

## 当前边界

项目已经具备真实 API 适配层，但默认不开启。API Key 只从环境变量读取，不写入配置、数据库、日志或成果。报名、发布、交易、付款或协议确认仍必须经过用户确认。项目拒绝批量注册、规避限流、盗用凭据和违反供应商条款的额度来源。

## 快速开始

要求 Python 3.11 或更高版本，不需要安装第三方依赖。

    python -m autoken demo
    python -m autoken worker --cycles 2 --max-assignments 2
    python -m autoken status
    python -m autoken outcomes
    python -m autoken backlog --db state/runtime.db
    python -m autoken providers --providers config/providers.example.json
    python -m unittest discover -s tests -v

demo 会：

1. 初始化本地 SQLite 资源账本。
2. 登记两个模拟算力来源。
3. 写入竞赛和赚钱候选任务。
4. 根据价值、反馈速度、复用性、风险和可用仓位选择任务。
5. 为两个方向各执行一个任务。
6. 验收产物并登记资产。

## 真实价值口径

`completed`、`runs` 和 `verified_assets` 只说明本地任务或准备资产通过验收，**不代表已经参赛、获奖或赚到钱**。真实结果使用单独入口读回：

    python -m autoken outcomes --db state/runtime.db

只有存在本地证据文件时，才能用 `record-outcome` 登记报名、提交、证书、奖金、合同、交付或实际到账。比赛成功以可验证报名/提交、证书或奖金为准；赚钱成功以合同和实际到账为准，报价、提案和潜在预算不计收入。

当前真实状态必须以该命令为准。准备材料继续用于提高后续成功率，但不得冒充最终回报。

## 单一任务池

所有需要干的活都进入同一份可执行队列：

    python -m autoken backlog --db state/runtime.db

输出按 P0 到 P4 排序，并明确 `ready`、`awaiting_approval`、`blocked`、`running`、`completed` 和 `archived`。每项都有方向、阶段、预计额度、依赖、批准要求和成功证据。用户说“有额度”时，Codex 运行 `claim-codex`，只领取当前最高优先级且依赖满足的 `ready` 任务；50/50 只在同一优先级内纠偏。

P0 当前用于打通 FlagOS 官方环境和筛出第一个真实赚钱候选；P1 用于真实报名、提交、赏金领取和付费提案；低优先级准备材料不得抢占真实结果任务。

2026-08-31 本机验收：FlagOS 官方 Gemma CUDA quick test **20 项通过**；完整测试集仍有 3 个 SGLang 依赖收集错误，不能称为全套兼容。环境版本、完整日志、空间限制和复用命令见[环境验收记录](workspaces/competition/competition-flagos-environment/opportunity-brief.md)。

2026-08-31 参赛进展：[第3批Task40 softcap_inplace_logits](workspaces/competition/competition-flagos-first-submission/task40/README.md)已完成首个有效提交：**官方8/8芯片通过，平均加速比1.39×，单题实时第9/11名**。共真实提交2次（v1接口错误、v2通过），[官方成绩及文件凭据](workspaces/competition/competition-flagos-first-submission/task40/official-results.md)已保存。报名1、有效提交1，证书、奖金及到账仍为0；排名不是获奖。下一步优化燧原、昆仑芯和华为。Gemma仅保留为前置研发成果；不要重复报名或将其当成本批赛题。

当前竞赛渠道与实际执行顺序见 `workspaces/competition/repeatable-ai-competition-channels/opportunity-brief.md`；非量化赚钱渠道初版见 `workspaces/income/non-quant-token-channels/opportunity-brief.md`。两份文件是决策材料，不计作报名、提交、证书或收入。

真实运行状态默认保存在 `state/runtime.db`；demo 使用隔离的 `state/demo.db`。成果放在 workspaces 下对应任务方向。它们都归属于明确的语义目录，不散落在项目根目录。

## 持续运行

worker 是可重复调用的模拟执行入口。默认按历史已用额度把竞赛与赚钱维持在 50% / 50%，每个周期最多领取两个任务：

    python -m autoken worker --cycles 1 --max-assignments 2

模拟成果只写入 `workspaces/simulation`，demo 只写入 `workspaces/demo`，不会覆盖 Codex 或真实 Provider 的成果。任务领取使用原子状态更新，进程中断的 running 任务会在下次启动时恢复。失败任务只在下一次启动重试，达到 max_attempts 后停止，避免持续空烧和错误死循环。状态中的 direction_usage 是实际完成用量，用于后续周期纠偏。

Codex 订阅额度不能冒充 API Key 直接交给本地 Python 程序。当前采用**手动余量触发**：用户发现有富余额度时回到本任务，Codex 再运行 Worker、研究队列并写回成果；六小时周期任务保持暂停。具体守则见 docs/codex-worker.md。

手动余量触发使用专门的领取/完成协议，保证同一任务不会被并发重复处理：

    python -m autoken claim-codex --db state/runtime.db
    python -m autoken complete-codex --db state/runtime.db --task-id TASK_ID --artifact ABSOLUTE_ARTIFACT_PATH

## 提供真实算力

完整流程见 docs/provider-onboarding.md。核心入口是：

    python -m autoken plan-live --providers config/providers.local.json --db state/live.db
    python -m autoken run-live --providers config/providers.local.json --db state/live.db --confirm-spend

plan-live 不消耗额度。run-live 只有在配置启用、环境变量存在并显式确认后才会调用真实接口。

## 当前完成度

已经完成：本地资源账本、保留仓位、竞赛/赚钱双任务池、50/50 历史用量纠偏、原子任务领取、中断恢复、有限重试、安全任务过滤、模拟闭环、真实 Provider 配置、OpenAI Responses 与兼容 Chat 接口、用量回写、产物验收和密钥防落盘。

尚未完成：供应商真实剩余额度与刷新时间读取、动态升降仓，以及报名、提交、发布和交易的人工审批界面。当前不做周期唤醒，由用户确认存在余量时手动触发。

## 真实接入顺序

闭环验收后再按以下顺序接入：

1. 用户明确授权并提供的 API。
2. 官方公开的免费试用或赠送额度。
3. 本地模型。
4. 其他来源清楚、条款允许、数据风险可控的模型服务。

每个来源都必须记录来源、有效期、使用条款、数据处理风险、速率限制和撤销方式。
