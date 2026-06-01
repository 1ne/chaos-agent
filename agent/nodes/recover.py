"""Wait for steady-state recovery (or time out) before analysis."""

from __future__ import annotations

import time
from datetime import datetime

from ..events import bus
from ..state import ExperimentState, Phase
from ..tools.cloudwatch_tools import DEFAULT_TARGET_ALARMS, list_alarms

RECOVERY_POLL_SECONDS = 30
RECOVERY_TIMEOUT_SECONDS = 30 * 60


def recover_node(state: ExperimentState) -> ExperimentState:
    started = time.time()
    target = set(state.expected_alarms) or set(DEFAULT_TARGET_ALARMS)
    while True:
        alarms = {a["name"]: a for a in list_alarms(prefix="sre-chaos-")}
        statuses = {n: alarms.get(n, {}).get("state", "UNKNOWN") for n in target}
        bus.publish_threadsafe(
            state.run_id, {"type": "recovery_poll", "statuses": statuses}
        )
        all_ok = all(s == "OK" for s in statuses.values())
        if all_ok:
            return state.patch(phase=Phase.ANALYZING)
        if time.time() - started > RECOVERY_TIMEOUT_SECONDS:
            return state.patch(
                phase=Phase.ANALYZING,
                preflight_findings=state.preflight_findings
                + ["Recovery timed out — proceeding to analysis with partially-degraded alarms."],
            )
        time.sleep(RECOVERY_POLL_SECONDS)
