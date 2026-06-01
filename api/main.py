"""FastAPI service: list templates, kick off experiments, stream live progress, fetch reports.

Routing:
  - All JSON/SSE endpoints live under ``/api`` (see ``router``).
  - ``/health`` is exposed at the root for load-balancer health checks.
  - When ``frontend/dist`` exists (built into the image), it is served as a SPA at ``/``.
    Locally the Vite dev server serves the UI and proxies ``/api`` to this process.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from agent.config import settings
from agent.events import bus
from agent.graph import run_post_approval, run_pre_approval
from agent.state import ExperimentState, Phase
from agent.store import list_runs, load, save, update_approval
from agent.tools.aws_session import client
from agent.tools.cloudwatch_tools import list_alarms
from agent.tools.fis_tools import list_templates, stop_experiment

app = FastAPI(title="chaos-agent", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

router = APIRouter()


class StartRequest(BaseModel):
    template_id: str
    requested_by: str = "ui"


@app.get("/health")
def health() -> dict:
    return {"ok": True, "region": settings.aws_region, "ts": datetime.utcnow().isoformat()}


@router.get("/health")
def api_health() -> dict:
    return health()


@router.get("/templates")
def templates() -> list[dict]:
    return list_templates()


@router.get("/alarms")
def alarms() -> list[dict]:
    return list_alarms()


@router.get("/runs")
def runs(limit: int = 50) -> list[dict]:
    return list_runs(limit=limit)


@router.get("/runs/{run_id}")
def run_detail(run_id: str):
    state = load(run_id)
    if state is None:
        raise HTTPException(404, "run not found")
    return JSONResponse(json.loads(state.model_dump_json()))


@router.get("/runs/{run_id}/report")
def run_report(run_id: str):
    state = load(run_id)
    if state is None or not (state.report_html_path or state.report_s3_key):
        raise HTTPException(404, "report not yet available")

    # Prefer the local file (fast path / dev). On Fargate a different task may have
    # rendered it, so fall back to the S3 copy when the local file is absent.
    if state.report_html_path:
        p = Path(state.report_html_path)
        if p.exists():
            return FileResponse(p, media_type="text/html")

    if state.report_s3_key and settings.report_bucket:
        body = client("s3").get_object(Bucket=settings.report_bucket, Key=state.report_s3_key)
        return HTMLResponse(body["Body"].read().decode("utf-8"))

    raise HTTPException(404, "report file missing")


@router.post("/experiments")
def start_experiment(req: StartRequest):
    """Kick off plan → preflight → baseline → AWAITING_APPROVAL. No AWS mutations yet.

    Runs synchronously in a background thread; progress is streamed via SSE.
    """
    state = ExperimentState(template_id=req.template_id, requested_by=req.requested_by)
    save(state)

    def _runner():
        try:
            run_pre_approval(state)
        except Exception as e:  # noqa: BLE001
            cur = load(state.run_id) or state
            save(cur.patch(phase=Phase.FAILED, error=str(e)))
            bus.publish_threadsafe(
                state.run_id, {"type": "phase", "phase": "failed", "error": str(e)}
            )

    threading.Thread(target=_runner, daemon=True).start()
    return {"run_id": state.run_id, "phase": state.phase.value}


@router.post("/experiments/{run_id}/approve")
def approve_experiment(run_id: str):
    state = load(run_id)
    if state is None:
        raise HTTPException(404, "run not found")
    if state.phase != Phase.AWAITING_APPROVAL:
        raise HTTPException(409, f"run is in phase {state.phase.value}, not awaiting approval")

    update_approval(run_id, True)

    def _runner():
        cur = load(run_id) or state
        try:
            run_post_approval(cur)
        except Exception as e:  # noqa: BLE001
            cur2 = load(run_id) or cur
            save(cur2.patch(phase=Phase.FAILED, error=str(e)))
            bus.publish_threadsafe(run_id, {"type": "phase", "phase": "failed", "error": str(e)})

    threading.Thread(target=_runner, daemon=True).start()
    return {"run_id": run_id, "approved": True}


@router.post("/experiments/{run_id}/cancel")
def cancel_experiment(run_id: str):
    """Stop a running FIS experiment (if one is in flight) and mark the run failed."""
    state = load(run_id)
    if state is None:
        raise HTTPException(404, "run not found")

    stopped_fis = False
    if state.fis_experiment_id and state.phase in (Phase.OBSERVING, Phase.INJECTING):
        try:
            stop_experiment(state.fis_experiment_id)
            stopped_fis = True
        except Exception as e:  # noqa: BLE001 — best-effort; still mark cancelled locally
            bus.publish_threadsafe(
                run_id, {"type": "fis", "message": f"stop_experiment failed: {e}"}
            )

    save(state.patch(phase=Phase.FAILED, error="cancelled by user"))
    bus.publish_threadsafe(run_id, {"type": "phase", "phase": "failed", "error": "cancelled"})
    return {"run_id": run_id, "cancelled": True, "fis_stopped": stopped_fis}


@router.get("/experiments/{run_id}/events")
async def experiment_events(run_id: str, request: Request):
    """SSE stream of live experiment progress."""

    async def event_generator():
        async for ev in bus.subscribe(run_id):
            if await request.is_disconnected():
                break
            yield {"event": ev.get("type", "message"), "data": json.dumps(ev, default=str)}

    return EventSourceResponse(event_generator())


app.include_router(router, prefix="/api")

# Serve the built single-page app when present (production image). The Vite dev server
# handles this locally, so this block is a no-op in development.
_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if _DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(_DIST), html=True), name="spa")
else:

    @app.get("/", response_class=HTMLResponse)
    def root() -> str:
        return (
            "<h1>chaos-agent API</h1>"
            "<p>Frontend bundle not built. API is under <code>/api</code>.</p>"
            "<ul>"
            "<li>GET /health</li>"
            "<li>GET /api/templates</li>"
            "<li>GET /api/alarms</li>"
            "<li>GET /api/runs</li>"
            "<li>POST /api/experiments {template_id}</li>"
            "<li>POST /api/experiments/{id}/approve</li>"
            "<li>GET /api/experiments/{id}/events (SSE)</li>"
            "<li>GET /api/runs/{id}/report</li>"
            "</ul>"
        )
