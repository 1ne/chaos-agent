locals {
  image = var.container_image != "" ? var.container_image : "${aws_ecr_repository.this.repository_url}:latest"
}

resource "aws_cloudwatch_log_group" "service" {
  name              = "/ecs/${var.name_prefix}"
  retention_in_days = 30
  tags              = var.tags
}

resource "aws_ecs_cluster" "this" {
  name = var.name_prefix
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
  tags = var.tags
}

resource "aws_ecs_task_definition" "this" {
  family                   = var.name_prefix
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = var.task_cpu
  memory                   = var.task_memory
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn

  container_definitions = jsonencode([
    {
      name      = "chaos-agent"
      image     = local.image
      essential = true
      portMappings = [{
        containerPort = 8787
        protocol      = "tcp"
      }]
      environment = [
        { name = "AWS_REGION", value = var.aws_region },
        { name = "STORE_BACKEND", value = "dynamodb" },
        { name = "DYNAMODB_TABLE", value = aws_dynamodb_table.runs.name },
        { name = "REPORT_BUCKET", value = aws_s3_bucket.reports.bucket },
        { name = "PLANNER_MODEL_ID", value = var.planner_model_id },
        { name = "ANALYZER_MODEL_ID", value = var.analyzer_model_id },
        { name = "OBSERVER_MODEL_ID", value = var.observer_model_id },
        { name = "API_HOST", value = "0.0.0.0" },
        { name = "API_PORT", value = "8787" },
        # Same-origin in the deployed setup (SPA + API served by one task behind the ALB).
        { name = "FRONTEND_ORIGIN", value = "http://${aws_lb.this.dns_name}" },
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.service.name
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = "chaos-agent"
        }
      }
      healthCheck = {
        command     = ["CMD-SHELL", "python -c \"import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8787/health').status==200 else 1)\""]
        interval    = 30
        timeout     = 5
        retries     = 3
        startPeriod = 30
      }
    }
  ])

  tags = var.tags
}

resource "aws_ecs_service" "this" {
  name            = var.name_prefix
  cluster         = aws_ecs_cluster.this.id
  task_definition = aws_ecs_task_definition.this.arn
  desired_count   = var.desired_count
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = aws_subnet.public[*].id
    security_groups  = [aws_security_group.service.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.this.arn
    container_name   = "chaos-agent"
    container_port   = 8787
  }

  depends_on = [aws_lb_listener.http]
  tags       = var.tags
}
