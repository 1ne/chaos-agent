"""Aurora replica-lag based RPO. Stubbed — gated by ENABLE_AURORA_RPO feature flag."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from ..config import settings
from .aws_session import client
from .cloudwatch_tools import get_metric_series


def list_aurora_clusters() -> list[dict[str, Any]]:
    if not settings.enable_aurora_rpo:
        return []
    rds = client("rds")
    out: list[dict[str, Any]] = []
    for c in rds.describe_db_clusters().get("DBClusters", []):
        if c.get("Engine", "").startswith("aurora"):
            out.append(
                {
                    "id": c["DBClusterIdentifier"],
                    "engine": c["Engine"],
                    "status": c["Status"],
                    "members": [m["DBInstanceIdentifier"] for m in c.get("DBClusterMembers", [])],
                }
            )
    return out


def measure_max_replica_lag_seconds(
    cluster_id: str, fault_started_at: datetime, fault_ended_at: datetime
) -> float | None:
    """Max AuroraReplicaLag (ms) over the experiment window, returned as seconds.

    Treats peak observed lag as the worst-case RPO bound (a write committed at primary
    just before failover may be lost if it hadn't been replicated).
    """
    if not settings.enable_aurora_rpo:
        return None
    series = get_metric_series(
        namespace="AWS/RDS",
        metric_name="AuroraReplicaLag",
        dimensions={"DBClusterIdentifier": cluster_id},
        start=fault_started_at - timedelta(minutes=2),
        end=fault_ended_at + timedelta(minutes=10),
        period_seconds=60,
        statistic="Maximum",
    )
    if not series.values:
        return None
    return max(series.values) / 1000.0
