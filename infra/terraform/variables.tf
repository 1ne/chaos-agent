variable "aws_region" {
  description = "AWS region to deploy into."
  type        = string
  default     = "us-east-1"
}

variable "name_prefix" {
  description = "Prefix for all resource names."
  type        = string
  default     = "chaos-agent"
}

variable "container_image" {
  description = "Full image URI (e.g. <acct>.dkr.ecr.<region>.amazonaws.com/chaos-agent:0.1). If empty, the bundled ECR repo URL with the :latest tag is used."
  type        = string
  default     = ""
}

variable "desired_count" {
  description = "Number of Fargate tasks to run."
  type        = number
  default     = 1
}

variable "task_cpu" {
  description = "Fargate task CPU units."
  type        = number
  default     = 512
}

variable "task_memory" {
  description = "Fargate task memory (MiB)."
  type        = number
  default     = 1024
}

variable "planner_model_id" {
  type    = string
  default = "us.anthropic.claude-opus-4-7"
}

variable "analyzer_model_id" {
  type    = string
  default = "us.anthropic.claude-opus-4-7"
}

variable "observer_model_id" {
  type    = string
  default = "us.anthropic.claude-haiku-4-5-20251001"
}

variable "allowed_cidr" {
  description = "CIDR allowed to reach the ALB. Defaults to anywhere; tighten for real use."
  type        = string
  default     = "0.0.0.0/0"
}

variable "tags" {
  description = "Tags applied to all resources."
  type        = map(string)
  default = {
    Project = "chaos-agent"
  }
}
