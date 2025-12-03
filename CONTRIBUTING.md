# Contributing to GPU Watchdog

Thank you for your interest in contributing to GPU Watchdog! This guide will help you get started.

## 🚀 Quick Start

### Prerequisites
- Python 3.11+
- AWS CLI configured
- Terraform 1.0+ (for infrastructure deployment)
- Docker (for containerized deployment)

### Initial Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/your-org/gpu-watchdog.git
   cd gpu-watchdog
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   pip install -r requirements-dev.txt
   ```

3. **Install pre-commit hooks**
   ```bash
   pip install pre-commit
   pre-commit install
   ```
   
   This automatically runs code quality checks before each commit.

4. **Bootstrap Terraform (one-time)**
   
   If you're deploying with Terraform, create the remote state infrastructure first:
   ```bash
   cd terraform/bootstrap
   terraform init
   terraform apply
   
   # Copy backend config
   terraform output -raw backend_config_file > ../backend.hcl
   
   # Initialize main Terraform
   cd ..
   terraform init -backend-config=backend.hcl
   ```

## 🛠️ Development Workflow

### Running Tests

```bash
# Run all tests
make test

# Run with coverage
make test

# Run specific test file
pytest tests/test_analyzer.py -v
```

### Code Quality

Pre-commit hooks automatically run on each commit. To manually run all checks:

```bash
make lint        # Run linters
make format      # Format code with black
make type-check  # Run mypy type checking
```

### Building & Testing Locally

#### Lambda (SAM)
```bash
make deploy-sam-guided  # Interactive deployment
```

#### Terraform
```bash
make deploy-tf-plan  # Review changes
make deploy-tf       # Apply changes
```

#### Docker
```bash
make docker-build  # Build container
make docker-run    # Test locally
```

## 📝 Code Style Guidelines

### Python
- **Formatting**: Black (line length: 120)
- **Linting**: Flake8
- **Type Hints**: Use type hints for all function signatures
- **Docstrings**: Google-style docstrings for public functions

Example:
```python
def analyze_instance(instance_id: str, region: str) -> InstanceAnalysis:
    """
    Analyze EC2 instance for idle detection.
    
    Args:
        instance_id: EC2 instance ID.
        region: AWS region.
        
    Returns:
        InstanceAnalysis object with idle status and metrics.
    """
    pass
```

### Terraform
- Use `terraform fmt` for formatting
- Variables should have descriptions
- Outputs should have descriptions
- Use tags for all resources

### Commit Messages
Follow [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: add GPU utilization tier to detection logic
fix: prevent race condition in auto-stop handler
docs: update IRSA setup guide
chore: upgrade boto3 to 1.34.0
```

## 🧪 Testing Guidelines

### Unit Tests
- Place in `tests/` directory
- Mock AWS clients using `unittest.mock`
- Test files should match: `test_*.py`
- Aim for >80% code coverage

Example:
```python
def test_high_cpu_not_idle(self):
    """Test that high CPU prevents idle classification."""
    self.mock_aws_client.get_instance_metrics_tiered.return_value = {
        "cpu_utilization": 85.0,
        "metrics_tier": "cpu_only"
    }
    
    analysis = self.analyzer.analyze_instance(instance_data)
    
    self.assertFalse(analysis.is_idle)
```

### Integration Tests
For integration tests against real AWS resources, use a dedicated test account and:
- Tag resources: `ManagedBy=GPUWatchdogTests`
- Clean up after tests
- Use environment variable: `TEST_MODE=integration`

## 🔒 Security Guidelines

### Secrets
- **NEVER** commit AWS credentials, API keys, or webhooks
- Use AWS Secrets Manager for production secrets
- Pre-commit hooks will detect and block credential commits

### IAM Permissions
- Follow principle of least privilege
- Document required permissions in `docs/IAM_POLICY.md`
- Use IRSA for Kubernetes deployments

### Kubernetes
- Always use IRSA (IAM Roles for Service Accounts)
- Never hardcode credentials in manifests
- Use `securityContext` with non-root user

## 📂 Project Structure

```
gpu-watchdog/
├── src/gpu_watchdog/       # Main application code
│   ├── main.py             # Lambda handler & core logic
│   ├── analyzer.py         # Idle detection engine
│   ├── aws_client.py       # AWS API wrapper
│   ├── pricing.py          # Dynamic pricing with cache
│   ├── action_handler.py   # Auto-stop logic
│   └── config.py           # Configuration management
├── tests/                  # Unit tests
├── terraform/              # Infrastructure as Code
│   ├── bootstrap/          # Remote state infrastructure
│   ├── main.tf             # Main infrastructure
│   └── backend.tf          # Remote state config
├── k8s/                    # Kubernetes manifests
├── docs/                   # Documentation
├── Dockerfile              # Container image
├── docker_entrypoint.py    # Container entrypoint
├── setup.py                # One-click installer
├── Makefile                # Developer commands
└── template.yaml           # SAM template
```

## 🐛 Reporting Issues

When reporting issues, include:
- GPU Watchdog version
- Deployment platform (Lambda, Kubernetes, Docker)
- AWS region(s)
- Error messages and logs
- Steps to reproduce

## 💡 Feature Requests

We welcome feature requests! Please:
1. Check existing issues first
2. Describe the use case
3. Explain expected behavior
4. Provide examples if possible

## 📜 License

By contributing, you agree that your contributions will be licensed under the MIT License.

## 🙏 Questions?

- Open an issue for bugs or features
- Start a discussion for questions
- Check `docs/` for detailed guides

Thank you for contributing to GPU Watchdog! 🐕
