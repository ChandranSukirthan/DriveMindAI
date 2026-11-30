"""Route reasoning agent."""


def plan_route(goal: dict, context: dict) -> dict:
    """Compute or refine a route given the current goal and context."""
    return {"goal": goal, "context": context, "waypoints": []}
