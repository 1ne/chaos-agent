"""Baseline capture — pull last 20 min of selected metrics so we have a steady-state reference."""

from __future__ import annotations

from datetime import datetime

from ..state import ExperimentState, Phase
from ..tools.cloudwatch_tools import capture_baseline


def baseline_node(state: ExperimentState) -> ExperimentState:
    series = capture_baseline(state.related_metrics or [], window_minutes=20)
    return state.patch(
        phase=Phase.AWAITING_APPROVAL,
        baseline_metrics=series,
        baseline_completed_at=datetime.utcnow(),
    )
