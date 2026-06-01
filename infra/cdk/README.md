# chaos-agent — CDK deployment (ECS Fargate + ALB)

TypeScript CDK equivalent of `infra/terraform`. Builds the container image from
`infra/Dockerfile` as a CDK asset (frontend + API), pushes it to CDK's bootstrap ECR,
and deploys an ALB-fronted Fargate service with a DynamoDB run store, a private S3
report bucket, and a least-privilege task role.

## Deploy

```bash
cd infra/cdk
npm install
npx cdk bootstrap            # once per account/region
npx cdk deploy

# Output "AlbUrl" is the UI + API endpoint.
```

Requires Docker running locally (the image is built during `cdk deploy`).

## Notes

- Same hardening caveats as the Terraform stack: HTTP-only ALB, public-subnet tasks
  (no NAT). Add an HTTPS listener + Cognito and move tasks to private subnets for prod.
- `removalPolicy: DESTROY` + `autoDeleteObjects` on the report bucket so `cdk destroy`
  tears everything down cleanly. Change for production.
