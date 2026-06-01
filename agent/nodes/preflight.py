"""Pre-flight checks — verify target invariants before injecting fault."""

from __future__ import annotations

from datetime import datetime

from ..state import ExperimentState, Phase
from ..tools.cloudwatch_tools import DEFAULT_TARGET_ALARMS, list_alarms


def preflight_node(state: ExperimentState) -> ExperimentState:
    findings: list[str] = []
    blocking: list[str] = []

    # 1. All target alarms must be in OK state — otherwise we can't measure RTO meaningfully.
    alarms = list_alarms(prefix="sre-chaos-")
    by_name = {a["name"]: a for a in alarms}
    for name in DEFAULT_TARGET_ALARMS:
        a = by_name.get(name)
        if a is None:
            blocking.append(f"Alarm {name} not found in target environment.")
            continue
        if a["state"] == "ALARM":
            blocking.append(f"Alarm {name} is already in ALARM. Cannot establish steady-state baseline.")
        elif a["state"] == "INSUFFICIENT_DATA":
            findings.append(f"Alarm {name} is INSUFFICIENT_DATA — baseline confidence is low.")
        else:
            findings.append(f"Alarm {name} OK.")

    return state.patch(
        phase=Phase.BASELINE if not blocking else Phase.FAILED,
        preflight_findings=findings,
        preflight_blocking=blocking,
        preflight_completed_at=datetime.utcnow(),
        error="Pre-flight blocking issues" if blocking else None,
    )
