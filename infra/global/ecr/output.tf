output "repository_url" {
  value       = aws_ecr_repository.api.repository_url
  description = "The URL to tag and push the api image to"
}
