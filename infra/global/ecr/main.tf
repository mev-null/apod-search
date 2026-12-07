provider "aws" {
  region = "ap-southeast-2"

  default_tags {
    tags = {
      Project     = "apod-search"
      Environment = "global"
      ManagedBy   = "terraform"
    }
  }
}

resource "aws_ecr_repository" "api" {
  name = "apod-search-api"

  # Tags are commit SHAs, so a tag always names the image built from that commit.
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "api" {
  repository = aws_ecr_repository.api.name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Expire untagged images after a day"
        selection = {
          tagStatus   = "untagged"
          countType   = "sinceImagePushed"
          countUnit   = "days"
          countNumber = 1
        }
        action = { type = "expire" }
      },
      {
        rulePriority = 2
        description  = "Keep the ${var.images_to_keep} most recent images"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = var.images_to_keep
        }
        action = { type = "expire" }
      },
    ]
  })
}

terraform {
  backend "s3" {
    key = "global/ecr/terraform.tfstate"
  }
}
