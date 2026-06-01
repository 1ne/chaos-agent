"""Experiment state — checkpointed by LangGraph between phases."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class Phase(str, Enum):
    PLAN = "plan"
    PREFLIGHT = "preflight"
    BASELINE = "baseline"
    AWAITING_APPROVAL = "awaiting_approval"
    INJECTING = "injecting"
    OBSERVING = "observing"
    RECOVERING = "recovering"
    ANALYZING = "analyzing"
    REPORTING = "reporting"
    DONE = "done"
    FAILED = "failed"


class AlarmTransition(BaseModel):
    alarm_name: str
    state: str
    timestamp: datetime
    reason: str | None = None


class MetricSeries(BaseModel):
    namespace: str
    metric_name: str
    dimensions: dict[str, str]
    timestamps: list[datetime]
    values: list[float]


class CascadeEdge(BaseModel):
    """A detected causal-ish link: alarm A breached, then alarm B did within `lag_seconds`."""

    upstream_alarm: str
    downstream_alarm: str
    lag_seconds: float


class RTOResult(BaseModel):
    fault_started_at: datetime
    fault_ended_at: datetime
    first_recovery_at: datetime | None  # first OK transition after fault end
    sustained_recovery_at: datetime | None  # OK held for healthy_window_seconds
    rto_seconds: float | None
    healthy_window_seconds: int = 300
    notes: str | None = None


class RPOResult(BaseModel):
    enabled: bool
    max_replica_lag_seconds: float | None = None
    cluster_id: str | None = None
    rpo_seconds: float | None = None
    notes: str | None = None


class ExperimentState(BaseModel):
    """Single source of truth for an experiment run.

    LangGraph nodes mutate this; the graph compiler checkpoints it.
    """

    run_id: str = Field(default_factory=lambda: uuid4().hex[:12])
    template_id: str
    template_description: str | None = None
    requested_by: str = "ui"
    requested_at: datetime = Field(default_factory=datetime.utcnow)

    phase: Phase = Phase.PLAN
    fis_experiment_id: str | None = None
    fis_state: str | None = None
    s3_report_uri: str | None = None

    # phase timestamps
    plan_completed_at: datetime | None = None
    preflight_completed_at: datetime | None = None
    baseline_completed_at: datetime | None = None
    inject_started_at: datetime | None = None
    inject_ended_at: datetime | None = None
    analyze_completed_at: datetime | None = None

    # planning output
    hypothesis: str | None = None
    expected_alarms: list[str] = Field(default_factory=list)
    related_metrics: list[dict[str, Any]] = Field(default_factory=list)

    # preflight
    preflight_findings: list[str] = Field(default_factory=list)
    preflight_blocking: list[str] = Field(default_factory=list)

    # baseline + observation
    baseline_metrics: list[MetricSeries] = Field(default_factory=list)
    alarm_transitions: list[AlarmTransition] = Field(default_factory=list)

    # results
    cascade_edges: list[CascadeEdge] = Field(default_factory=list)
    rto: RTOResult | None = None
    rpo: RPOResult | None = None
    report_html_path: str | None = None
    report_s3_key: str | None = None  # set when REPORT_BUCKET is configured
    error: str | None = None

    # human-in-the-loop gate: set to True by API when user clicks Approve
    approval_granted: bool = False

    def patch(self, **kwargs: Any) -> "ExperimentState":
        return self.model_copy(update=kwargs)
