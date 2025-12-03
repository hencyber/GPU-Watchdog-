# GPU Watchdog V5 - Terraform Outputs
# Important resource identifiers and URLs

output "lambda_function_arn" {
  description = "ARN of the GPU Watchdog Lambda function"
  value       = aws_lambda_function.watchdog.arn
}

output "lambda_function_name" {
  description = "Name of the GPU Watchdog Lambda function"
  value       = aws_lambda_function.watchdog.function_name
}

output "dynamodb_table_name" {
  description = "Name of the DynamoDB state table"
  value       = aws_dynamodb_table.state.name
}

output "s3_cache_bucket" {
  description = "Name of the S3 pricing cache bucket"
  value       = aws_s3_bucket.cache.id
}

output "secret_arn" {
  description = "ARN of the Secrets Manager secret for Slack webhook"
  value       = aws_secretsmanager_secret.webhook.arn
}

output "cloudwatch_dashboard_url" {
  description = "URL to the CloudWatch Executive Dashboard"
  value       = "https://console.aws.amazon.com/cloudwatch/home?region=${var.primary_region}#dashboards:name=${aws_cloudwatch_dashboard.executive.dashboard_name}"
}

output "execution_role_arn" {
  description = "ARN of the Lambda execution role (if created)"
  value       = var.execution_role_arn != "" ? var.execution_role_arn : aws_iam_role.lambda[0].arn
}

output "deployment_mode" {
  description = "Deployment mode (byoar or managed)"
  value       = var.execution_role_arn != "" ? "byoar" : "managed"
}

output "eventbridge_rule_name" {
  description = "Name of the EventBridge schedule rule"
  value       = aws_cloudwatch_event_rule.schedule.name
}

output "log_group_name" {
  description = "Name of the CloudWatch Log Group"
  value       = aws_cloudwatch_log_group.lambda.name
}
