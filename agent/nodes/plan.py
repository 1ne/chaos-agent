"""Planning node — produce hypothesis + expected alarms + metric watch list.

Loads the chaos-engineering-on-aws skill (six-step workflow) as system context.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage

from ..llm import planner
from ..state import ExperimentState, Phase
from ..tools.cloudwatch_tools import DEFAULT_TARGET_ALARMS
from ..tools.fis_tools import derive_alarm_names_from_template, get_template

SKILL_PATH = Path(__file__).resolve().parents[2] / "skills" / "chaos-engineering-on-aws" / "SKILL_EN.md"


def _load_skill() -> str:
    if SKILL_PATH.exists():
        return SKILL_PATH.read_text()
    return ""


PROMPT = """You are the planner for a chaos engineering run on AWS.

You will be given:
- the FIS experiment template definition (JSON)
- the list of CloudWatch alarms in the target environment

Produce a JSON object with these fields:
- hypothesis: 1-2 sentence steady-state assertion you expect to hold and what you expect to disprove (or confirm holds despite the fault)
- expected_alarms: list of CloudWatch alarm names you predict will breach during this experiment. Use only names from the supplied alarm list.
- related_metrics: list of {namespace, metric_name, dimensions, statistic} CloudWatch metric specs to capture as baseline (3-6 entries).

Reply with ONLY the JSON object. No prose. No markdown fences.
"""


def plan_node(state: ExperimentState) -> ExperimentState:
    template = get_template(state.template_id)
    template_alarms = derive_alarm_names_from_template(template)
    available = sorted(set(DEFAULT_TARGET_ALARMS + template_alarms))

    user = (
        f"FIS template:\n{json.dumps(template, default=str)[:6000]}\n\n"
        f"Available CloudWatch alarms in target env: {available}\n"
    )

    msgs = [SystemMessage(content=PROMPT + "\n\n--- Reference (chaos-engineering-on-aws skill) ---\n" + _load_skill()[:4000]), HumanMessage(content=user)]
    resp = planner().invoke(msgs)
    raw = resp.content if isinstance(resp.content, str) else _extract_text(resp.content)
    try:
        parsed = json.loads(_strip_fences(raw))
    except json.JSONDecodeError:
        parsed = {"hypothesis": "(planner returned non-JSON)", "expected_alarms": [], "related_metrics": []}

    return state.patch(
        phase=Phase.PREFLIGHT,
        template_description=template.get("description"),
        hypothesis=parsed.get("hypothesis"),
        expected_alarms=parsed.get("expected_alarms", []),
        related_metrics=parsed.get("related_metrics", []),
        plan_completed_at=datetime.utcnow(),
    )


def _extract_text(parts) -> str:
    if isinstance(parts, list):
        for p in parts:
            if isinstance(p, dict) and p.get("type") == "text":
                return p.get("text", "")
            if isinstance(p, str):
                return p
    return str(parts)


def _strip_fences(s: str) -> str:
    s = s.strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[1] if "\n" in s else s
        if s.endswith("```"):
            s = s[: -3]
        if s.startswith("json"):
            s = s[4:]
    return s.strip()
