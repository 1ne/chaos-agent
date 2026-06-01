"""Persistence for ExperimentState.

Dispatches to a backend selected by ``settings.store_backend``:
  - "sqlite"   — local file, single process (default; great for dev)
  - "dynamodb" — managed, multi-instance safe (used when deployed to Fargate)

Both backends expose the same ``save`` / ``load`` / ``list_runs`` functions, so the
rest of the agent never needs to know which one is active.
"""

from __future__ import annotations

from .config import settings
from .state import ExperimentState

if settings.store_backend == "dynamodb":
    from . import store_dynamodb as _backend
else:
    from . import store_sqlite as _backend


def save(state: ExperimentState) -> None:
    _backend.save(state)


def load(run_id: str) -> ExperimentState | None:
    return _backend.load(run_id)


def list_runs(limit: int = 50) -> list[dict]:
    return _backend.list_runs(limit=limit)


def update_approval(run_id: str, granted: bool) -> bool:
    """Set approval_granted on a stored experiment. Returns True if found and updated."""
    state = load(run_id)
    if state is None:
        return False
    state.approval_granted = granted
    save(state)
    return True
