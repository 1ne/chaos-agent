# Bedrock AgentCore Runtime deployment (future option)

> **For a deployment you can run today, use [`terraform/`](./terraform/) or [`cdk/`](./cdk/)
> (ECS Fargate + ALB).** This document describes a *future* AgentCore-based hosting model;
> the AgentCore CDK constructs are not yet wired up here.

This captures what AgentCore hosting would need. The same container image and task IAM
policy used by the Fargate deployment apply.

## Why AgentCore

- Long-running experiments (15 min – multiple hours) don't fit Lambda's 15-min limit. AgentCore Runtime is purpose-built for stateful, long-running agents.
- Native LangGraph support — `api/main.py` exposes the same FastAPI surface AgentCore expects (HTTP + SSE).
- Managed memory + identity + observability — replaces the SQLite store with DynamoDB-backed AgentCore memory at deploy time.

## What's included here

- `Dockerfile` — runtime image (Python 3.11, uvicorn, port 8787).
- `iam-policy.json` — minimum IAM policy for the agent's task role.
- AgentCore CDK stub is **not** included in MVP — adding it requires a target account + bedrock-agentcore CDK construct release we want to validate first.

## Required AWS access (task role)

The agent calls these APIs at runtime:

| Service | Action | Why |
|---|---|---|
| FIS | ListExperimentTemplates, GetExperimentTemplate, StartExperiment, GetExperiment, StopExperiment | core orchestration |
| CloudWatch | DescribeAlarms, DescribeAlarmHistory, GetMetricStatistics | baseline + RTO + cascade |
| RDS | DescribeDBClusters | RPO target enumeration (when ENABLE_AURORA_RPO=true) |
| Bedrock | InvokeModel for `claude-opus-4-7` and `claude-haiku-4-5-20251001` (us.anthropic.* IDs in us-east-1) | LLM calls |
| EventBridge | PutEvents (optional, future audit) | not used in MVP |

No `iam:*`, no `ec2:Terminate*`, no `*Delete*Template` — chaos-agent never deletes infra or templates.

## Deploy outline (when you're ready)

1. Build and push image: `docker build -t chaos-agent:0.1 -f infra/Dockerfile . && aws ecr ...`
2. Create the AgentCore Runtime resource pointing at the image and IAM role.
3. Map memory + identity providers in AgentCore (DynamoDB-backed memory replaces local SQLite — `agent/store.py` is the only file that needs swapping).
4. Front with Application Load Balancer + Cognito (or AgentCore's built-in identity).
5. Frontend: build with `npm run build` and host the static bundle on S3 + CloudFront, pointing `/api/*` at the AgentCore endpoint.

> ⚠ This deployment is **not** scaffolded by the MVP. Run it manually after reviewing the agent code and the IAM policy below.
