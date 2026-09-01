from __future__ import annotations

import argparse
import json
import os
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .domain import Resource
from .evaluator import ArtifactEvaluator
from .pipeline import Pipeline
from .provider_config import ProviderConfig, ProviderConfigError, load_provider_configs
from .providers import ExecutorRouter, ProviderError
from .scheduler import PortfolioScheduler
from .seed import RETIRED_TASK_IDS, resources, tasks
from .storage import Store


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = PROJECT_ROOT / "state" / "runtime.db"
DEMO_DB = PROJECT_ROOT / "state" / "demo.db"
DEFAULT_WORKSPACES = PROJECT_ROOT / "workspaces"
DEMO_WORKSPACES = DEFAULT_WORKSPACES / "demo"
SIMULATION_WORKSPACES = DEFAULT_WORKSPACES / "simulation"
DEFAULT_PROVIDER_CONFIG = PROJECT_ROOT / "config" / "providers.local.json"
TARGET_SHARES = {"competition": 0.5, "income": 0.5}


def codex_heartbeat_resource() -> Resource:
    return Resource(
        id="codex-heartbeat",
        name="Codex 手动余量",
        provider="codex-thread",
        model="current-thread-model",
        capability=5,
        remaining_units=1_000_000,
        reserve_units=0,
        trust_level="high",
        source_type="codex-subscription-manual",
        enabled=False,
    )


def initialize(store: Store) -> None:
    store.upsert_resources(resources())
    initialize_tasks(store)


def initialize_tasks(store: Store) -> None:
    store.upsert_tasks(tasks())
    store.retire_tasks(RETIRED_TASK_IDS)


def run_demo(
    store: Store,
    emit: bool = True,
    workspace_root: Path = DEMO_WORKSPACES,
) -> int:
    demo_resources = resources()
    demo_tasks = tasks()
    store.reset_demo_fixture(
        tuple(item.id for item in demo_resources),
        tuple(item.id for item in demo_tasks),
    )
    store.upsert_resources(demo_resources)
    store.upsert_tasks(demo_tasks)
    pipeline = Pipeline(store, workspace_root)
    outcomes = pipeline.run_cycle(target_shares=TARGET_SHARES)
    if emit:
        print(
            json.dumps(
                {"outcomes": outcomes, "summary": store.summary()},
                ensure_ascii=False,
                indent=2,
            )
        )
    if len(outcomes) != 2 or any(item["status"] != "completed" for item in outcomes):
        return 1
    return 0


def run_worker(
    store: Store,
    cycles: int,
    max_assignments: int,
    target_shares: dict[str, float],
) -> int:
    initialize(store)
    recovered = store.recover_tasks()
    pipeline = Pipeline(store, SIMULATION_WORKSPACES)
    cycle_reports: list[dict[str, object]] = []
    for index in range(cycles):
        outcomes = pipeline.run_cycle(
            target_shares=target_shares,
            max_assignments=max_assignments,
        )
        cycle_reports.append({"cycle": index + 1, "outcomes": outcomes})
        if not outcomes or any(item["status"] == "failed" for item in outcomes):
            break
    print(
        json.dumps(
            {
                "recovered_tasks": recovered,
                "target_shares": target_shares,
                "cycles": cycle_reports,
                "summary": store.summary(),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    outcomes = [
        outcome
        for cycle in cycle_reports
        for outcome in cycle["outcomes"]
    ]
    return 1 if any(item["status"] == "failed" for item in outcomes) else 0


def claim_codex_task(store: Store, target_shares: dict[str, float]) -> int:
    initialize_tasks(store)
    store.upsert_resources([codex_heartbeat_resource()])
    recovered = store.recover_tasks()
    assignment = PortfolioScheduler().assign(
        store.candidate_tasks(),
        [codex_heartbeat_resource()],
        ("competition", "income"),
        direction_usage=store.direction_usage(),
        target_shares=target_shares,
        max_assignments=1,
    )
    if not assignment:
        print(json.dumps({"recovered_tasks": recovered, "task": None}, ensure_ascii=False, indent=2))
        return 0
    task = assignment[0].task
    if not store.mark_running(task.id):
        print("Task was claimed by another worker.", file=sys.stderr)
        return 1
    artifact = DEFAULT_WORKSPACES / task.direction / task.id / "opportunity-brief.md"
    print(
        json.dumps(
            {
                "recovered_tasks": recovered,
                "task": {
                    "id": task.id,
                    "direction": task.direction,
                    "title": task.title,
                    "summary": task.summary,
                    "estimated_units": task.estimated_units,
                    "priority": f"P{task.priority}",
                    "stage": task.stage,
                    "success_evidence": task.success_evidence,
                    "artifact": str(artifact),
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def complete_codex_task(store: Store, task_id: str, artifact_path: Path) -> int:
    task = store.task(task_id)
    if task is None:
        print(f"Unknown task: {task_id}", file=sys.stderr)
        return 2
    if task.status != "running":
        print(f"Task is not running: {task_id} ({task.status})", file=sys.stderr)
        return 2
    resolved_artifact = artifact_path.resolve()
    try:
        resolved_artifact.relative_to(DEFAULT_WORKSPACES.resolve())
    except ValueError:
        print("Artifact must be inside the project workspaces directory.", file=sys.stderr)
        return 2
    evaluation = ArtifactEvaluator().evaluate(str(resolved_artifact))
    status = "completed" if evaluation.passed else "rejected"
    resource = codex_heartbeat_resource()
    run_id = store.record_run(
        task=task,
        resource=resource,
        status=status,
        units_used=task.estimated_units,
        artifact_path=str(resolved_artifact),
        evaluation_score=evaluation.score,
        notes=evaluation.notes,
    )
    store.record_asset(
        task=task,
        run_id=run_id,
        artifact_path=str(resolved_artifact),
        verified=evaluation.passed,
    )
    store.consume(resource.id, task.estimated_units)
    store.mark_finished(task.id, status)
    print(
        json.dumps(
            {
                "task_id": task.id,
                "status": status,
                "evaluation_score": evaluation.score,
                "artifact": str(resolved_artifact),
                "direction_usage": store.direction_usage(),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if evaluation.passed else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="autoken",
        description="Allocate surplus inference capacity to verified value-producing tasks.",
    )
    parser.add_argument(
        "command",
        choices=(
            "init",
            "demo",
            "run",
            "worker",
            "claim-codex",
            "complete-codex",
            "status",
            "providers",
            "plan-live",
            "run-live",
            "outcomes",
            "record-outcome",
            "backlog",
        ),
        help="Command to execute.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="SQLite state path. Defaults to runtime.db; demo uses demo.db.",
    )
    parser.add_argument(
        "--providers",
        type=Path,
        default=DEFAULT_PROVIDER_CONFIG,
        help="Provider configuration path.",
    )
    parser.add_argument(
        "--confirm-spend",
        action="store_true",
        help="Required for run-live because it may consume real provider quota.",
    )
    parser.add_argument(
        "--cycles",
        type=int,
        default=1,
        help="Maximum worker cycles for this invocation.",
    )
    parser.add_argument(
        "--max-assignments",
        type=int,
        default=2,
        help="Maximum tasks claimed per cycle.",
    )
    parser.add_argument(
        "--competition-share",
        type=float,
        default=0.5,
        help="Target competition share before normalization.",
    )
    parser.add_argument(
        "--income-share",
        type=float,
        default=0.5,
        help="Target income share before normalization.",
    )
    parser.add_argument("--task-id", help="Task id for complete-codex.")
    parser.add_argument(
        "--artifact",
        type=Path,
        help="Artifact path for complete-codex.",
    )
    parser.add_argument(
        "--direction",
        choices=("competition", "income"),
        help="Direction for record-outcome.",
    )
    parser.add_argument(
        "--outcome-type",
        choices=(
            "registration",
            "submission",
            "certificate",
            "prize",
            "contract",
            "delivery",
            "revenue",
        ),
        help="Verified real-world result type for record-outcome.",
    )
    parser.add_argument("--title", help="Human-readable outcome title.")
    parser.add_argument(
        "--proof",
        type=Path,
        help="Existing proof file inside workspaces.",
    )
    parser.add_argument("--amount", default="0", help="Received amount, if monetary.")
    parser.add_argument("--currency", default="", help="Currency code, for example CNY or USD.")
    parser.add_argument("--notes", default="", help="Optional local outcome notes.")
    return parser


def record_outcome(store: Store, args: argparse.Namespace) -> int:
    if not args.direction or not args.outcome_type or not args.title or args.proof is None:
        print(
            "record-outcome requires --direction, --outcome-type, --title and --proof.",
            file=sys.stderr,
        )
        return 2
    proof = args.proof.resolve()
    try:
        proof.relative_to(DEFAULT_WORKSPACES.resolve())
    except ValueError:
        print("Outcome proof must be inside the project workspaces directory.", file=sys.stderr)
        return 2
    if not proof.is_file():
        print("Outcome proof file does not exist.", file=sys.stderr)
        return 2
    try:
        amount = Decimal(args.amount)
    except InvalidOperation:
        print("Outcome amount must be a decimal number.", file=sys.stderr)
        return 2
    try:
        outcome_id = store.record_value_outcome(
            direction=args.direction,
            outcome_type=args.outcome_type,
            title=args.title,
            proof_path=str(proof),
            amount=amount,
            currency=args.currency,
            notes=args.notes,
        )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(
        json.dumps(
            {"recorded_id": outcome_id, "value_outcomes": store.value_outcomes()},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def provider_report(configs: list[ProviderConfig]) -> list[dict[str, object]]:
    report: list[dict[str, object]] = []
    for config in configs:
        report.append(
            {
                "id": config.id,
                "name": config.name,
                "adapter": config.adapter,
                "model": config.model,
                "enabled": config.enabled,
                "api_key_env": config.api_key_env,
                "credential_present": bool(os.environ.get(config.api_key_env)),
                "remaining_units": config.remaining_units,
                "reserve_units": config.reserve_units,
                "data_policy": config.data_policy,
            }
        )
    return report


def load_live_context(store: Store, provider_path: Path):
    configs = load_provider_configs(provider_path)
    enabled = [config for config in configs if config.enabled]
    initialize_tasks(store)
    store.upsert_resources(config.to_resource() for config in enabled)
    return configs, enabled


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    if args.cycles < 1 or args.max_assignments < 1:
        print("--cycles and --max-assignments must be positive.", file=sys.stderr)
        return 2
    if args.competition_share <= 0 or args.income_share <= 0:
        print("Direction shares must be positive.", file=sys.stderr)
        return 2
    share_total = args.competition_share + args.income_share
    target_shares = {
        "competition": args.competition_share / share_total,
        "income": args.income_share / share_total,
    }
    db_path = args.db or (DEMO_DB if args.command == "demo" else DEFAULT_DB)
    store = Store(db_path)
    try:
        if args.command == "init":
            initialize(store)
            print(json.dumps(store.summary(), ensure_ascii=False, indent=2))
            return 0
        if args.command == "demo":
            return run_demo(store)
        if args.command == "run":
            initialize(store)
            store.recover_tasks()
            outcomes = Pipeline(store, SIMULATION_WORKSPACES).run_cycle(
                target_shares=target_shares,
                max_assignments=args.max_assignments,
            )
            print(json.dumps(outcomes, ensure_ascii=False, indent=2))
            return 1 if any(item["status"] == "failed" for item in outcomes) else 0
        if args.command == "worker":
            return run_worker(
                store,
                args.cycles,
                args.max_assignments,
                target_shares,
            )
        if args.command == "claim-codex":
            return claim_codex_task(store, target_shares)
        if args.command == "complete-codex":
            if not args.task_id or args.artifact is None:
                print(
                    "complete-codex requires --task-id and --artifact.",
                    file=sys.stderr,
                )
                return 2
            return complete_codex_task(store, args.task_id, args.artifact)
        if args.command == "status":
            print(json.dumps(store.summary(), ensure_ascii=False, indent=2))
            return 0
        if args.command == "backlog":
            initialize_tasks(store)
            print(json.dumps(store.backlog(), ensure_ascii=False, indent=2))
            return 0
        if args.command == "outcomes":
            print(
                json.dumps(
                    {
                        "preparation_assets": store.summary()["verified_preparation_assets"],
                        "real_results": store.value_outcomes(),
                        "rule": "Preparation assets are not certificates, prizes, contracts, or received revenue.",
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        if args.command == "record-outcome":
            return record_outcome(store, args)
        if args.command == "providers":
            configs = load_provider_configs(args.providers)
            print(json.dumps(provider_report(configs), ensure_ascii=False, indent=2))
            return 0
        if args.command in {"plan-live", "run-live"}:
            configs, enabled = load_live_context(store, args.providers)
            if not enabled:
                print("No enabled providers were found.", file=sys.stderr)
                return 2
            missing = [
                config.api_key_env
                for config in enabled
                if not os.environ.get(config.api_key_env)
            ]
            if args.command == "run-live":
                store.recover_tasks()
            live_resources = [config.to_resource() for config in enabled]
            live_pipeline = Pipeline(
                store,
                DEFAULT_WORKSPACES,
                ExecutorRouter(configs=configs),
            )
            assignments = live_pipeline.scheduler.assign(
                store.candidate_tasks(),
                live_resources,
                ("competition", "income"),
                direction_usage=store.direction_usage(),
                target_shares=target_shares,
                max_assignments=args.max_assignments,
            )
            plan = [
                {
                    "task": item.task.title,
                    "direction": item.task.direction,
                    "resource": item.resource.name,
                    "estimated_units": item.task.estimated_units,
                }
                for item in assignments
            ]
            if args.command == "plan-live":
                print(
                    json.dumps(
                        {
                            "plan": plan,
                            "missing_credentials": sorted(set(missing)),
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                )
                return 0
            if not args.confirm_spend:
                print(
                    "Refusing live execution without --confirm-spend. "
                    "Run plan-live first.",
                    file=sys.stderr,
                )
                return 2
            if missing:
                print(
                    "Missing credential environment variables: "
                    + ", ".join(sorted(set(missing))),
                    file=sys.stderr,
                )
                return 2
            outcomes = live_pipeline.run_cycle(
                resources=live_resources,
                target_shares=target_shares,
                max_assignments=args.max_assignments,
            )
            print(json.dumps(outcomes, ensure_ascii=False, indent=2))
            return (
                0
                if outcomes and all(item["status"] != "failed" for item in outcomes)
                else 1
            )
        return 2
    except (ProviderConfigError, ProviderError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    finally:
        store.close()
