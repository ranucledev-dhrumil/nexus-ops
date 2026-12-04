# NexusOps Cloud & Local Deployment Guide

## 1. Local Full Stack (One-Command Docker Compose)

Ensure `.env` is populated from `.env.example` (with your `LLM_PROVIDER_API_KEY`), then run:

```bash
docker compose -f infra/docker-compose.yml up --build
```

- **Web Dashboard:** `http://localhost:3001`
- **FastAPI Governance API:** `http://localhost:8000/docs`
- **Keycloak SSO:** `http://localhost:8080` (realm `nexusops`)
- **Databases (`postgres`, `erp_postgres`):** Isolated on `private_net` (`internal: true`) with no host ports exposed.

## 2. AWS Deployment (Terraform: VPC, ECS Fargate, RDS, Secrets Manager, ALB)

### Offline Validation

```bash
cd infra/aws
terraform init -backend=false
terraform validate
```

### Provisioning

1. Push built `api` and `web` images to ECR and pass `-var api_image=... -var web_image=...`.
2. Run `terraform plan` and `terraform apply`.
3. Populate the created AWS Secrets Manager secrets (`llm_provider_api_key`, `litellm_master_key`, `jwt_secret`, and DB credentials) before starting ECS tasks.
