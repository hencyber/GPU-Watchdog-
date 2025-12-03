# GPU Watchdog V5 - Makefile
# Standardized operations for multi-platform deployment

.PHONY: help build test lint deploy-sam deploy-tf docker-build docker-run docker-push package-lambda clean install-dev

# Default target
.DEFAULT_GOAL := help

# Variables
PYTHON := python3
PIP := pip3
REGISTRY ?= your-registry
VERSION := 5.0
IMAGE_NAME := gpu-watchdog
FUNCTION_NAME := gpu-watchdog

help:  ## Show this help message
	@echo "GPU Watchdog V5 - Universal Enterprise"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

install:  ## Install production dependencies
	$(PIP) install -r requirements.txt

install-dev:  ## Install development dependencies
	$(PIP) install -r requirements.txt
	$(PIP) install pytest pytest-cov black flake8 mypy

build: install  ## Build project (install deps)
	@echo "✅ Dependencies installed"

test:  ## Run unit tests with coverage
	$(PYTHON) -m pytest tests/ -v --cov=gpu_watchdog --cov-report=term-missing

lint:  ## Run linters (flake8, black check)
	$(PYTHON) -m flake8 src/gpu_watchdog tests --max-line-length=120
	$(PYTHON) -m black --check src/gpu_watchdog tests

format:  ## Format code with black
	$(PYTHON) -m black src/gpu_watchdog tests

type-check:  ## Run type checking with mypy
	$(PYTHON) -m mypy src/gpu_watchdog --ignore-missing-imports

# SAM Deployment
deploy-sam:  ## Deploy via AWS SAM
	@echo "🚀 Deploying with SAM..."
	sam build
	sam deploy

deploy-sam-guided:  ## Deploy via SAM with guided prompts
	@echo "🚀 Deploying with SAM (guided)..."
	sam build
	sam deploy --guided

# Terraform Deployment
deploy-tf-init:  ## Initialize Terraform
	@echo "🔧 Initializing Terraform..."
	cd terraform && terraform init

deploy-tf-plan:  ## Run Terraform plan
	@echo "📋 Planning Terraform deployment..."
	cd terraform && terraform plan

deploy-tf:  ## Deploy via Terraform
	@echo "🚀 Deploying with Terraform..."
	cd terraform && terraform apply

deploy-tf-auto:  ## Deploy via Terraform (auto-approve)
	@echo "🚀 Deploying with Terraform (auto-approve)..."
	cd terraform && terraform apply -auto-approve

destroy-tf:  ## Destroy Terraform infrastructure
	@echo "💣 Destroying Terraform infrastructure..."
	cd terraform && terraform destroy

# Docker Operations
package-lambda:  ## Package Lambda deployment ZIP
	@echo "📦 Packaging Lambda function..."
	@rm -f deployment.zip
	cd src && zip -r ../deployment.zip gpu_watchdog/
	$(PIP) install -r requirements.txt --target src/ --upgrade
	cd src && zip -r ../deployment.zip . -x '*.pyc' -x '__pycache__/*'
	@echo "✅ Created deployment.zip"

docker-build:  ## Build Docker image
	@echo "🐋 Building Docker image..."
	docker build -t $(IMAGE_NAME):$(VERSION) .
	docker tag $(IMAGE_NAME):$(VERSION) $(IMAGE_NAME):latest
	@echo "✅ Built $(IMAGE_NAME):$(VERSION)"

docker-run:  ## Run Docker container locally (secure credentials)
	@echo "🐋 Running Docker container..."
	@echo "   (Using local AWS credentials from ~/.aws)"
	docker run --rm \
		-v $(HOME)/.aws:/root/.aws:ro \
		-e AWS_REGIONS=us-east-1,us-west-2 \
		-e SLACK_WEBHOOK_URL=$(SLACK_WEBHOOK_URL) \
		-e DRY_RUN_MODE=true \
		-e LOG_LEVEL=INFO \
		$(IMAGE_NAME):latest

docker-push:  ## Push Docker image to registry
	@echo "🐋 Pushing to $(REGISTRY)..."
	docker tag $(IMAGE_NAME):$(VERSION) $(REGISTRY)/$(IMAGE_NAME):$(VERSION)
	docker tag $(IMAGE_NAME):$(VERSION) $(REGISTRY)/$(IMAGE_NAME):latest
	docker push $(REGISTRY)/$(IMAGE_NAME):$(VERSION)
	docker push $(REGISTRY)/$(IMAGE_NAME):latest
	@echo "✅ Pushed to $(REGISTRY)/$(IMAGE_NAME):$(VERSION)"

# Kubernetes
k8s-apply:  ## Apply Kubernetes manifests
	@echo "☸️  Applying Kubernetes manifests..."
	kubectl apply -f k8s/

k8s-delete:  ## Delete Kubernetes resources
	@echo "☸️  Deleting Kubernetes resources..."
	kubectl delete -f k8s/

# Cleanup
clean:  ## Clean build artifacts
	@echo "🧹 Cleaning build artifacts..."
	rm -rf .pytest_cache
	rm -rf htmlcov
	rm -rf .coverage
	rm -rf deployment.zip
	rm -rf .terraform
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name '*.pyc' -delete
	find . -type d -name '*.egg-info' -exec rm -rf {} + 2>/dev/null || true
	@echo "✅ Cleaned"

# CI/CD
ci: lint test  ## Run CI checks (lint + test)
	@echo "✅ CI checks passed"

# Setup
setup:  ## Interactive setup with setup.py
	@echo "🔧 Running interactive setup..."
	$(PYTHON) setup.py

# All-in-one
all: clean install lint test package-lambda  ## Run all checks and build
	@echo "✅ All tasks completed"
