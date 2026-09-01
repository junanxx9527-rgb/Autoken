from __future__ import annotations

from dataclasses import dataclass

from .domain import Resource, Task


@dataclass(frozen=True)
class Assignment:
    task: Task
    resource: Resource


class PortfolioScheduler:
    """Balance safe work against direction targets and resource reserves."""

    def assign(
        self,
        tasks: list[Task],
        resources: list[Resource],
        directions: tuple[str, ...],
        direction_usage: dict[str, int] | None = None,
        target_shares: dict[str, float] | None = None,
        max_assignments: int = 2,
    ) -> list[Assignment]:
        if max_assignments < 1:
            return []

        assignments: list[Assignment] = []
        remaining = {resource.id: resource.spendable_units for resource in resources}
        usage = {direction: 0 for direction in directions}
        usage.update(direction_usage or {})
        shares = target_shares or {
            direction: 1 / len(directions) for direction in directions
        }
        if any(shares.get(direction, 0) <= 0 for direction in directions):
            raise ValueError("Every scheduled direction must have a positive target share.")

        eligible_by_direction: dict[str, list[Task]] = {}
        for direction in directions:
            eligible = [
                task
                for task in tasks
                if task.direction == direction
                and not task.external_action_required
                and task.status == "candidate"
            ]
            eligible.sort(
                key=lambda task: (
                    task.priority,
                    -task.priority_score,
                    task.estimated_units,
                )
            )
            eligible_by_direction[direction] = eligible

        while len(assignments) < max_assignments:
            active_directions = [
                direction
                for direction in directions
                if eligible_by_direction[direction]
            ]
            if not active_directions:
                break
            highest_priority = min(
                eligible_by_direction[direction][0].priority
                for direction in active_directions
            )
            active_directions = [
                direction
                for direction in active_directions
                if eligible_by_direction[direction][0].priority == highest_priority
            ]
            direction = min(
                active_directions,
                key=lambda item: (
                    usage.get(item, 0) / shares[item],
                    directions.index(item),
                ),
            )

            assigned = False
            while eligible_by_direction[direction]:
                task = eligible_by_direction[direction].pop(0)
                eligible_resources = [
                    resource
                    for resource in resources
                    if resource.capability >= task.min_capability
                    and remaining[resource.id] >= task.estimated_units
                ]
                eligible_resources.sort(
                    key=lambda resource: (
                        resource.capability,
                        -remaining[resource.id],
                    )
                )
                if not eligible_resources:
                    continue

                resource = eligible_resources[0]
                assignments.append(Assignment(task=task, resource=resource))
                remaining[resource.id] -= task.estimated_units
                usage[direction] = usage.get(direction, 0) + task.estimated_units
                assigned = True
                break

            if not assigned:
                eligible_by_direction[direction] = []
                # Do not spend the other direction's share when the currently
                # under-allocated side cannot be served. A later invocation
                # may add a capable resource or a smaller task.
                break

        return assignments
