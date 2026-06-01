# chaos-agent — Terraform deployment (ECS Fargate + ALB)

Provisions everything needed to run chaos-agent on AWS:

- VPC with two public subnets + internet gateway
- Application Load Balancer (HTTP :80) → Fargate service (:8787)
- ECS Fargate cluster + service + task definition
- DynamoDB table for run state (`by_phase` GSI)
- Private, encrypted S3 bucket for HTML reports
- ECR repository for the image
- Least-privilege task IAM role (FIS start/stop, CloudWatch read, RDS read, Bedrock invoke, scoped DynamoDB + S3)

> The agent **starts and stops** FIS experiments and **reads** telemetry. It never deletes
> infrastructure or experiment templates. Review `iam.tf` before applying.

## Deploy

```bash
cd infra/terraform
terraform init
terraform apply                      # creates ECR + everything else

# Build & push the image to the ECR repo from terraform output
REPO=$(terraform output -raw ecr_repository_url)
REGION=$(terraform output -raw aws_region 2>/dev/null || echo us-east-1)
aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "${REPO%/*}"
docker build -t "$REPO:latest" -f ../Dockerfile ..
docker push "$REPO:latest"

# Roll the service onto the freshly pushed image
aws ecs update-service --cluster "$(terraform output -raw ecs_cluster)" \
  --service chaos-agent --force-new-deployment --region "$REGION"

echo "Open: $(terraform output -raw alb_url)"
```

## Notes / hardening

- **HTTP only by default.** Add an ACM cert + HTTPS listener and put Cognito (or your IdP)
  in front before exposing this beyond a demo. Restrict `allowed_cidr`.
- **Public-subnet tasks** avoid NAT cost. For production, move tasks to private subnets
  with a NAT gateway or VPC endpoints.
- **Remote state** is not configured — wire up an S3 backend for team use.
- Destroy with `terraform destroy` (the S3 report bucket must be emptied first).
