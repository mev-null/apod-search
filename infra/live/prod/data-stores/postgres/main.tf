provider "aws" {
  region = "ap-southeast-2"

  default_tags {
    tags = {
      Project     = "apod-search"
      Environment = "prod"
      ManagedBy   = "terraform"
    }
  }
}

module "postgres" {
  source = "../../../../modules/data-stores/postgres"

  identifier = "apod-search-prod-postgres"

  skip_final_snapshot = false
}

terraform {
  backend "s3" {
    key = "prod/data-stores/postgres/terraform.tfstate"
  }
}
