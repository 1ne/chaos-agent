"""RPO computation. Today: Aurora replica lag (max during experiment) → RPO bound.

Future: app-emitted last-write-timestamp metric for application-level RPO.
"""

from __future__ import annotations

from datetime import datetime

from ..config import settings
from ..state import RPOResult
from ..tools.aurora_tools import measure_max_replica_lag_seconds


def compute_rpo(
    cluster_id: str | None,
    fault_started_at: datetime,
    fault_ended_at: datetime,
) -> RPOResult:
    if not settings.enable_aurora_rpo:
        return RPOResult(
            enabled=False,
            notes="Aurora RPO disabled. Set ENABLE_AURORA_RPO=true and provide an Aurora cluster ID.",
        )
    if not cluster_id:
        return RPOResult(
            enabled=True,
            notes="ENABLE_AURORA_RPO=true but no cluster_id supplied.",
        )
    lag = measure_max_replica_lag_seconds(cluster_id, fault_started_at, fault_ended_at)
    return RPOResult(
        enabled=True,
        cluster_id=cluster_id,
        max_replica_lag_seconds=lag,
        rpo_seconds=lag,  # peak lag bounds the worst-case data-loss window
        notes=None if lag is not None else "No AuroraReplicaLag datapoints in the window.",
    )
