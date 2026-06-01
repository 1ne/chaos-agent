terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.40.0"
    }
  }

  # Remote state is intentionally not configured here. Configure a backend
  # (e.g. S3 + DynamoDB lock) out-of-band for shared/team use:
  #   terraform init -backend-config=...
}

provider "aws" {
  region = var.aws_region
}
