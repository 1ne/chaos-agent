"""Render HTML report and emit a final 'done' event."""

from __future__ import annotations

from ..analysis.report import render_report, upload_report_to_s3
from ..events import bus
from ..state import ExperimentState, Phase


def report_node(state: ExperimentState) -> ExperimentState:
    out = render_report(state)
    s3_key = upload_report_to_s3(state, out)
    bus.publish_threadsafe(state.run_id, {"type": "report", "path": str(out)})
    return state.patch(phase=Phase.DONE, report_html_path=str(out), report_s3_key=s3_key)
