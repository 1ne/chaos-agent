import * as path from "path";
import * as cdk from "aws-cdk-lib";
import { Construct } from "constructs";
import * as ec2 from "aws-cdk-lib/aws-ec2";
import * as ecs from "aws-cdk-lib/aws-ecs";
import * as ecsPatterns from "aws-cdk-lib/aws-ecs-patterns";
import * as ecrAssets from "aws-cdk-lib/aws-ecr-assets";
import * as dynamodb from "aws-cdk-lib/aws-dynamodb";
import * as s3 from "aws-cdk-lib/aws-s3";
import * as iam from "aws-cdk-lib/aws-iam";
import * as logs from "aws-cdk-lib/aws-logs";

/**
 * Mirrors infra/terraform: an ECS Fargate service behind a public ALB, with a
 * DynamoDB run store, a private S3 report bucket, and a least-privilege task role.
 *
 * The container image is built from the repo root using infra/Dockerfile (multi-stage:
 * builds the React frontend, then the Python API that serves it).
 */
export class ChaosAgentStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    const namePrefix = "chaos-agent";
    const repoRoot = path.join(__dirname, "..", "..", "..");

    // --- Run state store ---
    const table = new dynamodb.Table(this, "RunsTable", {
      tableName: `${namePrefix}-runs`,
      partitionKey: { name: "run_id", type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      pointInTimeRecovery: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });
    table.addGlobalSecondaryIndex({
      indexName: "by_phase",
      partitionKey: { name: "gsi_pk", type: dynamodb.AttributeType.STRING },
      sortKey: { name: "requested_at", type: dynamodb.AttributeType.STRING },
      projectionType: dynamodb.ProjectionType.ALL,
    });

    // --- Report bucket (private, encrypted) ---
    const reports = new s3.Bucket(this, "ReportsBucket", {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // --- Container image (multi-stage build from repo root) ---
    const image = new ecrAssets.DockerImageAsset(this, "Image", {
      directory: repoRoot,
      file: path.join("infra", "Dockerfile"),
      platform: ecrAssets.Platform.LINUX_AMD64,
    });

    // --- Networking + cluster ---
    const vpc = new ec2.Vpc(this, "Vpc", {
      maxAzs: 2,
      natGateways: 0, // public-subnet tasks; no NAT cost (see Terraform README for prod notes)
    });
    const cluster = new ecs.Cluster(this, "Cluster", {
      vpc,
      clusterName: namePrefix,
      containerInsightsV2: ecs.ContainerInsights.ENABLED,
    });

    // --- Task role: the agent's runtime permissions ---
    const taskRole = new iam.Role(this, "TaskRole", {
      assumedBy: new iam.ServicePrincipal("ecs-tasks.amazonaws.com"),
    });
    taskRole.addToPolicy(
      new iam.PolicyStatement({
        sid: "FISReadAndStart",
        actions: [
          "fis:ListExperimentTemplates",
          "fis:GetExperimentTemplate",
          "fis:ListExperiments",
          "fis:GetExperiment",
          "fis:StartExperiment",
          "fis:StopExperiment",
          "fis:ListActions",
        ],
        resources: ["*"],
      }),
    );
    taskRole.addToPolicy(
      new iam.PolicyStatement({
        sid: "CloudWatchReadOnly",
        actions: [
          "cloudwatch:DescribeAlarms",
          "cloudwatch:DescribeAlarmHistory",
          "cloudwatch:GetMetricStatistics",
          "cloudwatch:GetMetricData",
        ],
        resources: ["*"],
      }),
    );
    taskRole.addToPolicy(
      new iam.PolicyStatement({
        sid: "RDSReadOnlyForRPO",
        actions: ["rds:DescribeDBClusters", "rds:DescribeDBInstances"],
        resources: ["*"],
      }),
    );
    taskRole.addToPolicy(
      new iam.PolicyStatement({
        sid: "BedrockInvoke",
        actions: ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
        resources: [
          "arn:aws:bedrock:*::foundation-model/anthropic.claude-opus-4-7*",
          "arn:aws:bedrock:*::foundation-model/anthropic.claude-haiku-4-5-*",
          `arn:aws:bedrock:*:${this.account}:inference-profile/us.anthropic.claude-opus-4-7*`,
          `arn:aws:bedrock:*:${this.account}:inference-profile/us.anthropic.claude-haiku-4-5-*`,
        ],
      }),
    );
    taskRole.addToPolicy(
      new iam.PolicyStatement({
        sid: "PassRoleForFISIfNeeded",
        actions: ["iam:PassRole"],
        resources: ["*"],
        conditions: { StringEquals: { "iam:PassedToService": "fis.amazonaws.com" } },
      }),
    );
    table.grantReadWriteData(taskRole);
    reports.grantReadWrite(taskRole);

    // --- Fargate service behind a public ALB ---
    const service = new ecsPatterns.ApplicationLoadBalancedFargateService(this, "Service", {
      cluster,
      serviceName: namePrefix,
      cpu: 512,
      memoryLimitMiB: 1024,
      desiredCount: 1,
      publicLoadBalancer: true,
      assignPublicIp: true,
      taskSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      taskImageOptions: {
        image: ecs.ContainerImage.fromDockerImageAsset(image),
        containerPort: 8787,
        taskRole,
        logDriver: ecs.LogDrivers.awsLogs({
          streamPrefix: "chaos-agent",
          logRetention: logs.RetentionDays.ONE_MONTH,
        }),
        environment: {
          AWS_REGION: this.region,
          STORE_BACKEND: "dynamodb",
          DYNAMODB_TABLE: table.tableName,
          REPORT_BUCKET: reports.bucketName,
          PLANNER_MODEL_ID: "us.anthropic.claude-opus-4-7",
          ANALYZER_MODEL_ID: "us.anthropic.claude-opus-4-7",
          OBSERVER_MODEL_ID: "us.anthropic.claude-haiku-4-5-20251001",
          API_HOST: "0.0.0.0",
          API_PORT: "8787",
        },
      },
    });

    service.targetGroup.configureHealthCheck({ path: "/health", healthyHttpCodes: "200" });

    // Same-origin: the SPA and API are served by the same task behind the ALB.
    service.taskDefinition.defaultContainer?.addEnvironment(
      "FRONTEND_ORIGIN",
      `http://${service.loadBalancer.loadBalancerDnsName}`,
    );

    new cdk.CfnOutput(this, "AlbUrl", {
      value: `http://${service.loadBalancer.loadBalancerDnsName}`,
      description: "chaos-agent UI + API",
    });
    new cdk.CfnOutput(this, "ReportBucket", { value: reports.bucketName });
    new cdk.CfnOutput(this, "RunsTable", { value: table.tableName });
  }
}
