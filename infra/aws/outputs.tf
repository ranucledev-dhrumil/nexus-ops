output "vpc_id" {
  description = "VPC ID"
  value       = aws_vpc.main.id
}

output "alb_dns_name" {
  description = "Public Application Load Balancer DNS name"
  value       = aws_lb.main.dns_name
}

output "nexusops_db_endpoint" {
  description = "Private RDS endpoint for the NexusOps platform database"
  value       = aws_db_instance.nexusops.endpoint
}

output "erp_db_endpoint" {
  description = "Private RDS endpoint for the legacy ERP database"
  value       = aws_db_instance.legacy_erp.endpoint
}
