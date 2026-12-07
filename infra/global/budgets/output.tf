output "budget_name" {
  value       = aws_budgets_budget.monthly_cost.name
  description = "The name of the monthly cost budget"
}
