"""Cascading-failure detection from alarm transition timing.

We don't claim causation — only co-incidence within a configurable lag window. If alarm A
went to ALARM and alarm B went to ALARM within `max_lag_seconds`, we record it as a candidate
edge for human review.
"""

from __future__ import annotations

from datetime import timedelta

from ..state import AlarmTransition, CascadeEdge


def detect_cascades(
    transitions: list[AlarmTransition], *, max_lag_seconds: int = 180
) -> list[CascadeEdge]:
    alarm_breaches = [t for t in transitions if t.state == "ALARM"]
    alarm_breaches.sort(key=lambda t: t.timestamp)

    edges: list[CascadeEdge] = []
    for i, upstream in enumerate(alarm_breaches):
        for downstream in alarm_breaches[i + 1 :]:
            if downstream.alarm_name == upstream.alarm_name:
                continue
            lag = (downstream.timestamp - upstream.timestamp).total_seconds()
            if lag <= 0 or lag > max_lag_seconds:
                continue
            edges.append(
                CascadeEdge(
                    upstream_alarm=upstream.alarm_name,
                    downstream_alarm=downstream.alarm_name,
                    lag_seconds=lag,
                )
            )
    return edges
