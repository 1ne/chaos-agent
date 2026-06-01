"""SQLite-backed persistence for ExperimentState. Used for local development."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Iterator

from .config import settings
from .state import ExperimentState

SCHEMA = """
CREATE TABLE IF NOT EXISTS experiments (
    run_id TEXT PRIMARY KEY,
    template_id TEXT NOT NULL,
    phase TEXT NOT NULL,
    requested_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    state_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_phase ON experiments(phase);
CREATE INDEX IF NOT EXISTS idx_requested_at ON experiments(requested_at);
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(settings.sqlite_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


@contextmanager
def conn_ctx() -> Iterator[sqlite3.Connection]:
    c = _connect()
    try:
        yield c
    finally:
        c.close()


def save(state: ExperimentState) -> None:
    with conn_ctx() as c:
        c.execute(
            """
            INSERT INTO experiments(run_id, template_id, phase, requested_at, updated_at, state_json)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
              phase = excluded.phase,
              updated_at = excluded.updated_at,
              state_json = excluded.state_json
            """,
            (
                state.run_id,
                state.template_id,
                state.phase.value,
                state.requested_at.isoformat(),
                datetime.utcnow().isoformat(),
                state.model_dump_json(),
            ),
        )


def load(run_id: str) -> ExperimentState | None:
    with conn_ctx() as c:
        row = c.execute("SELECT state_json FROM experiments WHERE run_id = ?", (run_id,)).fetchone()
    if not row:
        return None
    return ExperimentState.model_validate_json(row["state_json"])


def list_runs(limit: int = 50) -> list[dict]:
    with conn_ctx() as c:
        rows = c.execute(
            "SELECT run_id, template_id, phase, requested_at, updated_at FROM experiments "
            "ORDER BY requested_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]
