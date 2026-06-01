data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# --- Execution role: lets ECS pull the image and write logs ---
resource "aws_iam_role" "execution" {
  name = "${var.name_prefix}-execution"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
  tags = var.tags
}

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# --- Task role: the agent's runtime permissions ---
resource "aws_iam_role" "task" {
  name = "${var.name_prefix}-task"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
  tags = var.tags
}

# Mirrors infra/iam-policy.json (FIS read+start/stop, CloudWatch read, RDS read,
# Bedrock invoke, scoped PassRole) and adds the DynamoDB table + S3 report bucket.
resource "aws_iam_role_policy" "task" {
  name = "${var.name_prefix}-task"
  role = aws_iam_role.task.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "FISReadAndStart"
        Effect = "Allow"
        Action = [
          "fis:ListExperimentTemplates",
          "fis:GetExperimentTemplate",
          "fis:ListExperiments",
          "fis:GetExperiment",
          "fis:StartExperiment",
          "fis:StopExperiment",
          "fis:ListActions",
        ]
        Resource = "*"
      },
      {
        Sid    = "CloudWatchReadOnly"
        Effect = "Allow"
        Action = [
          "cloudwatch:DescribeAlarms",
          "cloudwatch:DescribeAlarmHistory",
          "cloudwatch:GetMetricStatistics",
          "cloudwatch:GetMetricData",
        ]
        Resource = "*"
      },
      {
        Sid      = "RDSReadOnlyForRPO"
        Effect   = "Allow"
        Action   = ["rds:DescribeDBClusters", "rds:DescribeDBInstances"]
        Resource = "*"
      },
      {
        Sid    = "BedrockInvoke"
        Effect = "Allow"
        Action = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
        Resource = [
          "arn:aws:bedrock:*::foundation-model/anthropic.claude-opus-4-7*",
          "arn:aws:bedrock:*::foundation-model/anthropic.claude-haiku-4-5-*",
          "arn:aws:bedrock:*:${data.aws_caller_identity.current.account_id}:inference-profile/us.anthropic.claude-opus-4-7*",
          "arn:aws:bedrock:*:${data.aws_caller_identity.current.account_id}:inference-profile/us.anthropic.claude-haiku-4-5-*",
        ]
      },
      {
        Sid      = "PassRoleForFISIfNeeded"
        Effect   = "Allow"
        Action   = "iam:PassRole"
        Resource = "*"
        Condition = {
          StringEquals = { "iam:PassedToService" = "fis.amazonaws.com" }
        }
      },
      {
        Sid    = "StateStore"
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:Query",
        ]
        Resource = [
          aws_dynamodb_table.runs.arn,
          "${aws_dynamodb_table.runs.arn}/index/*",
        ]
      },
      {
        Sid      = "ReportBucket"
        Effect   = "Allow"
        Action   = ["s3:PutObject", "s3:GetObject"]
        Resource = "${aws_s3_bucket.reports.arn}/*"
      },
    ]
  })
}
