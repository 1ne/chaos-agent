"""LangGraph wiring. Each node runs synchronously and returns a new ExperimentState.

The graph has a human-in-the-loop interrupt before the inject node — the API flips
`approval_granted` and resumes.
"""

from __future__ import annotations

from langgraph.graph import END, StateGraph

from .events import bus
from .nodes.analyze import analyze_node
from .nodes.baseline import baseline_node
from .nodes.inject import inject_node
from .nodes.observe import observe_node
from .nodes.plan import plan_node
from .nodes.preflight import preflight_node
from .nodes.recover import recover_node
from .nodes.report import report_node
from .state import ExperimentState, Phase
from .store import save


def _wrap(name: str, fn):
    """Persist + emit phase event after each node runs."""

    def wrapped(state: ExperimentState) -> ExperimentState:
        next_state = fn(state)
        save(next_state)
        bus.publish_threadsafe(
            next_state.run_id,
            {"type": "phase", "phase": next_state.phase.value, "node": name},
        )
        return next_state

    wrapped.__name__ = f"wrapped_{name}"
    return wrapped


def _route_after_preflight(state: ExperimentState) -> str:
    return "report" if state.phase == Phase.FAILED else "baseline"


def _route_after_baseline(state: ExperimentState) -> str:
    return "approval_gate"


def _route_after_approval(state: ExperimentState) -> str:
    if state.approval_granted:
        return "inject"
    return "approval_gate"  # caller (API) re-invokes graph after flipping the flag


def _route_after_inject(state: ExperimentState) -> str:
    return "report" if state.phase == Phase.FAILED else "observe"


def approval_gate(state: ExperimentState) -> ExperimentState:
    """Marker node — graph terminates here when approval is not yet granted.

    The API resumes the graph by calling `run_post_approval(run_id)` once the
    user clicks Approve in the UI.
    """
    return state


def build_graph():
    g = StateGraph(ExperimentState)
    g.add_node("plan", _wrap("plan", plan_node))
    g.add_node("preflight", _wrap("preflight", preflight_node))
    g.add_node("baseline", _wrap("baseline", baseline_node))
    g.add_node("approval_gate", _wrap("approval_gate", approval_gate))
    g.add_node("inject", _wrap("inject", inject_node))
    g.add_node("observe", _wrap("observe", observe_node))
    g.add_node("recover", _wrap("recover", recover_node))
    g.add_node("analyze", _wrap("analyze", analyze_node))
    g.add_node("report", _wrap("report", report_node))

    g.set_entry_point("plan")
    g.add_edge("plan", "preflight")
    g.add_conditional_edges(
        "preflight",
        _route_after_preflight,
        {"baseline": "baseline", "report": "report"},
    )
    g.add_edge("baseline", "approval_gate")
    # approval_gate has no outgoing automatic edge — graph halts here for HITL.
    g.add_edge("inject", "observe")
    g.add_edge("observe", "recover")
    g.add_edge("recover", "analyze")
    g.add_edge("analyze", "report")
    g.add_edge("report", END)
    return g.compile()


_pre_approval_graph = None
_post_approval_graph = None


def _pre():
    global _pre_approval_graph
    if _pre_approval_graph is None:
        # Pre-approval: plan → preflight → baseline → approval_gate (then halt)
        g = StateGraph(ExperimentState)
        g.add_node("plan", _wrap("plan", plan_node))
        g.add_node("preflight", _wrap("preflight", preflight_node))
        g.add_node("baseline", _wrap("baseline", baseline_node))
        g.add_node("approval_gate", _wrap("approval_gate", approval_gate))
        g.add_node("report", _wrap("report", report_node))
        g.set_entry_point("plan")
        g.add_edge("plan", "preflight")
        g.add_conditional_edges(
            "preflight", _route_after_preflight, {"baseline": "baseline", "report": "report"}
        )
        g.add_edge("baseline", "approval_gate")
        g.add_edge("approval_gate", END)
        g.add_edge("report", END)
        _pre_approval_graph = g.compile()
    return _pre_approval_graph


def _post():
    global _post_approval_graph
    if _post_approval_graph is None:
        g = StateGraph(ExperimentState)
        g.add_node("inject", _wrap("inject", inject_node))
        g.add_node("observe", _wrap("observe", observe_node))
        g.add_node("recover", _wrap("recover", recover_node))
        g.add_node("analyze", _wrap("analyze", analyze_node))
        g.add_node("report", _wrap("report", report_node))
        g.set_entry_point("inject")
        g.add_conditional_edges(
            "inject", _route_after_inject, {"observe": "observe", "report": "report"}
        )
        g.add_edge("observe", "recover")
        g.add_edge("recover", "analyze")
        g.add_edge("analyze", "report")
        g.add_edge("report", END)
        _post_approval_graph = g.compile()
    return _post_approval_graph


def run_pre_approval(state: ExperimentState) -> ExperimentState:
    return ExperimentState.model_validate(_pre().invoke(state))


def run_post_approval(state: ExperimentState) -> ExperimentState:
    return ExperimentState.model_validate(_post().invoke(state))
