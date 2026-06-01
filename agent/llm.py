"""LLM helpers — Bedrock Claude via langchain_aws."""

from __future__ import annotations

from functools import lru_cache

from langchain_aws import ChatBedrockConverse

from .config import settings


@lru_cache(maxsize=1)
def planner() -> ChatBedrockConverse:
    return ChatBedrockConverse(model=settings.planner_model_id, region_name=settings.aws_region)


@lru_cache(maxsize=1)
def analyzer() -> ChatBedrockConverse:
    return ChatBedrockConverse(model=settings.analyzer_model_id, region_name=settings.aws_region)


@lru_cache(maxsize=1)
def observer() -> ChatBedrockConverse:
    return ChatBedrockConverse(model=settings.observer_model_id, region_name=settings.aws_region)
