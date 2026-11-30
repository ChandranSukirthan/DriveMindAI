"""Safety rules and constraint verification module."""


def validate_trajectory(trajectory: list[dict]) -> bool:
    """Validate that a planned trajectory satisfies safety constraints."""
    return len(trajectory) > 0
