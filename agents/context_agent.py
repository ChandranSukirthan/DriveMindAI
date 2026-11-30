"""Context awareness agent."""


def gather_context(telemetry: dict) -> dict:
    """Aggregate environmental, traffic, and vehicle context."""
    return {"telemetry": telemetry}
