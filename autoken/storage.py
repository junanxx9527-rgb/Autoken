from __future__ import annotations

import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Iterable

from .domain import Resource, Task


SCHEMA = """
CREATE TABLE IF NOT EXISTS resources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    capability INTEGER NOT NULL,
    remaining_units INTEGER NOT NULL,
    reserve_units INTEGER NOT NULL,
    trust_level TEXT NOT NULL,
    source_type TEXT NOT NULL,
    enabled INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    direction TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    estimated_units INTEGER NOT NULL,
    min_capability INTEGER NOT NULL,
    value_score INTEGER NOT NULL,
    feedback_score INTEGER NOT NULL,
    reuse_score INTEGER NOT NULL,
    risk_score INTEGER NOT NULL,
    external_action_required INTEGER NOT NULL,
    priority INTEGER NOT NULL DEFAULT 3,
    stage TEXT NOT NULL DEFAULT 'preparation',
    success_evidence TEXT NOT NULL DEFAULT '',
    depends_on TEXT NOT NULL DEFAULT '',
    blocked_reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    last_error TEXT NOT NULL DEFAULT '',
    claimed_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    status TEXT NOT NULL,
    units_used INTEGER NOT NULL,
    artifact_path TEXT NOT NULL,
    evaluation_score REAL NOT NULL,
    notes TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    run_id INTEGER NOT NULL,
    direction TEXT NOT NULL,
    title TEXT NOT NULL,
    path TEXT NOT NULL,
    verified INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS value_outcomes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    direction TEXT NOT NULL,
    outcome_type TEXT NOT NULL,
    title TEXT NOT NULL,
    amount TEXT NOT NULL DEFAULT '0',
    currency TEXT NOT NULL DEFAULT '',
    proof_path TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    verified INTEGER NOT NULL,
    occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class Store:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.db_path)
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(SCHEMA)
        self._migrate_tasks()
        self.connection.commit()

    def _migrate_tasks(self) -> None:
        columns = {
            row["name"]
            for row in self.connection.execute("PRAGMA table_info(tasks)").fetchall()
        }
        migrations = {
            "attempts": "INTEGER NOT NULL DEFAULT 0",
            "max_attempts": "INTEGER NOT NULL DEFAULT 3",
            "last_error": "TEXT NOT NULL DEFAULT ''",
            "claimed_at": "TEXT NOT NULL DEFAULT ''",
            "priority": "INTEGER NOT NULL DEFAULT 3",
            "stage": "TEXT NOT NULL DEFAULT 'preparation'",
            "success_evidence": "TEXT NOT NULL DEFAULT ''",
            "depends_on": "TEXT NOT NULL DEFAULT ''",
            "blocked_reason": "TEXT NOT NULL DEFAULT ''",
        }
        for name, definition in migrations.items():
            if name not in columns:
                self.connection.execute(
                    f"ALTER TABLE tasks ADD COLUMN {name} {definition}"
                )

    def close(self) -> None:
        self.connection.close()

    def reset_demo_fixture(
        self, resource_ids: tuple[str, ...], task_ids: tuple[str, ...]
    ) -> None:
        """Reset only known mock records so demo never erases real user data."""
        if not resource_ids or not task_ids:
            return
        resource_marks = ",".join("?" for _ in resource_ids)
        task_marks = ",".join("?" for _ in task_ids)
        self.connection.execute(
            f"DELETE FROM assets WHERE task_id IN ({task_marks})", task_ids
        )
        self.connection.execute(
            f"DELETE FROM runs WHERE task_id IN ({task_marks})", task_ids
        )
        self.connection.execute(
            f"DELETE FROM tasks WHERE id IN ({task_marks})", task_ids
        )
        self.connection.execute(
            f"DELETE FROM resources WHERE id IN ({resource_marks})", resource_ids
        )
        self.connection.commit()

    def upsert_resources(self, resources: Iterable[Resource]) -> None:
        self.connection.executemany(
            """
            INSERT INTO resources VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name,
                provider=excluded.provider,
                model=excluded.model,
                capability=excluded.capability,
                reserve_units=excluded.reserve_units,
                trust_level=excluded.trust_level,
                source_type=excluded.source_type,
                enabled=excluded.enabled
            """,
            [
                (
                    resource.id,
                    resource.name,
                    resource.provider,
                    resource.model,
                    resource.capability,
                    resource.remaining_units,
                    resource.reserve_units,
                    resource.trust_level,
                    resource.source_type,
                    int(resource.enabled),
                )
                for resource in resources
            ],
        )
        self.connection.commit()

    def upsert_tasks(self, tasks: Iterable[Task]) -> None:
        self.connection.executemany(
            """
            INSERT INTO tasks (
                id, direction, title, summary, estimated_units, min_capability,
                value_score, feedback_score, reuse_score, risk_score,
                external_action_required, priority, stage, success_evidence,
                depends_on, blocked_reason, status, attempts, max_attempts, last_error
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title=excluded.title,
                summary=excluded.summary,
                estimated_units=excluded.estimated_units,
                min_capability=excluded.min_capability,
                value_score=excluded.value_score,
                feedback_score=excluded.feedback_score,
                reuse_score=excluded.reuse_score,
                risk_score=excluded.risk_score,
                external_action_required=excluded.external_action_required,
                priority=excluded.priority,
                stage=excluded.stage,
                success_evidence=excluded.success_evidence,
                depends_on=excluded.depends_on,
                blocked_reason=excluded.blocked_reason,
                max_attempts=excluded.max_attempts
            """,
            [
                (
                    task.id,
                    task.direction,
                    task.title,
                    task.summary,
                    task.estimated_units,
                    task.min_capability,
                    task.value_score,
                    task.feedback_score,
                    task.reuse_score,
                    task.risk_score,
                    int(task.external_action_required),
                    task.priority,
                    task.stage,
                    task.success_evidence,
                    task.depends_on,
                    task.blocked_reason,
                    task.status,
                    task.attempts,
                    task.max_attempts,
                    task.last_error,
                )
                for task in tasks
            ],
        )
        self.connection.commit()

    def resources(self) -> list[Resource]:
        rows = self.connection.execute(
            "SELECT * FROM resources WHERE enabled = 1 ORDER BY capability, remaining_units"
        ).fetchall()
        return [
            Resource(
                id=row["id"],
                name=row["name"],
                provider=row["provider"],
                model=row["model"],
                capability=row["capability"],
                remaining_units=row["remaining_units"],
                reserve_units=row["reserve_units"],
                trust_level=row["trust_level"],
                source_type=row["source_type"],
                enabled=bool(row["enabled"]),
            )
            for row in rows
        ]

    def candidate_tasks(self) -> list[Task]:
        rows = self.connection.execute(
            "SELECT * FROM tasks WHERE status = 'candidate' ORDER BY direction, title"
        ).fetchall()
        completed = {
            row["id"]
            for row in self.connection.execute(
                "SELECT id FROM tasks WHERE status = 'completed'"
            ).fetchall()
        }
        candidates = [self._task_from_row(row) for row in rows]
        return [
            task
            for task in candidates
            if not task.blocked_reason
            and all(
                dependency in completed
                for dependency in self._dependency_ids(task.depends_on)
            )
        ]

    @staticmethod
    def _dependency_ids(depends_on: str) -> tuple[str, ...]:
        return tuple(
            item.strip() for item in depends_on.split(",") if item.strip()
        )

    @staticmethod
    def _task_from_row(row: sqlite3.Row) -> Task:
        return Task(
            id=row["id"],
            direction=row["direction"],
            title=row["title"],
            summary=row["summary"],
            estimated_units=row["estimated_units"],
            min_capability=row["min_capability"],
            value_score=row["value_score"],
            feedback_score=row["feedback_score"],
            reuse_score=row["reuse_score"],
            risk_score=row["risk_score"],
            external_action_required=bool(row["external_action_required"]),
            priority=row["priority"],
            stage=row["stage"],
            success_evidence=row["success_evidence"],
            depends_on=row["depends_on"],
            blocked_reason=row["blocked_reason"],
            status=row["status"],
            attempts=row["attempts"],
            max_attempts=row["max_attempts"],
            last_error=row["last_error"],
        )

    def retire_tasks(self, task_ids: Iterable[str]) -> None:
        ids = tuple(task_ids)
        if not ids:
            return
        marks = ",".join("?" for _ in ids)
        self.connection.execute(
            f"UPDATE tasks SET status = 'archived', claimed_at = '' "
            f"WHERE id IN ({marks}) AND status = 'candidate'",
            ids,
        )
        self.connection.commit()

    def backlog(self) -> dict[str, object]:
        rows = self.connection.execute("SELECT * FROM tasks").fetchall()
        completed = {row["id"] for row in rows if row["status"] == "completed"}
        items: list[dict[str, object]] = []
        for row in rows:
            task = self._task_from_row(row)
            dependencies = self._dependency_ids(task.depends_on)
            missing_dependencies = [
                dependency for dependency in dependencies if dependency not in completed
            ]
            if task.status != "candidate":
                queue_state = task.status
            elif task.blocked_reason:
                queue_state = "blocked"
            elif missing_dependencies:
                queue_state = "blocked"
            elif task.external_action_required:
                queue_state = "awaiting_approval"
            else:
                queue_state = "ready"
            items.append(
                {
                    "id": task.id,
                    "priority": f"P{task.priority}",
                    "direction": task.direction,
                    "stage": task.stage,
                    "title": task.title,
                    "queue_state": queue_state,
                    "estimated_units": task.estimated_units,
                    "success_evidence": task.success_evidence,
                    "approval_required": task.external_action_required,
                    "depends_on": list(dependencies),
                    "missing_dependencies": missing_dependencies,
                    "blocked_reason": task.blocked_reason,
                }
            )
        state_order = {
            "ready": 0,
            "awaiting_approval": 1,
            "running": 2,
            "blocked": 3,
            "retryable": 4,
            "failed": 5,
            "completed": 6,
            "rejected": 7,
            "archived": 8,
        }
        items.sort(
            key=lambda item: (
                int(str(item["priority"])[1:]),
                state_order.get(str(item["queue_state"]), 99),
                str(item["direction"]),
                str(item["title"]),
            )
        )
        counts: dict[str, int] = {}
        for item in items:
            state = str(item["queue_state"])
            counts[state] = counts.get(state, 0) + 1
        next_ready = next(
            (item for item in items if item["queue_state"] == "ready"), None
        )
        return {"summary": counts, "next_ready": next_ready, "items": items}

    def task(self, task_id: str) -> Task | None:
        row = self.connection.execute(
            "SELECT * FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        return self._task_from_row(row) if row is not None else None

    def mark_running(self, task_id: str) -> bool:
        cursor = self.connection.execute(
            """
            UPDATE tasks
            SET status = 'running', attempts = attempts + 1, last_error = ''
                , claimed_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status = 'candidate'
            """,
            (task_id,),
        )
        self.connection.commit()
        return cursor.rowcount == 1

    def mark_finished(self, task_id: str, status: str) -> None:
        self.connection.execute(
            "UPDATE tasks SET status = ?, claimed_at = '' WHERE id = ?",
            (status, task_id),
        )
        self.connection.commit()

    def mark_retryable(self, task_id: str, error_type: str) -> str:
        row = self.connection.execute(
            "SELECT attempts, max_attempts FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"Unknown task: {task_id}")
        status = "retryable" if row["attempts"] < row["max_attempts"] else "failed"
        self.connection.execute(
            "UPDATE tasks SET status = ?, last_error = ?, claimed_at = '' WHERE id = ?",
            (status, error_type[:120], task_id),
        )
        self.connection.commit()
        return status

    def recover_tasks(self) -> int:
        """Recover interrupted and retryable tasks once per worker invocation."""
        cursor = self.connection.execute(
            """
            UPDATE tasks
            SET status = CASE
                    WHEN attempts < max_attempts THEN 'candidate'
                    ELSE 'failed'
                END,
                last_error = CASE
                    WHEN status = 'running' THEN 'InterruptedRun'
                    ELSE last_error
                END
            WHERE status = 'retryable'
               OR (
                    status = 'running'
                    AND claimed_at <= datetime('now', '-2 hours')
               )
            """
        )
        self.connection.commit()
        return cursor.rowcount

    def direction_usage(self) -> dict[str, int]:
        rows = self.connection.execute(
            """
            SELECT tasks.direction, COALESCE(SUM(runs.units_used), 0) AS units
            FROM runs
            JOIN tasks ON tasks.id = runs.task_id
            WHERE runs.status IN ('completed', 'rejected')
            GROUP BY tasks.direction
            """
        ).fetchall()
        return {row["direction"]: int(row["units"]) for row in rows}

    def consume(self, resource_id: str, units: int) -> None:
        self.connection.execute(
            """
            UPDATE resources
            SET remaining_units = MAX(0, remaining_units - ?)
            WHERE id = ?
            """,
            (units, resource_id),
        )
        self.connection.commit()

    def record_run(
        self,
        task: Task,
        resource: Resource,
        status: str,
        units_used: int,
        artifact_path: str,
        evaluation_score: float,
        notes: str,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO runs (
                task_id, resource_id, status, units_used, artifact_path,
                evaluation_score, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task.id,
                resource.id,
                status,
                units_used,
                artifact_path,
                evaluation_score,
                notes,
            ),
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def record_asset(
        self, task: Task, run_id: int, artifact_path: str, verified: bool
    ) -> None:
        self.connection.execute(
            """
            INSERT INTO assets (
                task_id, run_id, direction, title, path, verified
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                task.id,
                run_id,
                task.direction,
                task.title,
                artifact_path,
                int(verified),
            ),
        )
        self.connection.commit()

    def record_value_outcome(
        self,
        direction: str,
        outcome_type: str,
        title: str,
        proof_path: str,
        amount: Decimal = Decimal("0"),
        currency: str = "",
        notes: str = "",
        verified: bool = True,
    ) -> int:
        allowed = {
            "competition": {"registration", "submission", "certificate", "prize"},
            "income": {"contract", "delivery", "revenue"},
        }
        if outcome_type not in allowed.get(direction, set()):
            raise ValueError(f"Unsupported outcome: {direction}/{outcome_type}")
        if amount < 0:
            raise ValueError("Outcome amount cannot be negative.")
        if outcome_type in {"prize", "revenue"} and (amount <= 0 or not currency):
            raise ValueError("Monetary outcomes require a positive amount and currency.")
        cursor = self.connection.execute(
            """
            INSERT INTO value_outcomes (
                direction, outcome_type, title, amount, currency,
                proof_path, notes, verified
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                direction,
                outcome_type,
                title,
                format(amount, "f"),
                currency.upper(),
                proof_path,
                notes,
                int(verified),
            ),
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def value_outcomes(self) -> dict[str, object]:
        rows = self.connection.execute(
            """
            SELECT direction, outcome_type, amount, currency, proof_path, title
            FROM value_outcomes
            WHERE verified = 1
            ORDER BY id
            """
        ).fetchall()
        counts: dict[tuple[str, str], int] = {}
        totals: dict[tuple[str, str], Decimal] = {}
        proofs: dict[str, list[str]] = {"competition": [], "income": []}
        for row in rows:
            key = (row["direction"], row["outcome_type"])
            counts[key] = counts.get(key, 0) + 1
            if row["outcome_type"] in {"prize", "revenue"}:
                money_key = (row["direction"], row["currency"])
                totals[money_key] = totals.get(money_key, Decimal("0")) + Decimal(
                    row["amount"]
                )
            proofs[row["direction"]].append(row["proof_path"])

        competition = {
            "actual_started": counts.get(("competition", "registration"), 0) > 0,
            "registrations": counts.get(("competition", "registration"), 0),
            "submissions": counts.get(("competition", "submission"), 0),
            "certificates": counts.get(("competition", "certificate"), 0),
            "prizes_received": {
                currency: format(amount, "f")
                for (direction, currency), amount in totals.items()
                if direction == "competition"
            },
            "proof_paths": proofs["competition"],
        }
        income = {
            "actual_started": counts.get(("income", "contract"), 0) > 0,
            "contracts": counts.get(("income", "contract"), 0),
            "deliveries": counts.get(("income", "delivery"), 0),
            "revenue_received": {
                currency: format(amount, "f")
                for (direction, currency), amount in totals.items()
                if direction == "income"
            },
            "proof_paths": proofs["income"],
        }
        return {"competition": competition, "income": income}

    def summary(self) -> dict[str, object]:
        resources = [
            dict(row)
            for row in self.connection.execute(
                """
                SELECT id, provider, model, remaining_units, reserve_units
                FROM resources ORDER BY id
                """
            ).fetchall()
        ]
        task_counts = {
            row["status"]: row["count"]
            for row in self.connection.execute(
                "SELECT status, COUNT(*) AS count FROM tasks GROUP BY status"
            ).fetchall()
        }
        run_count = self.connection.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
        asset_count = self.connection.execute(
            "SELECT COUNT(*) FROM assets WHERE verified = 1"
        ).fetchone()[0]
        return {
            "resources": resources,
            "tasks": task_counts,
            "direction_usage": self.direction_usage(),
            "runs": run_count,
            "verified_assets": asset_count,
            "verified_preparation_assets": asset_count,
            "value_outcomes": self.value_outcomes(),
            "backlog": self.backlog()["summary"],
        }
