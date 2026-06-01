"""Chaos Mesh hooks — stubbed; activated when ENABLE_CHAOS_MESH=true and EKS target exists.

Two integration paths supported:
1. The agent shells out to an MCP server (a chaos-mesh MCP server) for fault injection.
2. The agent uses the Kubernetes Python client directly to apply Chaos Mesh CRDs.

This module exposes a thin facade so we can swap implementations without touching nodes.
"""

from __future__ import annotations

from typing import Any

from ..config import settings


class ChaosMeshDisabled(RuntimeError):
    pass


def assert_enabled() -> None:
    if not settings.enable_chaos_mesh:
        raise ChaosMeshDisabled(
            "Chaos Mesh path is disabled. Set ENABLE_CHAOS_MESH=true after pointing the agent at an EKS cluster."
        )


def create_pod_kill(namespace: str, label_selector: dict[str, str]) -> dict[str, Any]:
    assert_enabled()
    raise NotImplementedError("Wire up Kubernetes client or a chaos-mesh MCP server here.")


def create_network_delay(
    namespace: str, label_selector: dict[str, str], delay_ms: int, duration: str
) -> dict[str, Any]:
    assert_enabled()
    raise NotImplementedError
