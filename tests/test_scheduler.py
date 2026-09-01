import unittest
from dataclasses import replace

from autoken.scheduler import PortfolioScheduler
from autoken.seed import resources, tasks


class PortfolioSchedulerTests(unittest.TestCase):
    def test_selects_one_safe_task_per_direction(self) -> None:
        assignments = PortfolioScheduler().assign(
            tasks(), resources(), ("competition", "income")
        )
        self.assertEqual(2, len(assignments))
        self.assertEqual({"competition", "income"}, {item.task.direction for item in assignments})
        self.assertTrue(all(not item.task.external_action_required for item in assignments))

    def test_preserves_resource_reserve(self) -> None:
        assignments = PortfolioScheduler().assign(
            tasks(), resources(), ("competition", "income")
        )
        used_by_resource: dict[str, int] = {}
        for item in assignments:
            used_by_resource[item.resource.id] = (
                used_by_resource.get(item.resource.id, 0) + item.task.estimated_units
            )
        for resource in resources():
            self.assertLessEqual(
                used_by_resource.get(resource.id, 0), resource.spendable_units
            )

    def test_prioritizes_direction_below_fifty_percent_target(self) -> None:
        assignments = PortfolioScheduler().assign(
            tasks(),
            resources(),
            ("competition", "income"),
            direction_usage={"competition": 100, "income": 0},
            target_shares={"competition": 0.5, "income": 0.5},
            max_assignments=1,
        )
        self.assertEqual(1, len(assignments))
        self.assertEqual("income", assignments[0].task.direction)

    def test_does_not_spend_other_half_when_target_side_is_blocked(self) -> None:
        competition = replace(
            next(item for item in tasks() if item.id == "competition-flagos-environment"),
            min_capability=5,
        )
        income = replace(
            next(item for item in tasks() if item.id == "income-live-opportunity-scan"),
            min_capability=1,
        )
        low_resource = replace(resources()[0], capability=1)
        assignments = PortfolioScheduler().assign(
            [competition, income],
            [low_resource],
            ("competition", "income"),
            direction_usage={"competition": 10, "income": 10},
            target_shares={"competition": 0.5, "income": 0.5},
            max_assignments=2,
        )
        self.assertEqual([], assignments)

    def test_explicit_priority_wins_before_direction_balance(self) -> None:
        competition = replace(
            next(item for item in tasks() if item.id == "competition-flagos-environment"),
            priority=1,
        )
        income = next(
            item for item in tasks() if item.id == "income-live-opportunity-scan"
        )
        assignments = PortfolioScheduler().assign(
            [competition, income],
            resources(),
            ("competition", "income"),
            direction_usage={"competition": 0, "income": 100},
            target_shares={"competition": 0.5, "income": 0.5},
            max_assignments=1,
        )
        self.assertEqual(1, len(assignments))
        self.assertEqual("income-live-opportunity-scan", assignments[0].task.id)


if __name__ == "__main__":
    unittest.main()
