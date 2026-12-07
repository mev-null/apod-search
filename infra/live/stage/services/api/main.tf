provider "aws" {
  region = "ap-northeast-1"
}

module "api" {
  source = "../../../../modules/services/api"

  cluster_name = "apod-search-stage-api"

  db_remote_state_bucket = "apod-search-tfstate-35b351"
  db_remote_state_key    = "stage/data-stores/postgres/terraform.tfstate"
}

terraform {
  backend "s3" {
    key = "stage/services/api/terraform.tfstate"
  }
}
