variable "monthly_limit_usd" {
  description = "Monthly usage, before credits, above which notifications are sent"
  type        = string
  default     = "35"
}

variable "notification_emails" {
  description = "Email addresses that receive the budget notifications"
  type        = list(string)
}
