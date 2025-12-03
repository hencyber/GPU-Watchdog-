# AWS Lambda Deployment Guide

This guide provides detailed instructions for deploying The GPU Watchdog as an AWS Lambda function with scheduled execution.

---

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Create IAM Role](#create-iam-role)
3. [Prepare Deployment Package](#prepare-deployment-package)
4. [Create Lambda Function](#create-lambda-function)
5. [Configure Environment Variables](#configure-environment-variables)
6. [Set Up CloudWatch Events Schedule](#set-up-cloudwatch-events-schedule)
7. [Testing](#testing)
8. [Monitoring](#monitoring)
9. [Troubleshooting](#troubleshooting)

---

## Prerequisites

- AWS Account with appropriate permissions
- AWS CLI installed and configured (`aws configure`)
- Python 3.9+ installed locally
- Slack webhook URL (see main README for setup)

---

## Create IAM Role

### Step 1: Create Trust Policy

Create a file `trust-policy.json`:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Service": "lambda.amazonaws.com"
      },
      "Action": "sts:AssumeRole"
    }
  ]
}
```

### Step 2: Create Execution Policy

Create a file `execution-policy.json`:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "EC2ReadAccess",
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeInstances",
        "ec2:DescribeInstanceStatus",
        "ec2:DescribeTags"
      ],
      "Resource": "*"
    },
    {
      "Sid": "CloudWatchMetricsAccess",
      "Effect": "Allow",
      "Action": [
        "cloudwatch:GetMetricStatistics",
        "cloudwatch:ListMetrics"
      ],
      "Resource": "*"
    },
    {
      "Sid": "CloudWatchLogsAccess",
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogGroup",
        "logs:CreateLogStream",
        "logs:PutLogEvents"
      ],
      "Resource": "arn:aws:logs:*:*:*"
    }
  ]
}
```

**Optional**: If enabling auto-stop functionality, add:

```json
{
  "Sid": "EC2StopAccess",
  "Effect": "Allow",
  "Action": [
    "ec2:StopInstances"
  ],
  "Resource": "*",
  "Condition": {
    "StringNotEquals": {
      "ec2:ResourceTag/Environment": "Production"
    }
  }
}
```

### Step 3: Create Role via AWS CLI

```bash
# Create the role
aws iam create-role \
  --role-name GPUWatchdogLambdaRole \
  --assume-role-policy-document file://trust-policy.json

# Create and attach the execution policy
aws iam put-role-policy \
  --role-name GPUWatchdogLambdaRole \
  --policy-name GPUWatchdogExecutionPolicy \
  --policy-document file://execution-policy.json

# Note the Role ARN from the output
```

---

## Prepare Deployment Package

### Option 1: Manual Packaging

```bash
# Navigate to project root
cd gpu-watchdog

# Create deployment directory
mkdir -p lambda_package

# Install dependencies WITHOUT virtual environment
pip install -r requirements.txt -t lambda_package/ --platform manylinux2014_x86_64 --only-binary=:all:

# Copy source code
cp -r src/gpu_watchdog lambda_package/

# Create ZIP file
cd lambda_package
zip -r ../lambda_deployment.zip . -x "*.pyc" -x "*__pycache__*"
cd ..

# Verify size (should be under 50MB uncompressed)
ls -lh lambda_deployment.zip
```

### Option 2: Using Deployment Script

Create `deploy.sh`:

```bash
#!/bin/bash
set -e

echo "Creating Lambda deployment package..."

# Clean previous builds
rm -rf lambda_package lambda_deployment.zip

# Create package directory
mkdir lambda_package

# Install dependencies
echo "Installing dependencies..."
pip install -r requirements.txt -t lambda_package/ \
  --platform manylinux2014_x86_64 \
  --only-binary=:all:

# Copy source code
echo "Copying source code..."
cp -r src/gpu_watchdog lambda_package/

# Create ZIP
echo "Creating ZIP archive..."
cd lambda_package
zip -r ../lambda_deployment.zip . -q
cd ..

# Show size
SIZE=$(ls -lh lambda_deployment.zip | awk '{print $5}')
echo "Deployment package created: lambda_deployment.zip ($SIZE)"
```

Run with:
```bash
chmod +x deploy.sh
./deploy.sh
```

---

## Create Lambda Function

### Via AWS Console

1. Navigate to AWS Lambda Console
2. Click **Create function**
3. Select **Author from scratch**
4. Configure:
   - **Function name**: `gpu-watchdog`
   - **Runtime**: Python 3.9
   - **Architecture**: x86_64
   - **Permissions**: Use existing role → `GPUWatchdogLambdaRole`
5. Click **Create function**
6. In the **Code** tab:
   - Click **Upload from** → **.zip file**
   - Upload `lambda_deployment.zip`
   - Click **Save**
7. In **Runtime settings**:
   - Set **Handler** to: `gpu_watchdog.main.lambda_handler`
8. In **General configuration**:
   - **Memory**: 256 MB (sufficient for most cases)
   - **Timeout**: 5 minutes (for scanning multiple regions)

### Via AWS CLI

```bash
# Upload deployment package
aws lambda create-function \
  --function-name gpu-watchdog \
  --runtime python3.9 \
  --role arn:aws:iam::YOUR_ACCOUNT_ID:role/GPUWatchdogLambdaRole \
  --handler gpu_watchdog.main.lambda_handler \
  --zip-file fileb://lambda_deployment.zip \
  --timeout 300 \
  --memory-size 256 \
  --description "GPU Watchdog - Automated idle EC2 instance detection"
```

---

## Configure Environment Variables

### Via AWS Console

1. Go to Lambda function → **Configuration** → **Environment variables**
2. Click **Edit** → **Add environment variable**
3. Add the following:

| Key | Value | Example |
|-----|-------|---------|
| `AWS_REGIONS` | Comma-separated regions | `us-east-1,us-west-2,eu-west-1` |
| `SLACK_WEBHOOK_URL` | Your Slack webhook URL | `https://hooks.slack.com/services/...` |
| `CPU_THRESHOLD_PERCENT` | CPU threshold | `5.0` |
| `NETWORK_THRESHOLD_BYTES` | Network threshold | `5000` |
| `EVALUATION_PERIOD_MINUTES` | Evaluation period | `60` |
| `EXCLUDED_TAGS` | Tags to exclude | `Environment=Production,DoNotStop=true` |
| `NOTIFICATION_ENABLED` | Enable notifications | `true` |
| `DRY_RUN_MODE` | Dry run mode | `true` |
| `LOG_LEVEL` | Logging level | `INFO` |

4. Click **Save**

### Via AWS CLI

```bash
aws lambda update-function-configuration \
  --function-name gpu-watchdog \
  --environment "Variables={
    AWS_REGIONS=us-east-1,us-west-2,
    SLACK_WEBHOOK_URL=https://hooks.slack.com/services/YOUR/WEBHOOK/URL,
    CPU_THRESHOLD_PERCENT=5.0,
    NETWORK_THRESHOLD_BYTES=5000,
    EVALUATION_PERIOD_MINUTES=60,
    EXCLUDED_TAGS=Environment=Production,
    NOTIFICATION_ENABLED=true,
    DRY_RUN_MODE=true,
    LOG_LEVEL=INFO
  }"
```

---

## Set Up CloudWatch Events Schedule

### Via AWS Console (EventBridge)

1. Navigate to **Amazon EventBridge** Console
2. Click **Create rule**
3. Configure:
   - **Name**: `gpu-watchdog-hourly`
   - **Description**: `Run GPU Watchdog every hour`
   - **Event bus**: default
   - **Rule type**: Schedule
4. Define schedule:
   - **Schedule pattern**: Rate-based schedule
   - **Rate expression**: `rate(1 hour)`
   
   **Alternative schedules**:
   - Every 30 minutes: `rate(30 minutes)`
   - Every 6 hours: `rate(6 hours)`
   - Weekdays at 9 AM UTC: `cron(0 9 ? * MON-FRI *)`
   - Daily at midnight: `cron(0 0 * * ? *)`

5. Select target:
   - **Target type**: AWS service
   - **Target**: Lambda function
   - **Function**: gpu-watchdog
6. Click **Create rule**

### Via AWS CLI

```bash
# Create EventBridge rule
aws events put-rule \
  --name gpu-watchdog-hourly \
  --schedule-expression "rate(1 hour)" \
  --description "Run GPU Watchdog every hour"

# Add Lambda permission
aws lambda add-permission \
  --function-name gpu-watchdog \
  --statement-id gpu-watchdog-eventbridge \
  --action lambda:InvokeFunction \
  --principal events.amazonaws.com \
  --source-arn arn:aws:events:REGION:ACCOUNT_ID:rule/gpu-watchdog-hourly

# Add Lambda as target
aws events put-targets \
  --rule gpu-watchdog-hourly \
  --targets "Id"="1","Arn"="arn:aws:lambda:REGION:ACCOUNT_ID:function:gpu-watchdog"
```

---

## Testing

### Manual Test via AWS Console

1. Go to Lambda function
2. Click **Test** tab
3. Create test event:
   ```json
   {
     "dry_run": true
   }
   ```
4. Click **Test**
5. Review execution results and logs

### Test via AWS CLI

```bash
aws lambda invoke \
  --function-name gpu-watchdog \
  --payload '{"dry_run": true}' \
  response.json

cat response.json
```

### Validate Slack Integration

Check your Slack channel for the notification. You should see a message with instance details and savings calculations.

---

## Monitoring

### CloudWatch Logs

1. Go to **CloudWatch** → **Log groups**
2. Find `/aws/lambda/gpu-watchdog`
3. View log streams for execution history

### CloudWatch Metrics

Monitor Lambda performance:
- **Invocations**: Number of executions
- **Duration**: Execution time
- **Errors**: Failed executions
- **Throttles**: Rate limit hits

### Create CloudWatch Dashboard

```bash
# Example: Create a custom metric filter
aws logs put-metric-filter \
  --log-group-name /aws/lambda/gpu-watchdog \
  --filter-name IdleInstancesCount \
  --filter-pattern '{ $.idle_instances_count = * }' \
  --metric-transformations \
    metricName=IdleInstancesDetected,\
    metricNamespace=GPUWatchdog,\
    metricValue=$.idle_instances_count
```

---

## Troubleshooting

### Issue: Lambda times out

**Solution**: Increase timeout in Lambda configuration:
```bash
aws lambda update-function-configuration \
  --function-name gpu-watchdog \
  --timeout 600  # 10 minutes
```

### Issue: "Unable to import module 'gpu_watchdog'"

**Solutions**:
1. Verify handler is set to `gpu_watchdog.main.lambda_handler`
2. Ensure directory structure in ZIP is correct (`gpu_watchdog/` at root level)
3. Rebuild deployment package with platform-specific dependencies

### Issue: No CloudWatch metrics returned

**Possible causes**:
1. Instances too new (< 1 hour of uptime)
2. Detailed monitoring not enabled on EC2 instances
3. Insufficient IAM permissions

**Solution**: Enable detailed monitoring:
```bash
aws ec2 monitor-instances --instance-ids i-1234567890abcdef0
```

### Issue: Slack notifications not sending

**Checklist**:
1. Verify `SLACK_WEBHOOK_URL` is correct
2. Check Lambda has internet access (VPC configuration)
3. Review CloudWatch logs for HTTP errors
4. Test webhook URL manually:
   ```bash
   curl -X POST -H 'Content-type: application/json' \
     --data '{"text":"Test message"}' \
     YOUR_WEBHOOK_URL
   ```

### Issue: Access Denied errors

**Solution**: Review IAM policy and ensure role has necessary permissions. Check CloudWatch logs for specific denied actions.

---

## Cost Optimization

### Lambda Cost Estimation

- **Invocations**: 720/month (hourly) × $0.20 per 1M requests = $0.000144
- **Compute**: ~3 seconds per execution × 256MB × 720 executions = ~$0.50/month

**Total AWS cost: ~$0.50-1.00/month**

Compare this to saving even ONE `g5.xlarge` instance for 8 hours/day = **$2,191/year saved**. 

**ROI: 260,000%+**

---

## Updates and Maintenance

### Update Function Code

```bash
# Rebuild deployment package
./deploy.sh

# Update Lambda function
aws lambda update-function-code \
  --function-name gpu-watchdog \
  --zip-file fileb://lambda_deployment.zip
```

### Update Configuration

```bash
aws lambda update-function-configuration \
  --function-name gpu-watchdog \
  --environment "Variables={...}"
```

---

## Security Best Practices

1. **Least Privilege IAM**: Only grant necessary permissions
2. **Encrypt Environment Variables**: Use AWS KMS for sensitive data
3. **VPC Configuration**: Run Lambda in VPC if accessing private resources
4. **Secrets Management**: Store Slack webhook in AWS Secrets Manager instead of environment variable
5. **CloudTrail Logging**: Enable for audit trail

### Using AWS Secrets Manager for Slack Webhook

```python
# Add to requirements.txt: boto3

import boto3
import json

def get_slack_webhook():
    client = boto3.client('secretsmanager')
    response = client.get_secret_value(SecretId='gpu-watchdog/slack-webhook')
    secret = json.loads(response['SecretString'])
    return secret['webhook_url']
```

---

## Next Steps

1. Monitor first week of execution
2. Adjust thresholds based on results
3. Review Slack alerts and identify patterns
4. Consider enabling `AUTO_STOP_ENABLED` after validation
5. Expand to additional AWS regions as needed

---

**Questions or issues? Open a GitHub issue or consult AWS documentation.**
