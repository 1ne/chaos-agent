#!/usr/bin/env node
import * as cdk from "aws-cdk-lib";
import { ChaosAgentStack } from "../lib/chaos-agent-stack";

const app = new cdk.App();

new ChaosAgentStack(app, "ChaosAgentStack", {
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION ?? "us-east-1",
  },
  description: "chaos-agent — LangGraph FIS chaos-engineering agent on ECS Fargate",
});
