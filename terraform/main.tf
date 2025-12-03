# GPU Watchdog V5 - Terraform Infrastructure
# Production-grade multi-platform deployment

terraform {
  required_version = ">= 1.0"
  
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.primary_region
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# DynamoDB Table for State Management (V2+)
resource "aws_dynamodb_table" "state" {
  name         = "gpu-watchdog-state-${data.aws_caller_identity.current.account_id}"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "InstanceId"
  
  attribute {
    name = "InstanceId"
    type = "S"
  }
  
  ttl {
    attribute_name = "TTL"
    enabled        = true
  }
  
  point_in_time_recovery {
    enabled = var.enable_point_in_time_recovery
  }
  
  tags = {
    Name        = "GPU Watchdog State"
    Application = "GPU-Watchdog"
    Version     = "5.0"
  }
}

# S3 Bucket for Pricing Cache (V2+)
resource "aws_s3_bucket" "cache" {
  bucket = "gpu-watchdog-cache-${data.aws_caller_identity.current.account_id}"
  
  tags = {
    Name        = "GPU Watchdog Cache"
    Application = "GPU-Watchdog"
    Version     = "5.0"
  }
}

resource "aws_s3_bucket_versioning" "cache" {
  bucket = aws_s3_bucket.cache.id
  
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "cache" {
  bucket = aws_s3_bucket.cache.id
  
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "cache" {
  bucket = aws_s3_bucket.cache.id
  
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Secrets Manager for Webhook (V4+)
resource "aws_secretsmanager_secret" "webhook" {
  name        = "gpu-watchdog/slack-webhook-${data.aws_caller_identity.current.account_id}"
  description = "Slack webhook URL for GPU Watchdog V5 (SOC 2 compliant)"
  
  tags = {
    Name        = "GPU Watchdog Webhook"
    Application = "GPU-Watchdog"
    Version     = "5.0"
  }
}

resource "aws_secretsmanager_secret_version" "webhook" {
  secret_id = aws_secretsmanager_secret.webhook.id
  secret_string = jsonencode({
    webhook_url = var.slack_webhook_url
  })
}

# IAM Role (Conditional - only if not using BYOAR)
resource "aws_iam_role" "lambda" {
  count = var.execution_role_arn == "" ? 1 : 0
  name  = "${var.function_name}-execution-role"
  
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "lambda.amazonaws.com"
      }
    }]
  })
  
  tags = {
    Name        = "GPU Watchdog Lambda Role"
    Application = "GPU-Watchdog"
    Version     = "5.0"
  }
}

# IAM Policy for Lambda
resource "aws_iam_role_policy" "lambda" {
  count = var.execution_role_arn == "" ? 1 : 0
  role  = aws_iam_role.lambda[0].id
  
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:*:*:*"
      },
      {
        Effect = "Allow"
        Action = [
          "ec2:DescribeInstances",
          "ec2:DescribeRegions",
          "ec2:StopInstances"
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "cloudwatch:GetMetricData",
          "cloudwatch:GetMetricStatistics",
          "cloudwatch:PutMetricData"
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem",
          "dynamodb:BatchGetItem",
          "dynamodb:BatchWriteItem",
          "dynamodb:Scan"
        ]
        Resource = aws_dynamodb_table.state.arn
      },
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject"
        ]
        Resource = "${aws_s3_bucket.cache.arn}/*"
      },
      {
        Effect = "Allow"
        Action = [
          "secretsmanager:GetSecretValue"
        ]
        Resource = aws_secretsmanager_secret.webhook.arn
      },
      {
        Effect = "Allow"
        Action = [
          "pricing:GetProducts"
        ]
        Resource = "*"
      }
    ]
  })
}

# Lambda Function
resource "aws_lambda_function" "watchdog" {
  filename         = var.deployment_package
  function_name    = var.function_name
  role            = var.execution_role_arn != "" ? var.execution_role_arn : aws_iam_role.lambda[0].arn
  handler         = "gpu_watchdog.main.lambda_handler"
  source_code_hash = filebase64sha256(var.deployment_package)
  runtime         = "python3.11"
  timeout         = 900
  memory_size     = 512
  
  environment {
    variables = {
      STATE_TABLE_NAME          = aws_dynamodb_table.state.name
      STATE_BUCKET_NAME         = aws_s3_bucket.cache.id
      SLACK_WEBHOOK_SECRET_ARN  = aws_secretsmanager_secret.webhook.arn
      AWS_REGIONS               = var.scan_regions
      CPU_THRESHOLD_PERCENT     = var.cpu_threshold_percent
      NETWORK_THRESHOLD_BYTES   = var.network_threshold_bytes
      EVALUATION_PERIOD_MINUTES = var.evaluation_period_minutes
      AUTO_STOP_ENABLED         = var.auto_stop_enabled
      DRY_RUN_MODE             = var.dry_run_mode
      NOTIFICATION_ENABLED      = var.notification_enabled
      LOG_LEVEL                 = var.log_level
    }
  }
  
  tags = {
    Name        = "GPU Watchdog Function"
    Application = "GPU-Watchdog"
    Version     = "5.0"
  }
}

# CloudWatch Log Group
resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${var.function_name}"
  retention_in_days = var.log_retention_days
  
  tags = {
    Name        = "GPU Watchdog Logs"
    Application = "GPU-Watchdog"
    Version     = "5.0"
  }
}

# EventBridge Scheduler
resource "aws_cloudwatch_event_rule" "schedule" {
  name                = "${var.function_name}-schedule"
  description         = "Trigger GPU Watchdog hourly"
  schedule_expression = var.schedule_expression
  
  tags = {
    Name        = "GPU Watchdog Schedule"
    Application = "GPU-Watchdog"
    Version     = "5.0"
  }
}

resource "aws_cloudwatch_event_target" "lambda" {
  rule      = aws_cloudwatch_event_rule.schedule.name
  target_id = "TriggerGPUWatchdog"
  arn       = aws_lambda_function.watchdog.arn
}

resource "aws_lambda_permission" "eventbridge" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.watchdog.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.schedule.arn
}

# CloudWatch Dashboard (V4+)
resource "aws_cloudwatch_dashboard" "executive" {
  dashboard_name = "GPU-Watchdog-Executive"
  
  dashboard_body = jsonencode({
    widgets = [
      {
        type = "text"
        width = 24
        height = 2
        properties = {
          markdown = "# GPU Watchdog Enterprise\\n**Version**: 5.0 (Universal)\\n**Region**: ${data.aws_region.current.name}\\n**Account**: ${data.aws_caller_identity.current.account_id}"
        }
      },
      {
        type = "metric"
        width = 12
        height = 6
        properties = {
          metrics = [
            ["GPUWatchdog", "IdleInstancesCount", { stat = "Average", label = "Idle Instances" }]
          ]
          period = 3600
          stat   = "Average"
          region = var.primary_region
          title  = "Idle Instances Detected"
          yAxis = {
            left = {
              min = 0
            }
          }
        }
      },
      {
        type = "metric"
        width = 12
        height = 6
        properties = {
          metrics = [
            ["GPUWatchdog", "EstimatedDailyWaste", { stat = "Sum", label = "Daily Waste ($)" }]
          ]
          period = 3600
          stat   = "Sum"
          region = var.primary_region
          title  = "Estimated Daily Waste ($)"
          yAxis = {
            left = {
              min = 0
            }
          }
        }
      },
      {
        type = "metric"
        width = 12
        height = 6
        properties = {
          metrics = [
            ["GPUWatchdog", "InstancesStopped", { stat = "Sum", label = "Stopped", color = "#2ca02c" }],
            [".", "InstancesSkipped", { stat = "Sum", label = "Skipped", color = "#ff7f0e" }]
          ]
          period = 3600
          stat   = "Sum"
          region = var.primary_region
          title  = "Auto-Stop Actions"
          yAxis = {
            left = {
              min = 0
            }
          }
        }
      },
      {
        type = "log"
        width = 12
        height = 6
        properties = {
          query   = "SOURCE '/aws/lambda/${var.function_name}'\n| fields @timestamp, @message\n| filter @message like /idle/\n| sort @timestamp desc\n| limit 20"
          region  = var.primary_region
          title   = "Recent Idle Detections"
        }
      }
    ]
  })
}
