variable "identifier" {
  description = "The name of the RDS instance"
  type        = string
}

variable "skip_final_snapshot" {
  description = "Whether to delete the instance without taking a final snapshot"
  type        = bool
}
