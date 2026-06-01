"""Inject the fault — start the FIS experiment."""

from __future__ import annotations

from datetime import datetime

from ..state import ExperimentState, Phase
from ..tools.fis_tools import start_experiment


def inject_node(state: ExperimentState) -> ExperimentState:
    if not state.approval_granted:
        return state.patch(
            phase=Phase.FAILED,
            error="Inject node reached without user approval — aborting.",
        )
    exp = start_experiment(
        state.template_id, tags={"Source": "chaos-agent", "RunId": state.run_id}
    )
    return state.patch(
        phase=Phase.OBSERVING,
        fis_experiment_id=exp["id"],
        fis_state=exp["state"]["status"],
        inject_started_at=datetime.utcnow(),
    )
