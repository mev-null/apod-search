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

# Measures usage before credits are applied, so the alerts track how fast the
# Free Tier credits are being spent rather than what is billed after them.
resource "aws_budgets_budget" "monthly_cost" {
  name         = "apod-search-monthly-cost"
  budget_type  = "COST"
  limit_amount = var.monthly_limit_usd
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_types {
    include_credit = false
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 50
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = var.notification_emails
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = var.notification_emails
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = var.notification_emails
  }
}

terraform {
  backend "s3" {
    key = "global/budgets/terraform.tfstate"
  }
}
