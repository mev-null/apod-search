resource "aws_db_instance" "postgres" {
  identifier          = var.identifier
  engine              = "postgres"
  engine_version      = "16"
  allocated_storage   = 20
  instance_class      = "db.t4g.micro"
  skip_final_snapshot = var.skip_final_snapshot
  db_name             = "apod"

  username                    = "apod"
  manage_master_user_password = true

  final_snapshot_identifier = "${var.identifier}-final"
}
