#!/usr/bin/env python3
"""
GPU Watchdog V5 - Docker Entrypoint

Direct execution adapter for containerized deployments.
Suitable for:
- Kubernetes CronJob
- ECS Scheduled Tasks
- Standalone Docker execution
- CI/CD pipelines

Bypasses Lambda handler wrapper for direct config-based execution.
"""

import os
import sys
import json
from datetime import datetime

# Add application to path
sys.path.insert(0, '/app')
sys.path.insert(0, '/app/deps')

from gpu_watchdog.main import run_watchdog
from gpu_watchdog.config import WatchdogConfig
from gpu_watchdog.logging_config import setup_logging, get_logger


def print_banner():
    """Print container mode banner."""
    banner = """
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║     🐕 GPU WATCHDOG V5 - UNIVERSAL ENTERPRISE EDITION        ║
║                                                              ║
║              Container Mode (Kubernetes/ECS Ready)           ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
"""
    print(banner)


def validate_environment():
    """Validate required environment variables."""
    required_vars = [
        "AWS_REGIONS",
    ]
    
    missing = [var for var in required_vars if not os.environ.get(var)]
    
    if missing:
        print(f"❌ Missing required environment variables: {', '.join(missing)}")
        print("\nRequired:")
        print("  - AWS_REGIONS (e.g., us-east-1,us-west-2)")
        print("\nOptional:")
        print("  - SLACK_WEBHOOK_SECRET_ARN or SLACK_WEBHOOK_URL")
        print("  - STATE_TABLE_NAME")
        print("  - AUTO_STOP_ENABLED (true/false)")
        print("  - DRY_RUN_MODE (true/false)")
        sys.exit(1)


def main():
    """Execute GPU Watchdog in container mode."""
    print_banner()
    
    print(f"🕐 Execution Time: {datetime.utcnow().isoformat()}Z\n")
    
    # Validate environment
    validate_environment()
    
    # Setup logging
    log_level = os.environ.get("LOG_LEVEL", "INFO")
    setup_logging(log_level)
    
    logger = get_logger(__name__)
    logger.info("Starting GPU Watchdog V5 in container mode")
    
    try:
        # Load configuration from environment
        config = WatchdogConfig()
        
        logger.info(f"Configuration loaded:")
        logger.info(f"  Regions: {config.aws_regions}")
        logger.info(f"  Auto-stop: {config.auto_stop_enabled}")
        logger.info(f"  Dry-run: {config.dry_run_mode}")
        
        # Run watchdog
        print("\n🔍 Scanning for idle GPU instances...\n")
        result = run_watchdog(config)
        
        # Print results
        print("\n" + "="*64)
        print("📊 EXECUTION RESULTS")
        print("="*64 + "\n")
        
        print(f"✅ Idle Instances Found:    {result['idle_instances_count']}")
        print(f"💵 Potential Monthly Savings: ${result['potential_savings']['monthly_usd']:.2f}")
        print(f"📬 Alerts Sent:             {result['alerts_sent']}")
        print(f"🔕 Alerts Suppressed:       {result['alerts_suppressed']}")
        
        if result.get('auto_stop'):
            print(f"\n🛑 AUTO-STOP ACTIONS:")
            print(f"   Stopped:  {result['auto_stop']['stopped']} instances")
            print(f"   Skipped:  {result['auto_stop']['skipped']} instances")
            print(f"   Failed:   {result['auto_stop']['failed']} instances")
        
        print(f"\n📈 Version: {result['version']}")
        print(f"⏱️  Execution completed successfully")
        print("\n" + "="*64 + "\n")
        
        # JSON output for programmatic parsing
        if os.environ.get("OUTPUT_JSON", "false").lower() == "true":
            print("\n📄 JSON OUTPUT:\n")
            print(json.dumps(result, indent=2))
        
        logger.info("GPU Watchdog execution completed successfully")
        sys.exit(0)
        
    except Exception as e:
        logger.error(f"GPU Watchdog execution failed: {str(e)}", exc_info=True)
        print(f"\n❌ ERROR: {str(e)}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
