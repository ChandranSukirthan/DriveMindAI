"""LangGraph orchestration graph for agents."""

from typing import TypedDict


class AgentState(TypedDict):
    """Shared state passed between LangGraph nodes."""

    goal: str
    route: dict
    context: dict
    memory: list[dict]


def build_graph():
    """Build and return the agent orchestration graph."""
    raise NotImplementedError("LangGraph workflow not yet configured.")
