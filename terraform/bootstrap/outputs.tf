# GPU Watchdog V6 - Bootstrap Outputs

output "state_bucket_name" {
  description = "Name of the S3 bucket for Terraform state"
  value       = aws_s3_bucket.terraform_state.id
}

output "state_bucket_arn" {
  description = "ARN of the S3 bucket for Terraform state"
  value       = aws_s3_bucket.terraform_state.arn
}

output "lock_table_name" {
  description = "Name of the DynamoDB table for state locking"
  value       = aws_dynamodb_table.terraform_locks.id
}

output "lock_table_arn" {
  description = "ARN of the DynamoDB table for state locking"
  value       = aws_dynamodb_table.terraform_locks.arn
}

output "backend_config_file" {
  description = "Content for backend.hcl configuration file"
  value = <<-EOT
    # GPU Watchdog Terraform Backend Configuration
    # Copy this to terraform/backend.hcl and run: terraform init -backend-config=backend.hcl
    
    bucket         = "${aws_s3_bucket.terraform_state.id}"
    region         = "${var.region}"
    dynamodb_table = "${aws_dynamodb_table.terraform_locks.id}"
    key            = "gpu-watchdog/terraform.tfstate"
    encrypt        = true
  EOT
}

output "next_steps" {
  description = "Instructions for next steps"
  value = <<-EOT
    
    ✅ Bootstrap Complete!
    
    Next steps:
    1. Copy the backend configuration:
       terraform output -raw backend_config_file > ../backend.hcl
    
    2. Initialize main Terraform with remote backend:
       cd ..
       terraform init -backend-config=backend.hcl
    
    3. Deploy main infrastructure:
       terraform apply
  EOT
}
