resource "aws_db_subnet_group" "private" {
  name       = "${var.project_name}-${var.environment}-db-subnets"
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_db_instance" "nexusops" {
  identifier                  = "${var.project_name}-${var.environment}-platform-db"
  engine                      = "postgres"
  engine_version              = "16.4"
  instance_class              = var.db_instance_class
  allocated_storage           = 20
  storage_encrypted           = true
  publicly_accessible         = false
  db_name                     = "nexusops"
  username                    = "nexusops"
  manage_master_user_password = true
  db_subnet_group_name        = aws_db_subnet_group.private.name
  vpc_security_group_ids      = [aws_security_group.rds.id]
  skip_final_snapshot         = true
}

resource "aws_db_instance" "legacy_erp" {
  identifier                  = "${var.project_name}-${var.environment}-legacy-erp-db"
  engine                      = "postgres"
  engine_version              = "16.4"
  instance_class              = var.db_instance_class
  allocated_storage           = 20
  storage_encrypted           = true
  publicly_accessible         = false
  db_name                     = "legacy_erp"
  username                    = "erp_user"
  manage_master_user_password = true
  db_subnet_group_name        = aws_db_subnet_group.private.name
  vpc_security_group_ids      = [aws_security_group.rds.id]
  skip_final_snapshot         = true
}
