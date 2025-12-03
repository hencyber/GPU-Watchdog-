# GPU Watchdog V6 - Terraform Backend Configuration
# Remote state with S3 backend and DynamoDB locking

terraform {
  backend "s3" {
    # bucket and dynamodb_table will be set via backend config file
    # Run bootstrap first: cd terraform/bootstrap && terraform apply
    # Then initialize main: terraform init -backend-config=backend.hcl
    
    key     = "gpu-watchdog/terraform.tfstate"
    encrypt = true
    
    # Example backend.hcl:
    # bucket         = "gpu-watchdog-terraform-state-123456789012"
    # region         = "us-east-1"
    # dynamodb_table = "gpu-watchdog-terraform-locks"
  }
}
