provider "aws" {
  region = "ap-northeast-1"

  default_tags {
    tags = {
      Project     = "apod-search"
      Environment = "stage"
      ManagedBy   = "terraform"
    }
  }
}

module "postgres" {
  source = "../../../../modules/data-stores/postgres"

  identifier = "apod-search-stage-postgres"

  skip_final_snapshot = true
}

terraform {
  backend "s3" {
    key = "stage/data-stores/postgres/terraform.tfstate"
  }
}
