provider "aws" {
  region = "ap-northeast-1"
}

module "api" {
  source = "../../../../modules/services/api"

  cluster_name = "apod-search-prod-api"

  db_remote_state_bucket = "apod-search-tfstate-35b351"
  db_remote_state_key    = "prod/data-stores/postgres/terraform.tfstate"
}

terraform {
  backend "s3" {
    key = "prod/services/api/terraform.tfstate"
  }
}
