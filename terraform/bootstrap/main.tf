# GPU Watchdog V6 - Terraform State Infrastructure Bootstrap
# 
# PURPOSE: Provision the S3 bucket and DynamoDB table for remote Terraform state.
# RUN THIS ONCE before deploying main infrastructure.
#
# USAGE:
#   cd terraform/bootstrap
#   terraform init
#   terraform apply
#   terraform output -raw backend_config_file > ../backend.hcl
#   cd ..
#   terraform init -backend-config=backend.hcl

terraform {
  required_version = ">= 1.0"
  
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
  
  # Bootstrap uses LOCAL state (chicken-and-egg problem)
  # After bootstrap, main infrastructure uses REMOTE state
}

provider "aws" {
  region = var.region
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# S3 Bucket for Terraform State Storage
resource "aws_s3_bucket" "terraform_state" {
  bucket = "gpu-watchdog-terraform-state-${data.aws_caller_identity.current.account_id}"
  
  tags = {
    Name        = "GPU Watchdog Terraform State"
    Purpose     = "Remote state storage"
    ManagedBy   = "Terraform Bootstrap"
    Application = "GPU-Watchdog"
  }
  
  lifecycle {
    prevent_destroy = true
  }
}

# Enable versioning for state rollback
resource "aws_s3_bucket_versioning" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id
  
  versioning_configuration {
    status = "Enabled"
  }
}

# Encrypt state at rest
resource "aws_s3_bucket_server_side_encryption_configuration" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id
  
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Block all public access
resource "aws_s3_bucket_public_access_block" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id
  
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# DynamoDB Table for State Locking
resource "aws_dynamodb_table" "terraform_locks" {
  name         = "gpu-watchdog-terraform-locks"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "LockID"
  
  attribute {
    name = "LockID"
    type = "S"
  }
  
  tags = {
    Name        = "GPU Watchdog Terraform Locks"
    Purpose     = "State locking"
    ManagedBy   = "Terraform Bootstrap"
    Application = "GPU-Watchdog"
  }
  
  lifecycle {
    prevent_destroy = true
  }
}
