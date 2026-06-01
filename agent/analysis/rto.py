"""RTO derivation from CloudWatch alarm history.

Definition used here:
- fault window: [inject_started_at, inject_ended_at]
- first_recovery: first OK transition after inject_ended_at across any tracked alarm
- sustained_recovery: first OK that holds for `healthy_window_seconds` without flipping back to ALARM
- rto = sustained_recovery - inject_ended_at
"""

from __future__ import annotations

from datetime import datetime, timedelta

from ..state import AlarmTransition, RTOResult


def compute_rto(
    transitions: list[AlarmTransition],
    *,
    fault_started_at: datetime,
    fault_ended_at: datetime,
    healthy_window_seconds: int = 300,
) -> RTOResult:
    relevant = [t for t in transitions if t.timestamp >= fault_started_at]
    relevant.sort(key=lambda t: t.timestamp)

    post_fault_oks = [t for t in relevant if t.timestamp >= fault_ended_at and t.state == "OK"]
    first_recovery = post_fault_oks[0].timestamp if post_fault_oks else None

    sustained: datetime | None = None
    for ok in post_fault_oks:
        window_end = ok.timestamp + timedelta(seconds=healthy_window_seconds)
        flipped = any(
            t.state == "ALARM" and ok.timestamp < t.timestamp <= window_end for t in relevant
        )
        if not flipped:
            sustained = ok.timestamp
            break

    rto_seconds: float | None = None
    if sustained is not None:
        rto_seconds = (sustained - fault_ended_at).total_seconds()

    return RTOResult(
        fault_started_at=fault_started_at,
        fault_ended_at=fault_ended_at,
        first_recovery_at=first_recovery,
        sustained_recovery_at=sustained,
        rto_seconds=rto_seconds,
        healthy_window_seconds=healthy_window_seconds,
        notes=None
        if sustained is not None
        else "No sustained recovery observed within the analysis window — RTO undetermined.",
    )
