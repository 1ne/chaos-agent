output "alb_url" {
  description = "Public URL for the chaos-agent UI + API."
  value       = "http://${aws_lb.this.dns_name}"
}

output "ecr_repository_url" {
  description = "Push the container image here."
  value       = aws_ecr_repository.this.repository_url
}

output "dynamodb_table" {
  value = aws_dynamodb_table.runs.name
}

output "report_bucket" {
  value = aws_s3_bucket.reports.bucket
}

output "ecs_cluster" {
  value = aws_ecs_cluster.this.name
}

output "task_role_arn" {
  value = aws_iam_role.task.arn
}
