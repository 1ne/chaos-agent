"""Wait for the FIS experiment to terminate, sampling state and emitting events."""

from __future__ import annotations

from datetime import datetime

from ..events import bus
from ..state import ExperimentState, Phase
from ..tools.fis_tools import get_experiment, wait_for_terminal_state


def observe_node(state: ExperimentState) -> ExperimentState:
    if not state.fis_experiment_id:
        return state.patch(phase=Phase.FAILED, error="observe_node called with no FIS experiment id")

    # quick first-poll so we publish the initial state
    cur = get_experiment(state.fis_experiment_id)
    bus.publish_threadsafe(
        state.run_id,
        {"type": "fis", "experiment_id": cur["id"], "status": cur["state"]["status"]},
    )

    final = wait_for_terminal_state(state.fis_experiment_id, poll_seconds=15)
    return state.patch(
        phase=Phase.RECOVERING,
        fis_state=final["state"]["status"],
        inject_ended_at=datetime.utcnow(),
    )
