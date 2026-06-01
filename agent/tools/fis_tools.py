"""AWS FIS wrappers. Direct boto3 — no MCP at runtime."""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from typing import Any

from .aws_session import client


def list_templates() -> list[dict[str, Any]]:
    fis = client("fis")
    paginator = fis.get_paginator("list_experiment_templates")
    out: list[dict[str, Any]] = []
    for page in paginator.paginate():
        for t in page.get("experimentTemplates", []):
            out.append(
                {
                    "id": t["id"],
                    "description": t.get("description", ""),
                    "tags": t.get("tags", {}),
                    "creation_time": t.get("creationTime").isoformat() if t.get("creationTime") else None,
                }
            )
    return out


def get_template(template_id: str) -> dict[str, Any]:
    fis = client("fis")
    return fis.get_experiment_template(id=template_id)["experimentTemplate"]


def start_experiment(template_id: str, tags: dict[str, str] | None = None) -> dict[str, Any]:
    """Mutating call. Caller must verify user approval has been granted."""
    fis = client("fis")
    resp = fis.start_experiment(
        experimentTemplateId=template_id,
        tags=tags or {"Source": "chaos-agent"},
    )
    return resp["experiment"]


def get_experiment(experiment_id: str) -> dict[str, Any]:
    fis = client("fis")
    return fis.get_experiment(id=experiment_id)["experiment"]


def stop_experiment(experiment_id: str) -> dict[str, Any]:
    fis = client("fis")
    return fis.stop_experiment(id=experiment_id)["experiment"]


def wait_for_terminal_state(
    experiment_id: str, *, poll_seconds: int = 15, timeout_seconds: int = 60 * 60
) -> dict[str, Any]:
    """Poll until state is one of: completed, stopped, failed."""
    fis = client("fis")
    started = time.time()
    while True:
        exp = fis.get_experiment(id=experiment_id)["experiment"]
        status = exp["state"]["status"]
        if status in ("completed", "stopped", "failed"):
            return exp
        if time.time() - started > timeout_seconds:
            raise TimeoutError(f"FIS experiment {experiment_id} did not terminate within {timeout_seconds}s")
        time.sleep(poll_seconds)


def derive_alarm_names_from_template(template: dict[str, Any]) -> list[str]:
    """A template's stopConditions list CloudWatch alarm ARNs. Pull names out."""
    names: list[str] = []
    for cond in template.get("stopConditions", []) or []:
        if cond.get("source") == "aws:cloudwatch:alarm" and cond.get("value"):
            arn = cond["value"]
            names.append(arn.split(":")[-1])
    return names


def cli() -> None:
    """Tiny CLI for smoke tests: `python -m agent.tools.fis_tools list-templates`."""
    if len(sys.argv) < 2:
        print("usage: list-templates | get-template <id> | get-experiment <id>")
        sys.exit(2)
    cmd = sys.argv[1]
    if cmd == "list-templates":
        print(json.dumps(list_templates(), indent=2, default=str))
    elif cmd == "get-template":
        print(json.dumps(get_template(sys.argv[2]), indent=2, default=str))
    elif cmd == "get-experiment":
        print(json.dumps(get_experiment(sys.argv[2]), indent=2, default=str))
    else:
        print(f"unknown command {cmd}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    cli()
