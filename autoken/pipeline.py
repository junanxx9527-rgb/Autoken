from __future__ import annotations

from pathlib import Path

from .domain import Resource
from .evaluator import ArtifactEvaluator
from .providers import ExecutorRouter
from .scheduler import Assignment, PortfolioScheduler
from .storage import Store


class Pipeline:
    def __init__(
        self,
        store: Store,
        workspace_root: Path,
        executor_router: ExecutorRouter | None = None,
    ):
        self.store = store
        self.workspace_root = workspace_root
        self.scheduler = PortfolioScheduler()
        self.executor_router = executor_router or ExecutorRouter()
        self.evaluator = ArtifactEvaluator()

    def run_cycle(
        self,
        directions: tuple[str, ...] = ("competition", "income"),
        resources: list[Resource] | None = None,
        target_shares: dict[str, float] | None = None,
        max_assignments: int = 2,
    ) -> list[dict[str, object]]:
        available_resources = resources if resources is not None else self.store.resources()
        assignments = self.scheduler.assign(
            self.store.candidate_tasks(),
            available_resources,
            directions,
            direction_usage=self.store.direction_usage(),
            target_shares=target_shares,
            max_assignments=max_assignments,
        )
        outcomes: list[dict[str, object]] = []
        for assignment in assignments:
            outcome = self._run_assignment(assignment)
            if outcome is not None:
                outcomes.append(outcome)
        return outcomes

    def _run_assignment(self, assignment: Assignment) -> dict[str, object] | None:
        task = assignment.task
        resource = assignment.resource
        if not self.store.mark_running(task.id):
            return None

        try:
            executor = self.executor_router.resolve(resource)
            execution = executor.execute(task, resource, self.workspace_root)
            evaluation = self.evaluator.evaluate(execution.artifact_path)
            status = "completed" if evaluation.passed else "rejected"
            self.store.consume(resource.id, execution.units_used)
            run_id = self.store.record_run(
                task=task,
                resource=resource,
                status=status,
                units_used=execution.units_used,
                artifact_path=execution.artifact_path,
                evaluation_score=evaluation.score,
                notes=evaluation.notes,
            )
            self.store.record_asset(
                task=task,
                run_id=run_id,
                artifact_path=execution.artifact_path,
                verified=evaluation.passed,
            )
            self.store.mark_finished(task.id, status)
            return {
                "task": task.title,
                "direction": task.direction,
                "resource": resource.name,
                "status": status,
                "units_used": execution.units_used,
                "evaluation_score": evaluation.score,
                "artifact": execution.artifact_path,
            }
        except Exception as exc:
            error_type = type(exc).__name__
            queue_status = self.store.mark_retryable(task.id, error_type)
            self.store.record_run(
                task=task,
                resource=resource,
                status="failed",
                units_used=0,
                artifact_path="",
                evaluation_score=0.0,
                notes=error_type,
            )
            return {
                "task": task.title,
                "direction": task.direction,
                "resource": resource.name,
                "status": "failed",
                "queue_status": queue_status,
                "units_used": 0,
                "evaluation_score": 0.0,
                "artifact": "",
            }
