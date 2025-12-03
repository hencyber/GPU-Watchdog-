"""
Notifier module for GPU Watchdog.

Handles formatting and delivery of Slack notifications for idle instances.
"""

import json
import requests
from typing import List, Dict, Any
from datetime import datetime
from .analyzer import InstanceAnalysis
from .logging_config import get_logger

logger = get_logger(__name__)


class SlackNotifier:
    """
    Sends formatted notifications to Slack about idle EC2 instances.
    
    Uses Slack's Block Kit for rich message formatting.
    """
    
    def __init__(self, webhook_url: str):
        """
        Initialize Slack notifier.
        
        Args:
            webhook_url: Slack incoming webhook URL.
        """
        self.webhook_url = webhook_url
    
    def send_idle_alert(
        self,
        idle_instances: List[InstanceAnalysis],
        total_savings: Dict[str, float]
    ) -> bool:
        """
        Send alert about idle instances to Slack.
        
        Args:
            idle_instances: List of idle instance analyses.
            total_savings: Dictionary with savings calculations.
            
        Returns:
            True if notification sent successfully.
        """
        if not idle_instances:
            logger.info("No idle instances to report")
            return True
        
        try:
            message = self._build_slack_message(idle_instances, total_savings)
            response = requests.post(
                self.webhook_url,
                json=message,
                headers={"Content-Type": "application/json"},
                timeout=10
            )
            
            if response.status_code == 200:
                logger.info(
                    f"Successfully sent Slack notification for {len(idle_instances)} idle instances",
                    extra={"idle_count": len(idle_instances)}
                )
                return True
            else:
                logger.error(
                    f"Slack notification failed: {response.status_code} - {response.text}",
                    extra={"status_code": response.status_code}
                )
                return False
                
        except Exception as e:
            logger.error(
                f"Failed to send Slack notification: {str(e)}",
                exc_info=True
            )
            return False
    
    def _build_slack_message(
        self,
        idle_instances: List[InstanceAnalysis],
        total_savings: Dict[str, float]
    ) -> Dict[str, Any]:
        """
        Build Slack message payload using Block Kit.
        
        Args:
            idle_instances: List of idle instances.
            total_savings: Savings calculations.
            
        Returns:
            Slack message payload dictionary.
        """
        # Sort instances by daily waste (highest first)
        sorted_instances = sorted(
            idle_instances,
            key=lambda x: x.daily_waste_usd,
            reverse=True
        )
        
        blocks = []
        
        # Header block
        blocks.append({
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"🚨 GPU Watchdog Alert: {len(idle_instances)} Idle Instance{'s' if len(idle_instances) > 1 else ''} Detected",
                "emoji": True
            }
        })
        
        # Summary block
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Potential Monthly Savings:* ${total_savings['monthly_usd']:,.2f}\n"
                        f"*Potential Yearly Savings:* ${total_savings['yearly_usd']:,.2f}\n"
                        f"_Detected at {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC_"
            }
        })
        
        blocks.append({"type": "divider"})
        
        # Instance details (limit to top 10 to avoid message size limits)
        for instance in sorted_instances[:10]:
            blocks.extend(self._build_instance_block(instance))
        
        if len(sorted_instances) > 10:
            blocks.append({
                "type": "context",
                "elements": [{
                    "type": "mrkdwn",
                    "text": f"_... and {len(sorted_instances) - 10} more idle instances_"
                }]
            })
        
        # Call to action
        blocks.append({"type": "divider"})
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": "*Recommended Actions:*\n"
                        "• Review these instances in the AWS Console\n"
                        "• Stop or terminate unused instances\n"
                        "• Add `DoNotStop=true` tag to exclude from future scans\n"
                        "• Consider using Auto Stop configurations"
            }
        })
        
        return {
            "blocks": blocks,
            "text": f"GPU Watchdog Alert: {len(idle_instances)} idle instances detected"
        }
    
    def _build_instance_block(self, instance: InstanceAnalysis) -> List[Dict[str, Any]]:
        """
        Build Slack blocks for a single instance.
        
        Args:
            instance: Instance analysis result.
            
        Returns:
            List of Slack block dictionaries.
        """
        # Format uptime
        uptime_str = self._format_uptime(instance.uptime_hours)
        
        # CPU status with emoji
        cpu_status = "✅ N/A" if instance.cpu_utilization is None else f"📉 {instance.cpu_utilization:.1f}%"
        
        # Network status
        network_total_mb = (instance.network_in_bytes + instance.network_out_bytes) / (1024 * 1024)
        network_status = f"📊 {network_total_mb:.2f} MB"
        
        # Cost emoji
        cost_emoji = "💰" if instance.daily_waste_usd < 50 else "🔥"
        
        blocks = [
            {
                "type": "section",
                "fields": [
                    {
                        "type": "mrkdwn",
                        "text": f"*Instance:*\n`{instance.instance_id}`"
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*Type:*\n{instance.instance_type}"
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*Region:*\n{instance.region}"
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*Uptime:*\n{uptime_str}"
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*CPU Avg:*\n{cpu_status}"
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*Network:*\n{network_status}"
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*Daily Waste:*\n{cost_emoji} ${instance.daily_waste_usd:.2f}"
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*Monthly Waste:*\n{cost_emoji} ${instance.monthly_waste_usd:.2f}"
                    }
                ]
            }
        ]
        
        # Add tags if present
        if instance.tags:
            tag_text = ", ".join([f"`{k}={v}`" for k, v in list(instance.tags.items())[:3]])
            blocks.append({
                "type": "context",
                "elements": [{
                    "type": "mrkdwn",
                    "text": f"Tags: {tag_text}"
                }]
            })
        
        blocks.append({"type": "divider"})
        
        return blocks
    
    def _format_uptime(self, hours: float) -> str:
        """
        Format uptime hours into human-readable string.
        
        Args:
            hours: Uptime in hours.
            
        Returns:
            Formatted string (e.g., "2d 5h", "3h 20m").
        """
        if hours < 1:
            minutes = int(hours * 60)
            return f"{minutes}m"
        elif hours < 24:
            h = int(hours)
            m = int((hours - h) * 60)
            return f"{h}h {m}m"
        else:
            days = int(hours / 24)
            remaining_hours = int(hours % 24)
            return f"{days}d {remaining_hours}h"
    
    def send_test_message(self) -> bool:
        """
        Send a test message to verify Slack integration.
        
        Returns:
            True if test message sent successfully.
        """
        try:
            message = {
                "text": "✅ GPU Watchdog is configured correctly!",
                "blocks": [
                    {
                        "type": "header",
                        "text": {
                            "type": "plain_text",
                            "text": "✅ GPU Watchdog Test",
                            "emoji": True
                        }
                    },
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": "Your GPU Watchdog is properly configured and ready to detect idle instances!\n\n"
                                    f"_Test sent at {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC_"
                        }
                    }
                ]
            }
            
            response = requests.post(
                self.webhook_url,
                json=message,
                headers={"Content-Type": "application/json"},
                timeout=10
            )
            
            return response.status_code == 200
            
        except Exception as e:
            logger.error(f"Failed to send test message: {str(e)}", exc_info=True)
            return False
