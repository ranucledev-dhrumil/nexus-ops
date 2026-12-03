resource "aws_secretsmanager_secret" "nvidia_api_key" {
  name                    = "${var.project_name}/${var.environment}/nvidia_api_key"
  recovery_window_in_days = 7
}

resource "aws_secretsmanager_secret" "litellm_master_key" {
  name                    = "${var.project_name}/${var.environment}/litellm_master_key"
  recovery_window_in_days = 7
}

resource "aws_secretsmanager_secret" "jwt_secret" {
  name                    = "${var.project_name}/${var.environment}/jwt_secret"
  recovery_window_in_days = 7
}

resource "aws_secretsmanager_secret" "nexusops_db_credentials" {
  name                    = "${var.project_name}/${var.environment}/nexusops_db_credentials"
  recovery_window_in_days = 7
}

resource "aws_secretsmanager_secret" "erp_db_credentials" {
  name                    = "${var.project_name}/${var.environment}/erp_db_credentials"
  recovery_window_in_days = 7
}
