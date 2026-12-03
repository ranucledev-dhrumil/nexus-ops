variable "aws_region" {
  description = "AWS region for NexusOps deployment"
  type        = string
  default     = "ap-south-1"
}

variable "environment" {
  description = "Deployment environment name"
  type        = string
  default     = "staging"
}

variable "project_name" {
  description = "Project prefix for AWS resource names"
  type        = string
  default     = "nexusops"
}

variable "vpc_cidr" {
  description = "CIDR block for the NexusOps VPC"
  type        = string
  default     = "10.20.0.0/16"
}

variable "api_image" {
  description = "Container image URI for the NexusOps FastAPI service"
  type        = string
  default     = "nexusops/api:latest"
}

variable "web_image" {
  description = "Container image URI for the NexusOps Web UI"
  type        = string
  default     = "nexusops/web:latest"
}

variable "litellm_image" {
  description = "Container image URI for the LiteLLM proxy"
  type        = string
  default     = "ghcr.io/berriai/litellm:main-latest"
}

variable "db_instance_class" {
  description = "RDS PostgreSQL instance class"
  type        = string
  default     = "db.t4g.micro"
}
