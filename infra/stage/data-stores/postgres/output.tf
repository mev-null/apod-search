output "address" {
  value       = aws_db_instance.postgres.address
  description = "Connect to the database at this endpoint"
}

output "port" {
  value       = aws_db_instance.postgres.port
  description = "The port the database is listening on"
}

output "master_user_secret_arn" {
  value       = aws_db_instance.postgres.master_user_secret[0].secret_arn
  description = "The ARN of the Secrets Manager secret that holds the master user's credentials"
}
