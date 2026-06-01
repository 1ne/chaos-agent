"""CloudWatch metrics + alarms wrappers."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from ..state import AlarmTransition, MetricSeries
from .aws_session import client


# The chaos target's alarms — used both for baseline capture and recovery detection.
DEFAULT_TARGET_ALARMS = [
    "sre-chaos-web-0-cpu-high",
    "sre-chaos-web-1-cpu-high",
    "sre-chaos-lambda-errors-high",
    "sre-chaos-lambda-duration-high",
    "sre-chaos-dynamodb-throttled",
    "sre-chaos-queue-age-high",
]


def list_alarms(
    names_or_prefix: list[str] | str = "sre-chaos-",
) -> list[dict[str, Any]]:
    cw = client("cloudwatch")
    paginator = cw.get_paginator("describe_alarms")
    if isinstance(names_or_prefix, list):
        kwargs = {"AlarmNames": names_or_prefix}
    else:
        kwargs = {"AlarmNamePrefix": names_or_prefix}
    out: list[dict[str, Any]] = []
    for page in paginator.paginate(**kwargs):
        for a in page.get("MetricAlarms", []):
            out.append(
                {
                    "name": a["AlarmName"],
                    "state": a["StateValue"],
                    "metric": a.get("MetricName"),
                    "namespace": a.get("Namespace"),
                    "threshold": a.get("Threshold"),
                    "state_updated": a.get("StateUpdatedTimestamp").isoformat()
                    if a.get("StateUpdatedTimestamp")
                    else None,
                }
            )
    return out


def get_alarm_history(
    alarm_names: list[str], start: datetime, end: datetime
) -> list[AlarmTransition]:
    cw = client("cloudwatch")
    out: list[AlarmTransition] = []
    for name in alarm_names:
        paginator = cw.get_paginator("describe_alarm_history")
        for page in paginator.paginate(
            AlarmName=name,
            HistoryItemType="StateUpdate",
            StartDate=start,
            EndDate=end,
        ):
            for item in page.get("AlarmHistoryItems", []):
                hd = item.get("HistoryData") or "{}"
                try:
                    import json

                    parsed = json.loads(hd)
                    new_state = parsed.get("newState", {}).get("stateValue", "UNKNOWN")
                    reason = parsed.get("newState", {}).get("stateReason")
                except Exception:
                    new_state = "UNKNOWN"
                    reason = None
                out.append(
                    AlarmTransition(
                        alarm_name=name,
                        state=new_state,
                        timestamp=item["Timestamp"],
                        reason=reason,
                    )
                )
    out.sort(key=lambda t: t.timestamp)
    return out


def get_metric_series(
    namespace: str,
    metric_name: str,
    dimensions: dict[str, str],
    start: datetime,
    end: datetime,
    period_seconds: int = 60,
    statistic: str = "Average",
) -> MetricSeries:
    cw = client("cloudwatch")
    resp = cw.get_metric_statistics(
        Namespace=namespace,
        MetricName=metric_name,
        Dimensions=[{"Name": k, "Value": v} for k, v in dimensions.items()],
        StartTime=start,
        EndTime=end,
        Period=period_seconds,
        Statistics=[statistic],
    )
    points = sorted(resp.get("Datapoints", []), key=lambda d: d["Timestamp"])
    return MetricSeries(
        namespace=namespace,
        metric_name=metric_name,
        dimensions=dimensions,
        timestamps=[p["Timestamp"] for p in points],
        values=[p[statistic] for p in points],
    )


def capture_baseline(
    metrics_spec: list[dict[str, Any]],
    *,
    window_minutes: int = 20,
) -> list[MetricSeries]:
    """metrics_spec is a list of {namespace, metric_name, dimensions, statistic?}."""
    end = datetime.utcnow()
    start = end - timedelta(minutes=window_minutes)
    out: list[MetricSeries] = []
    for spec in metrics_spec:
        out.append(
            get_metric_series(
                namespace=spec["namespace"],
                metric_name=spec["metric_name"],
                dimensions=spec.get("dimensions", {}),
                start=start,
                end=end,
                statistic=spec.get("statistic", "Average"),
                period_seconds=spec.get("period_seconds", 60),
            )
        )
    return out
