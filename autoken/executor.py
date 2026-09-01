from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .domain import ExecutionResult, Resource, Task


class MockExecutor:
    """A deterministic stand-in for a real provider adapter."""

    def execute(
        self, task: Task, resource: Resource, workspace_root: Path
    ) -> ExecutionResult:
        task_dir = workspace_root / task.direction / task.id
        task_dir.mkdir(parents=True, exist_ok=True)
        artifact = task_dir / "opportunity-brief.md"
        created_at = datetime.now(timezone.utc).isoformat()

        if task.direction == "competition":
            body = self._competition_brief(task, resource, created_at)
        elif task.direction == "income":
            body = self._income_brief(task, resource, created_at)
        else:
            raise ValueError(f"Unsupported direction: {task.direction}")

        artifact.write_text(body, encoding="utf-8")
        return ExecutionResult(
            artifact_path=str(artifact),
            units_used=task.estimated_units,
            summary=f"Created verified candidate brief for {task.direction}.",
        )

    @staticmethod
    def _competition_brief(
        task: Task, resource: Resource, created_at: str
    ) -> str:
        return f"""# 竞赛机会最小验证简报

## 任务

{task.title}

## 价值假设

优先选择反馈周期短、允许形成公开作品、与人工智能和软件项目能力相关的比赛。比赛价值由奖项、作品复用、真实评审和后续项目潜力共同衡量。

## 快速反馈

在正式报名之前，先对候选比赛形成资格、截止日期、AI 使用规则、提交物、奖项价值和预计工作量六项检查。只有规则来源完整且综合评分达标的候选才进入准备阶段。

## 停止条件

- 资格无法确认。
- 规则禁止所计划的 AI 使用方式。
- 截止日期不足以完成可验证作品。
- 只能形成一次性材料，无法留下代码、数据或作品。

## 下一步

接入公开赛事来源后，抓取三个候选并生成对照表；任何报名和提交动作继续保持人工审批。

## 执行记录

- 资源：{resource.name}
- 模型：{resource.model}
- 生成时间：{created_at}
- 外部动作：无
"""

    @staticmethod
    def _income_brief(
        task: Task, resource: Resource, created_at: str
    ) -> str:
        return f"""# 赚钱机会最小验证简报

## 任务

{task.title}

## 价值假设

优先寻找能够在七天内获得需求反馈的小工具、自动化服务、数字产品或公开悬赏。收入不是由生成数量衡量，而由真实需求信号、首次付费可能性和资产复用性衡量。

## 快速反馈

每个候选必须描述具体用户、具体痛点、现有替代方案、可交付的最小产品和一个无需先投入大量开发的验证动作。

## 停止条件

- 只能依赖刷量、误导、垃圾信息或违反平台条款获利。
- 无法找到明确用户或付费场景。
- 验证成本高于潜在收益。
- 需要在未经确认时发布、收款或使用个人身份。

## 下一步

接入公开需求来源后，收集十个痛点并进行去重评分，选择一个制作可运行原型；发布和收款继续保持人工审批。

## 执行记录

- 资源：{resource.name}
- 模型：{resource.model}
- 生成时间：{created_at}
- 外部动作：无
"""

