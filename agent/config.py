from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    aws_region: str = "us-east-1"
    # Empty => use the default boto3 credential chain (env vars, SSO, ECS/EKS task role,
    # EC2 instance profile). Set a named profile only for local development.
    aws_profile: str = ""

    planner_model_id: str = "us.anthropic.claude-opus-4-7"
    analyzer_model_id: str = "us.anthropic.claude-opus-4-7"
    observer_model_id: str = "us.anthropic.claude-haiku-4-5-20251001"

    enable_chaos_mesh: bool = False
    enable_aurora_rpo: bool = False

    # State persistence: "sqlite" (local) or "dynamodb" (deployed).
    store_backend: str = "sqlite"
    dynamodb_table: str = "chaos-agent-runs"

    # Report storage: local filesystem always; if set, reports are also uploaded to S3.
    report_bucket: str = ""

    artifact_dir: Path = Path("./.artifacts")
    sqlite_path: Path = Path("./.artifacts/chaos.db")

    api_host: str = "127.0.0.1"
    api_port: int = 8787
    # Comma-separated list of allowed browser origins for CORS.
    frontend_origin: str = "http://localhost:5173"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.frontend_origin.split(",") if o.strip()]


settings = Settings()
settings.artifact_dir.mkdir(parents=True, exist_ok=True)
