#!/usr/bin/env python3
"""
GPU Watchdog V6 - Self-Healing One-Click Installer

V6 SECURITY IMPROVEMENTS:
- Virtual environment safety check (prevents global pollution)
- Auto-installs dependencies if missing (no chicken-and-egg problem)
- Works on fresh machines without manual pip install
- Improved error handling and user experience
"""

import os
import sys
import subprocess

# V6: Virtual Environment Safety Check
def check_virtual_environment():
    """Check if running in a virtual environment."""
    in_venv = sys.prefix != sys.base_prefix
    
    if not in_venv:
        print("\n⚠️  WARNING: No virtual environment detected!")
        print("   Installing packages globally can cause conflicts.")
        print("")
        print("   Recommended setup:")
        print("   1. Create virtual environment: python -m venv venv")
        print("   2. Activate it: source venv/bin/activate  (or venv\\Scripts\\activate on Windows)")
        print("   3. Run this script again")
        print("")
        
        response = input("   Install dependencies globally anyway? (yes/no): ").strip().lower()
        
        if response not in ['yes', 'y']:
            print("\n   Aborting. Please create a virtual environment first.")
            sys.exit(0)
        
        print("\n   ⚠️  Proceeding with global installation (not recommended)\n")
    else:
        print("\n✅ Virtual environment detected - safe to proceed\n")

# V6: Self-healing dependency installation
def ensure_dependencies():
    """Auto-install dependencies if missing."""
    try:
        import boto3
        import botocore
    except ImportError:
        # Check virtual environment before installing
        check_virtual_environment()
        
        print("📦 Installing required dependencies...")
        print("   (This only happens once)\n")
        
        try:
            subprocess.check_call([
                sys.executable, "-m", "pip", "install", 
                "-r", "requirements.txt", 
                "--quiet"
            ])
            print("   ✅ Dependencies installed successfully\n")
            
            # Re-import after installation
            import boto3
            import botocore
            
        except subprocess.CalledProcessError as e:
            print(f"   ❌ Failed to install dependencies: {e}")
            print("   → Try manually: pip install -r requirements.txt")
            sys.exit(1)

# Ensure dependencies before importing
ensure_dependencies()

# Now safe to import
import json
import boto3
from botocore.exceptions import ClientError, NoCredentialsError


def print_banner():
    """Print welcome banner."""
    banner = """
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║          GPU WATCHDOG V6 - ENTERPRISE INSTALLER              ║
║                                                              ║
║     Team Collaboration & Security Hardening Release         ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
"""
    print(banner)


def check_prerequisites():
    """Check AWS CLI, SAM CLI, and credentials."""
    print("\n🔍 Step 1/5: Checking prerequisites...\n")
    
    # Check AWS credentials
    try:
        sts = boto3.client('sts')
        identity = sts.get_caller_identity()
        print(f"   ✅ AWS Credentials: {identity['Arn']}")
        print(f"   ✅ Account ID: {identity['Account']}")
    except NoCredentialsError:
        print("   ❌ AWS credentials not configured.")
        print("   → Run 'aws configure' to set up your credentials")
        sys.exit(1)
    except Exception as e:
        print(f"   ❌ Error checking AWS credentials: {str(e)}")
        sys.exit(1)
    
    # Check SAM CLI
    try:
        result = subprocess.run(['sam', '--version'], capture_output=True, text=True, check=True)
        version = result.stdout.strip()
        print(f"   ✅ SAM CLI installed: {version}")
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("   ❌ SAM CLI not installed.")
        print("   → Install from: https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html")
        sys.exit(1)
    
    print("\n   ✅ All prerequisites met!\n")


def prompt_configuration():
    """Interactive prompts for configuration."""
    print("📋 Step 2/5: Configuration Setup\n")
    
    print("=" * 64)
    
    # Slack Webhook
    print("\n📱 Slack Integration:")
    webhook_url = input("   Enter Slack Webhook URL: ").strip()
    
    if not webhook_url.startswith("https://hooks.slack.com/"):
        confirm = input("   ⚠️  This doesn't look like a Slack webhook. Continue anyway? (yes/no): ").strip().lower()
        if confirm != "yes":
            print("   Aborting setup.")
            sys.exit(0)
    
    # Regions
    print("\n🌍 AWS Regions:")
    print("   (Common: us-east-1, us-west-2, eu-west-1, ap-southeast-1)")
    regions_input = input("   Enter regions (comma-separated, default: us-east-1,us-west-2): ").strip()
    regions = regions_input if regions_input else "us-east-1,us-west-2"
    
    # Auto-stop
    print("\n🛑 Auto-Stop Configuration:")
    print("   Enable automatic stopping of idle instances?")
    print("   (Recommended: start with 'no' for monitoring only)")
    auto_stop = input("   Enable auto-stop? (yes/no, default: no): ").strip().lower()
    auto_stop_enabled = auto_stop in ["yes", "y"]
    
    dry_run = "false" if auto_stop_enabled else "true"
    
    # Deployment name
    print("\n📛 Stack Name:")
    stack_name_input = input("   Enter stack name (default: gpu-watchdog): ").strip()
    stack_name = stack_name_input if stack_name_input else "gpu-watchdog"
    
    print("=" * 64)
    
    config = {
        "webhook_url": webhook_url,
        "regions": regions,
        "auto_stop_enabled": str(auto_stop_enabled).lower(),
        "dry_run_mode": dry_run,
        "stack_name": stack_name
    }
    
    # Confirmation
    print("\n📝 Configuration Summary:")
    print(f"   • Stack Name: {config['stack_name']}")
    print(f"   • Regions: {config['regions']}")
    print(f"   • Auto-Stop: {'ENABLED' if auto_stop_enabled else 'DISABLED (monitoring only)'}")
    print(f"   • Webhook: {webhook_url[:30]}...")
    
    confirm = input("\n   Proceed with deployment? (yes/no): ").strip().lower()
    if confirm not in ["yes", "y"]:
        print("   Deployment cancelled.")
        sys.exit(0)
    
    return config


def create_secret(webhook_url, region):
    """Store webhook in Secrets Manager."""
    print(f"\n🔐 Step 3/5: Creating secure secret...\n")
    
    secret_name = 'gpu-watchdog/slack-webhook'
    
    try:
        secrets_client = boto3.client('secretsmanager', region_name=region)
        
        secret_value = json.dumps({"webhook_url": webhook_url})
        
        try:
            secrets_client.create_secret(
                Name=secret_name,
                SecretString=secret_value,
                Description='Slack webhook URL for GPU Watchdog V6 (SOC 2 compliant)'
            )
            print(f"   ✅ Secret created: {secret_name}")
            print(f"   ✅ Encrypted at rest (SOC 2 compliant)")
        except secrets_client.exceptions.ResourceExistsException:
            # Update existing secret
            secrets_client.update_secret(
                SecretId=secret_name,
                SecretString=secret_value
            )
            print(f"   ✅ Secret updated: {secret_name}")
            
    except ClientError as e:
        print(f"   ❌ Failed to create secret: {e.response['Error']['Message']}")
        print(f"   → Check IAM permissions for secretsmanager:CreateSecret")
        sys.exit(1)
    except Exception as e:
        print(f"   ❌ Unexpected error: {str(e)}")
        sys.exit(1)


def deploy_stack(config):
    """Run SAM build and deploy."""
    print("\n🚀 Step 4/5: Deploying GPU Watchdog...\n")
    
    # Build
    print("   📦 Building SAM application...")
    build_result = subprocess.run(['sam', 'build'], capture_output=True, text=True)
    if build_result.returncode != 0:
        print(f"   ❌ Build failed:\n{build_result.stderr}")
        sys.exit(1)
    print("   ✅ Build complete\n")
    
    # Deploy
    print("   ☁️  Deploying to AWS...")
    print("   (This may take 2-3 minutes...)\n")
    
    deploy_cmd = [
        'sam', 'deploy',
        '--stack-name', config['stack_name'],
        '--parameter-overrides',
        f"ScanRegions={config['regions']}",
        f"AutoStopEnabled={config['auto_stop_enabled']}",
        f"DryRunMode={config['dry_run_mode']}",
        '--capabilities', 'CAPABILITY_IAM',
        '--resolve-s3'
    ]
    
    # Only add --guided for first deployment
    if not stack_exists(config['stack_name']):
        deploy_cmd.insert(2, '--guided')
    
    deploy_result = subprocess.run(deploy_cmd)
    if deploy_result.returncode != 0:
        print("\n   ❌ Deployment failed")
        sys.exit(1)
    
    print("\n   ✅ Deployment complete!")


def stack_exists(stack_name):
    """Check if CloudFormation stack already exists."""
    try:
        cf = boto3.client('cloudformation')
        cf.describe_stacks(StackName=stack_name)
        return True
    except ClientError:
        return False


def print_success_message(config):
    """Print final success message with dashboard URL."""
    primary_region = config['regions'].split(',')[0].strip()
    dashboard_url = f"https://console.aws.amazon.com/cloudwatch/home?region={primary_region}#dashboards:name=GPU-Watchdog-Executive"
    lambda_url = f"https://console.aws.amazon.com/lambda/home?region={primary_region}#/functions/{config['stack_name']}-function"
    
    print("\n✅ Step 5/5: Deployment Complete!\n")
    
    success_message = f"""
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║          🎉 GPU WATCHDOG V6 DEPLOYED SUCCESSFULLY!           ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝

📊 EXECUTIVE DASHBOARD
   {dashboard_url}

⚙️  LAMBDA FUNCTION
   {lambda_url}

⏰ SCHEDULE
   • Runs every hour (configurable in CloudFormation)
   • First execution: within 60 minutes

🔔 NOTIFICATIONS
   • Slack notifications: {"ENABLED" if config['auto_stop_enabled'] else "ENABLED"}
   • Auto-stop: {"ENABLED ⚠️" if config['auto_stop_enabled'] else "DISABLED (dry-run mode)"}

📈 NEXT STEPS
   1. Check dashboard after 1 hour for initial metrics
   2. Monitor Slack channel for idle instance alerts
   3. Review CloudWatch Logs for execution details

💡 V6 FEATURES
   • Team Collaboration: Use Terraform with remote state
   • Security: IRSA for Kubernetes (no hardcoded credentials)
   • Code Quality: Pre-commit hooks available
   
═══════════════════════════════════════════════════════════════

✅ All set! GPU Watchdog V6 is now protecting your cloud budget.

═══════════════════════════════════════════════════════════════
"""
    print(success_message)


def main():
    """Main installer workflow."""
    try:
        print_banner()
        check_prerequisites()
        config = prompt_configuration()
        
        # Extract primary region from regions list
        primary_region = config['regions'].split(',')[0].strip()
        
        create_secret(config['webhook_url'], primary_region)
        deploy_stack(config)
        print_success_message(config)
        
    except KeyboardInterrupt:
        print("\n\n❌ Installation cancelled by user.")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Unexpected error: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
