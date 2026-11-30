"""Goal interpretation agent."""


def parse_goal(user_input: str) -> dict:
    """Parse a natural-language driving goal into structured parameters."""
    return {"raw_goal": user_input}
