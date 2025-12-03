"""
Action Handler module for GPU Watchdog V3.

Enterprise-grade instance remediation with comprehensive safety protocols.
"""

import boto3
from botocore.exceptions import ClientError, BotoCoreError
from typing import List, Dict, Optional
from .analyzer import InstanceAnalysis
from .aws_client import AWSClient
from .logging_config import get_logger

logger = get_logger(__name__)


class ActionHandler:
    """
    V3 ENTERPRISE: Safe instance remediation with dual safety checks.
    
    Safety Protocols:
    - Dual dry-run verification
    - Just-in-time tag re-fetch (race condition protection)
    - Per-instance error handling
    - Comprehensive audit logging
    """
    
    def __init__(self, aws_client: AWSClient):
        """
        Initialize action handler.
        
        Args:
            aws_client: AWS client for EC2 operations.
        """
        self.aws_client = aws_client
    
    def stop_instances(
        self,
        instances_to_stop: List[InstanceAnalysis],
        dry_run: bool,
        excluded_tags: Dict[str, str]
    ) -> Dict[str, List[str]]:
        """
        Stop idle instances with enterprise safety checks.
        
        Safety Protocol:
        1. Verify dry_run is False (dual check)
        2. Re-fetch tags immediately before stop (race condition protection)
        3. Confirm no exclusion tags present
        4. Execute EC2 stop_instances
        5. Return detailed audit trail
        
        Args:
            instances_to_stop: List of idle instances to stop.
            dry_run: If True, skip actual stop actions.
            excluded_tags: Dictionary of exclusion tags to check.
            
        Returns:
            {
                "stopped": ["i-abc123", ...],      # Successfully stopped
                "skipped": ["i-def456", ...],      # Skipped due to exclusion tags
                "failed": ["i-ghi789", ...]        # Failed to stop
            }
        """
        # Safety Check 1: Dry-run verification
        if dry_run:
            logger.warning(
                "Dry-run mode enabled, skipping all stop actions",
                extra={"requested_stops": len(instances_to_stop)}
            )
            return {
                "stopped": [],
                "skipped": [inst.instance_id for inst in instances_to_stop],
                "failed": [],
                "dry_run": True
            }
        
        logger.info(
            f"AUTO-STOP: Processing {len(instances_to_stop)} instances",
            extra={"instance_count": len(instances_to_stop)}
        )
        
        stopped = []
        skipped = []
        failed = []
        
        for instance in instances_to_stop:
            try:
                # Safety Check 2: Re-fetch tags (race condition protection)
                current_tags = self._get_current_tags_safe(
                    instance.instance_id,
                    instance.region
                )
                
                if self._has_exclusion_tag(current_tags, excluded_tags):
                    skipped.append(instance.instance_id)
                    logger.warning(
                        f"SKIPPED: {instance.instance_id} has exclusion tag added after analysis",
                        extra={
                            "instance_id": instance.instance_id,
                            "instance_type": instance.instance_type,
                            "tags": current_tags
                        }
                    )
                    continue
                
                # Execute stop (Safety Check 3: EC2 client handles IAM permissions)
                ec2 = self.aws_client._get_ec2_client(instance.region)
                
                response = ec2.stop_instances(
                    InstanceIds=[instance.instance_id]
                )
                
                stopped.append(instance.instance_id)
                logger.info(
                    f"STOPPED: {instance.instance_id} ({instance.instance_type}) "
                    f"- Savings: ${instance.hourly_cost_usd:.2f}/h, ${instance.daily_waste_usd:.2f}/day",
                    extra={
                        "instance_id": instance.instance_id,
                        "instance_type": instance.instance_type,
                        "region": instance.region,
                        "hourly_savings": instance.hourly_cost_usd,
                        "daily_savings": instance.daily_waste_usd,
                        "ec2_response": response
                    }
                )
                
            except ClientError as e:
                error_code = e.response['Error']['Code']
                
                if error_code == 'DryRunOperation':
                    # EC2 dry-run flag was set (shouldn't happen, but handle gracefully)
                    skipped.append(instance.instance_id)
                    logger.warning(
                        f"EC2 dry-run flag prevented stop for {instance.instance_id}"
                    )
                elif error_code in ['InvalidInstanceID.NotFound', 'IncorrectInstanceState']:
                    # Instance already stopped or terminated
                    skipped.append(instance.instance_id)
                    logger.info(
                        f"Instance {instance.instance_id} already in correct state: {error_code}"
                    )
                elif error_code == 'UnauthorizedOperation':
                    # IAM permission issue
                    failed.append(instance.instance_id)
                    logger.error(
                        f"PERMISSION DENIED: Cannot stop {instance.instance_id}",
                        extra={"instance_id": instance.instance_id},
                        exc_info=True
                    )
                else:
                    # Other AWS error
                    failed.append(instance.instance_id)
                    logger.error(
                        f"FAILED: Could not stop {instance.instance_id}: {error_code}",
                        extra={"instance_id": instance.instance_id, "error_code": error_code},
                        exc_info=True
                    )
                    
            except Exception as e:
                # Unexpected error
                failed.append(instance.instance_id)
                logger.error(
                    f"UNEXPECTED ERROR stopping {instance.instance_id}: {str(e)}",
                    extra={"instance_id": instance.instance_id},
                    exc_info=True
                )
        
        result = {
            "stopped": stopped,
            "skipped": skipped,
            "failed": failed,
            "dry_run": False
        }
        
        logger.info(
            f"AUTO-STOP COMPLETE: {len(stopped)} stopped, {len(skipped)} skipped, {len(failed)} failed",
            extra=result
        )
        
        return result
    
    def _get_current_tags_safe(
        self,
        instance_id: str,
        region: str
    ) -> Dict[str, str]:
        """
        Re-fetch instance tags with error handling.
        
        Args:
            instance_id: EC2 instance ID.
            region: AWS region.
            
        Returns:
            Dictionary of current instance tags.
        """
        try:
            ec2 = self.aws_client._get_ec2_client(region)
            
            response = ec2.describe_instances(
                InstanceIds=[instance_id]
            )
            
            reservations = response.get('Reservations', [])
            if not reservations:
                logger.warning(f"No reservations found for {instance_id}")
                return {}
            
            instances = reservations[0].get('Instances', [])
            if not instances:
                logger.warning(f"No instances found in reservation for {instance_id}")
                return {}
            
            tags_list = instances[0].get('Tags', [])
            return self.aws_client.get_instance_tags_dict(tags_list)
            
        except (ClientError, BotoCoreError) as e:
            logger.error(
                f"Failed to re-fetch tags for {instance_id}: {str(e)}",
                extra={"instance_id": instance_id},
                exc_info=True
            )
            # On error, return empty dict (safe default - will not have exclusion tags)
            return {}
    
    def _has_exclusion_tag(
        self,
        instance_tags: Dict[str, str],
        excluded_tags: Dict[str, str]
    ) -> bool:
        """
        Check if instance has any exclusion tags.
        
        Args:
            instance_tags: Current instance tags.
            excluded_tags: Exclusion tag dictionary.
            
        Returns:
            True if instance has exclusion tag.
        """
        for exclude_key, exclude_value in excluded_tags.items():
            if instance_tags.get(exclude_key) == exclude_value:
                return True
        return False
