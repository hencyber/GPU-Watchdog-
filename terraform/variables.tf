# GPU Watchdog V5 - Terraform Variables
# Configuration inputs for universal deployment

variable "primary_region" {
  description = "Primary AWS region for deployment"
  type        = string
  default     = "us-east-1"
}

variable "function_name" {
  description = "Lambda function name"
  type        = string
  default     = "gpu-watchdog"
}

variable "execution_role_arn" {
  description = "Existing IAM role ARN for BYOAR (Bring Your Own Role). Leave empty to create new role."
  type        = string
  default     = ""
  
  validation {
    condition     = var.execution_role_arn == "" || can(regex("^arn:aws:iam::[0-9]{12}:role/", var.execution_role_arn))
    error_message = "execution_role_arn must be empty or a valid IAM role ARN"
  }
}

variable "deployment_package" {
  description = "Path to Lambda deployment ZIP file"
  type        = string
  default     = "../deployment.zip"
}

variable "slack_webhook_url" {
  description = "Slack webhook URL for notifications"
  type        = string
  sensitive   = true
}

variable "scan_regions" {
  description = "Comma-separated list of AWS regions to scan for idle instances"
  type        = string
  default     = "us-east-1,us-west-2"
}

variable "cpu_threshold_percent" {
  description = "CPU utilization threshold (%) for idle classification"
  type        = string
  default     = "5.0"
}

variable "network_threshold_bytes" {
  description = "Network I/O threshold (bytes) for idle classification"
  type        = string
  default     = "50000000"
}

variable "evaluation_period_minutes" {
  description = "Time window (minutes) for metrics evaluation"
  type        = string
  default     = "60"
}

variable "auto_stop_enabled" {
  description = "Enable automatic stopping of idle instances"
  type        = string
  default     = "false"
}

variable "dry_run_mode" {
  description = "Dry-run mode (alerts only, no actions)"
  type        = string
  default     = "true"
}

variable "notification_enabled" {
  description = "Enable Slack notifications"
  type        = string
  default     = "true"
}

variable "log_level" {
  description = "Logging level (DEBUG, INFO, WARNING, ERROR)"
  type        = string
  default     = "INFO"
}

variable "schedule_expression" {
  description = "EventBridge schedule expression (cron or rate)"
  type        = string
  default     = "rate(1 hour)"
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention in days"
  type        = number
  default     = 30
}

variable "enable_point_in_time_recovery" {
  description = "Enable Point-in-Time Recovery for DynamoDB table"
  type        = bool
  default     = true
}
