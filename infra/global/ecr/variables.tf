variable "images_to_keep" {
  description = "Number of most recent images kept for rollback; older ones are expired"
  type        = number
  default     = 5
}
