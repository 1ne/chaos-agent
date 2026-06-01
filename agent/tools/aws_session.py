from __future__ import annotations

from functools import lru_cache

import boto3
from botocore.config import Config

from ..config import settings


@lru_cache(maxsize=1)
def session() -> boto3.Session:
    # A named profile is for local dev only. When unset (the deployed case),
    # fall back to the default credential chain so the ECS/EKS task role is used.
    if settings.aws_profile:
        return boto3.Session(profile_name=settings.aws_profile, region_name=settings.aws_region)
    return boto3.Session(region_name=settings.aws_region)


def client(service: str):
    cfg = Config(retries={"max_attempts": 5, "mode": "standard"})
    return session().client(service, config=cfg)
