# GPU Watchdog V6 - IRSA Setup Guide

## Prerequisites
- EKS cluster with OIDC provider configured
- kubectl configured for your cluster

## Step 1: Create IAM OIDC Provider (if not exists)
```bash
eksctl utils associate-iam-oidc-provider \
  --cluster=your-cluster-name \
  --region=us-east-1 \
  --approve
```

## Step 2: Create IAM Role for IRSA
```bash
# Get OIDC provider ARN
OIDC_PROVIDER=$(aws eks describe-cluster \
  --name your-cluster-name \
  --region us-east-1 \
  --query "cluster.identity.oidc.issuer" \
  --output text | sed -e "s/^https:\/\///")

ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)

# Create trust policy
cat > trust-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::${ACCOUNT_ID}:oidc-provider/${OIDC_PROVIDER}"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "${OIDC_PROVIDER}:sub": "system:serviceaccount:finops:gpu-watchdog",
          "${OIDC_PROVIDER}:aud": "sts.amazonaws.com"
        }
      }
    }
  ]
}
EOF

# Create IAM role
aws iam create-role \
  --role-name gpu-watchdog-eks-role \
  --assume-role-policy-document file://trust-policy.json
```

## Step 3: Attach Permissions Policy
```bash
# Create permissions policy
cat > permissions-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeInstances",
        "ec2:StopInstances",
        "cloudwatch:GetMetricData",
        "cloudwatch:PutMetricData",
        "dynamodb:GetItem",
        "dynamodb:PutItem",
        "dynamodb:UpdateItem",
        "dynamodb:BatchGetItem",
        "dynamodb:BatchWriteItem",
        "s3:GetObject",
        "s3:PutObject",
        "secretsmanager:GetSecretValue",
        "pricing:GetProducts"
      ],
      "Resource": "*"
    }
  ]
}
EOF

# Attach policy
aws iam put-role-policy \
  --role-name gpu-watchdog-eks-role \
  --policy-name gpu-watchdog-permissions \
  --policy-document file://permissions-policy.json
```

## Step 4: Update cronjob.yaml
Update the ServiceAccount annotation with your role ARN:
```yaml
eks.amazonaws.com/role-arn: arn:aws:iam::YOUR_ACCOUNT_ID:role/gpu-watchdog-eks-role
```

## Step 5: Deploy
```bash
kubectl apply -f k8s/cronjob.yaml
```

## Verification
```bash
# Check ServiceAccount
kubectl describe sa gpu-watchdog -n finops

# Check CronJob
kubectl get cronjob -n finops

# Test execution
kubectl create job --from=cronjob/gpu-watchdog test-run -n finops
kubectl logs -n finops job/test-run -f
```

## Troubleshooting
If you see "unable to retrieve credentials":
1. Verify OIDC provider is associated with cluster
2. Verify trust policy conditions match exactly
3. Verify ServiceAccount annotation is correct
4. Check pod has AWS_WEB_IDENTITY_TOKEN_FILE env var
