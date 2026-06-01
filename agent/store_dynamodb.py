"""DynamoDB-backed persistence for ExperimentState. Used when deployed (e.g. Fargate).

Single-table design:
  PK  run_id (string)
  attrs: template_id, phase, requested_at, updated_at, state_json
A global secondary index (`by_phase`) keyed on a constant partition plus requested_at
gives a cheap "recent runs across all phases" scan-free query.

The table is expected to already exist (created by Terraform/CDK). Schema:
  - hash key: run_id (S)
  - GSI "by_phase": hash key gsi_pk (S, constant "RUN"), range key requested_at (S)
"""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache

from .config import settings
from .state import ExperimentState
from .tools.aws_session import session

_GSI_NAME = "by_phase"
_GSI_PK = "RUN"


@lru_cache(maxsize=1)
def _table():
    return session().resource("dynamodb").Table(settings.dynamodb_table)


def save(state: ExperimentState) -> None:
    _table().put_item(
        Item={
            "run_id": state.run_id,
            "gsi_pk": _GSI_PK,
            "template_id": state.template_id,
            "phase": state.phase.value,
            "requested_at": state.requested_at.isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
            "state_json": state.model_dump_json(),
        }
    )


def load(run_id: str) -> ExperimentState | None:
    resp = _table().get_item(Key={"run_id": run_id})
    item = resp.get("Item")
    if not item:
        return None
    return ExperimentState.model_validate_json(item["state_json"])


def list_runs(limit: int = 50) -> list[dict]:
    # Query the GSI in descending requested_at order, then strip the heavy state_json.
    resp = _table().query(
        IndexName=_GSI_NAME,
        KeyConditionExpression="gsi_pk = :pk",
        ExpressionAttributeValues={":pk": _GSI_PK},
        ScanIndexForward=False,
        Limit=limit,
    )
    out: list[dict] = []
    for item in resp.get("Items", []):
        out.append(
            {
                "run_id": item["run_id"],
                "template_id": item["template_id"],
                "phase": item["phase"],
                "requested_at": item["requested_at"],
                "updated_at": item["updated_at"],
            }
        )
    return out
