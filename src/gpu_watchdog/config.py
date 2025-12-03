"""
Configuration module for GPU Watchdog.

Manages environment variables and application settings with type-safe defaults.
"""

import os
from dataclasses import dataclass, field
from typing import List, Optional
from dotenv import load_dotenv

# Load environment variables from .env file if present
load_dotenv()


@dataclass
class WatchdogConfig:
    """
    Configuration settings for The GPU Watchdog.
    
    All settings can be overridden via environment variables.
    """
    
    # AWS Configuration
    aws_regions: List[str] = field(default_factory=lambda: [
        os.getenv("AWS_REGIONS", "us-east-1,us-west-2,eu-west-1")
        .split(",")
    ][0])
    
    # Idle Detection Thresholds
    cpu_threshold_percent: float = float(os.getenv("CPU_THRESHOLD_PERCENT", "5.0"))
    network_threshold_bytes: float = float(os.getenv("NETWORK_THRESHOLD_BYTES", "5000"))
    evaluation_period_minutes: int = int(os.getenv("EVALUATION_PERIOD_MINUTES", "60"))
    
    # Instance Exclusion Rules
    excluded_tags: List[str] = field(default_factory=lambda: [
        os.getenv("EXCLUDED_TAGS", "Environment=Production,DoNotStop=true")
        .split(",")
    ][0])
    
    # Notification Settings (V4: Secrets Manager support)
    slack_webhook_url: Optional[str] = field(default=None)
    notification_enabled: bool = os.getenv("NOTIFICATION_ENABLED", "true").lower() == "true"
    
    # Optional Action Settings
    auto_stop_enabled: bool = os.getenv("AUTO_STOP_ENABLED", "false").lower() == "true"
    dry_run_mode: bool = os.getenv("DRY_RUN_MODE", "true").lower() == "true"
    
    # Logging
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    
    def __post_init__(self):
        """Validate configuration after initialization."""
        # V4: Load Slack webhook from Secrets Manager (secure) or ENV (legacy)
        if not self.slack_webhook_url:
            self.slack_webhook_url = self._get_slack_webhook_secure()
        
        self._validate_config()
    
    def _get_slack_webhook_secure(self) -> Optional[str]:
        """
        V4 ENTERPRISE: Fetch Slack webhook from AWS Secrets Manager (secure).
        Falls back to environment variable for backward compatibility.
        
        Returns:
            Slack webhook URL or None if not configured.
        """
        import boto3
        import json
        from botocore.exceptions import ClientError
        from .logging_config import get_logger
        
        logger = get_logger(__name__)
        
        # Try Secrets Manager first (V4 - SECURE)
        secret_arn = os.environ.get("SLACK_WEBHOOK_SECRET_ARN")
        if secret_arn:
            try:
                secrets_client = boto3.client('secretsmanager')
                response = secrets_client.get_secret_value(SecretId=secret_arn)
                
                secret_data = json.loads(response['SecretString'])
                webhook_url = secret_data.get('webhook_url')
                
                if webhook_url:
                    logger.info(
                        "✅ Slack webhook loaded from Secrets Manager (SECURE - SOC 2 compliant)",
                        extra={"source": "secrets_manager", "secret_arn": secret_arn}
                    )
                    return webhook_url
                    
            except ClientError as e:
                logger.warning(
                    f"Failed to load webhook from Secrets Manager: {e.response['Error']['Code']}",
                    extra={"secret_arn": secret_arn}
                )
            except Exception as e:
                logger.warning(f"Unexpected error loading from Secrets Manager: {str(e)}")
        
        # Fallback to environment variable (V1/V2/V3 compatibility)
        webhook_url = os.environ.get("SLACK_WEBHOOK_URL") or os.environ.get("SLACK_WEBHOOK_URL_LEGACY")
        if webhook_url:
            logger.warning(
                "⚠️  Slack webhook loaded from environment variable (INSECURE - visible in console)",
                extra={"source": "environment_variable", "recommendation": "Migrate to Secrets Manager"}
            )
            return webhook_url
        
        logger.info("No Slack webhook configured")
        return None
        
    def _validate_config(self) -> None:
        """
        Validate configuration values.
        
        Raises:
            ValueError: If required configuration is missing or invalid.
        """
        if not self.aws_regions:
            raise ValueError("At least one AWS region must be specified")
        
        if self.notification_enabled and not self.slack_webhook_url:
            raise ValueError(
                "SLACK_WEBHOOK_URL must be set when notifications are enabled"
            )
        
        if self.cpu_threshold_percent < 0 or self.cpu_threshold_percent > 100:
            raise ValueError("CPU threshold must be between 0 and 100")
        
        if self.network_threshold_bytes < 0:
            raise ValueError("Network threshold must be non-negative")
    
    def get_excluded_tag_dict(self) -> dict:
        """
        Parse excluded tags into a dictionary format.
        
        Returns:
            Dictionary of tag key-value pairs to exclude.
            
        Example:
            ["Environment=Production", "DoNotStop=true"] -> 
            {"Environment": "Production", "DoNotStop": "true"}
        """
        tag_dict = {}
        for tag_str in self.excluded_tags:
            if "=" in tag_str:
                key, value = tag_str.split("=", 1)
                tag_dict[key.strip()] = value.strip()
        return tag_dict


def get_config() -> WatchdogConfig:
    """
    Factory function to get application configuration.
    
    Returns:
        Validated WatchdogConfig instance.
    """
    return WatchdogConfig()
