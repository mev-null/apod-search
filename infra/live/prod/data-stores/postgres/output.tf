output "address" {
  value       = module.postgres.address
  description = "Connect to the database at this endpoint"
}

output "port" {
  value       = module.postgres.port
  description = "The port the database is listening on"
}

output "db_name" {
  value       = module.postgres.db_name
  description = "The name of the database the application uses"
}

output "master_user_secret_arn" {
  value       = module.postgres.master_user_secret_arn
  description = "The ARN of the Secrets Manager secret that holds the master user's credentials"
}
