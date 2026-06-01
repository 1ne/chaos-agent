"""Pull alarm history, run RTO/cascade/RPO analysis."""

from __future__ import annotations

from datetime import datetime, timedelta

from ..analysis.cascade import detect_cascades
from ..analysis.rpo import compute_rpo
from ..analysis.rto import compute_rto
from ..config import settings
from ..state import ExperimentState, Phase
from ..tools.cloudwatch_tools import DEFAULT_TARGET_ALARMS, get_alarm_history


def analyze_node(state: ExperimentState) -> ExperimentState:
    fault_started = state.inject_started_at or state.requested_at
    fault_ended = state.inject_ended_at or datetime.utcnow()

    alarm_names = list(set((state.expected_alarms or []) + DEFAULT_TARGET_ALARMS))
    history_start = fault_started - timedelta(minutes=10)
    history_end = datetime.utcnow() + timedelta(minutes=1)
    transitions = get_alarm_history(alarm_names, history_start, history_end)

    rto = compute_rto(transitions, fault_started_at=fault_started, fault_ended_at=fault_ended)
    cascades = detect_cascades(transitions)
    rpo = compute_rpo(
        cluster_id=None if not settings.enable_aurora_rpo else None,
        fault_started_at=fault_started,
        fault_ended_at=fault_ended,
    )

    return state.patch(
        phase=Phase.REPORTING,
        alarm_transitions=transitions,
        rto=rto,
        cascade_edges=cascades,
        rpo=rpo,
        analyze_completed_at=datetime.utcnow(),
    )
