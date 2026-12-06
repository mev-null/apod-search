provider "aws" {
  region = "ap-southeast-2"

  default_tags {
    tags = {
      Project     = "apod-search"
      Environment = "stage"
      ManagedBy   = "terraform"
    }
  }
}

locals {
  name_prefix = "apod-search-stage"
}

resource "aws_db_instance" "postgres" {
  identifier          = "${local.name_prefix}-postgres"
  engine              = "postgres"
  engine_version      = "16"
  allocated_storage   = 20
  instance_class      = "db.t4g.micro"
  skip_final_snapshot = true
  db_name             = "apod"

  username                    = var.db_username
  manage_master_user_password = true
}

terraform {
  backend "s3" {
    key = "stage/data-stores/postgres/terraform.tfstate"
  }
}
