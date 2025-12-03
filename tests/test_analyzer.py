"""
Unit tests for GPU Watchdog V3.

Enterprise-grade test coverage for business logic with mocked dependencies.
"""

import unittest
from unittest.mock import Mock, MagicMock, patch
from datetime import datetime
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from gpu_watchdog.analyzer import IdleInstanceAnalyzer, InstanceAnalysis
from gpu_watchdog.config import WatchdogConfig


class TestIdleDetection(unittest.TestCase):
    """Test suite for idle instance detection logic."""
    
    def setUp(self):
        """Set up mocked dependencies for isolated testing."""
        self.mock_aws_client = Mock()
        self.mock_pricing_client = Mock()

        
        # Mock pricing returns V3 dict format
        self.mock_pricing_client.get_instance_price.return_value = {
            "price": 1.0,
            "source": "cache"
        }
        
        # Mock config
        self.config = WatchdogConfig(
            aws_regions=["us-east-1"],
            cpu_threshold_percent=5.0,
            network_threshold_bytes=50_000_000,  # 50 MB
            evaluation_period_minutes=60,
            excluded_tags={},
            slack_webhook_url="https://hooks.slack.com/test",
            notification_enabled=True,
            auto_stop_enabled=False,
            dry_run_mode=True,
            log_level="ERROR"  # Suppress logs during tests
        )
        
        self.analyzer = IdleInstanceAnalyzer(
            self.config,
            self.mock_aws_client,
            self.mock_pricing_client
        )
    
    def test_case_1_high_cpu_not_idle(self):
        """Test Case 1: High CPU → Not Idle"""
        instance_data = {
            "InstanceId": "i-test-001",
            "InstanceType": "g5.xlarge",
            "Region": "us-east-1",
            "LaunchTime": datetime.utcnow(),
            "Tags": []
        }
        
        # Mock V3 batched metrics with HIGH CPU
        self.mock_aws_client.get_instance_metrics_batch.return_value = {
            "cpu_utilization": 85.0,  # HIGH
            "gpu_utilization": None,
            "network_in": 1000.0,
            "network_out": 1000.0,
            "disk_read_ops": 100.0,
            "disk_write_ops": 100.0,
            "disk_read_bytes": 1_000_000.0,
            "disk_write_bytes": 1_000_000.0
        }
        
        self.mock_aws_client.get_instance_tags_dict.return_value = {}
        
        analysis = self.analyzer.analyze_instance(instance_data)
        
        self.assertFalse(analysis.is_idle, "High CPU should not be classified as idle")
        self.assertEqual(analysis.detection_method, "cpu")
    
    def test_case_2_low_cpu_high_disk_not_idle(self):
        """Test Case 2: Low CPU + High Disk I/O → Not Idle (V2 Logic)"""
        instance_data = {
            "InstanceId": "i-test-002",
            "InstanceType": "g5.2xlarge",
            "Region": "us-east-1",
            "LaunchTime": datetime.utcnow(),
            "Tags": []
        }
        
        # Mock low CPU, HIGH disk I/O
        self.mock_aws_client.get_instance_metrics_batch.return_value = {
            "cpu_utilization": 3.0,  # LOW (below threshold)
            "gpu_utilization": None,
            "network_in": 1000.0,
            "network_out": 1000.0,
            "disk_read_ops": 5000.0,  # HIGH (threshold: 1000)
            "disk_write_ops": 3000.0,  # HIGH
            "disk_read_bytes": 10_000_000.0,
            "disk_write_bytes": 10_000_000.0
        }
        
        self.mock_aws_client.get_instance_tags_dict.return_value = {}
        
        analysis = self.analyzer.analyze_instance(instance_data)
        
        self.assertFalse(analysis.is_idle, "High disk I/O should prevent idle classification")
        self.assertEqual(analysis.detection_method, "disk_io",
                        "Should detect via disk I/O method")
        self.assertEqual(analysis.confidence_level, "high",
                        "Disk I/O detection should have high confidence")
    
    def test_case_3_all_low_metrics_idle(self):
        """Test Case 3: All Low Metrics → Idle"""
        instance_data = {
            "InstanceId": "i-test-003",
            "InstanceType": "g5.xlarge",
            "Region": "us-west-2",
            "LaunchTime": datetime.utcnow(),
            "Tags": []
        }
        
        # Mock all metrics LOW
        self.mock_aws_client.get_instance_metrics_batch.return_value = {
            "cpu_utilization": 2.0,  # LOW
            "gpu_utilization": None,
            "network_in": 1000.0,  # LOW
            "network_out": 1000.0,  # LOW
            "disk_read_ops": 50.0,  # LOW
            "disk_write_ops": 30.0,  # LOW
            "disk_read_bytes": 100_000.0,  # LOW
            "disk_write_bytes": 50_000.0  # LOW
        }
        
        self.mock_aws_client.get_instance_tags_dict.return_value = {}
        
        analysis = self.analyzer.analyze_instance(instance_data)
        
        self.assertTrue(analysis.is_idle, "All low metrics should classify as idle")
        self.assertGreater(analysis.daily_waste_usd, 0,
                           "Idle instance should have waste cost calculated")
    
    def test_case_4_tag_exclusion(self):
        """Test Case 4: Exclusion tag prevents idle classification"""
        # Configure exclusion tags
        self.config.excluded_tags = {"Environment": "Production"}
        self.analyzer = IdleInstanceAnalyzer(
            self.config,
            self.mock_aws_client,
            self.mock_pricing_client
        )
        
        instance_data = {
            "InstanceId": "i-test-004",
            "InstanceType": "g5.xlarge",
            "Region": "us-east-1",
            "LaunchTime": datetime.utcnow(),
            "Tags": [{"Key": "Environment", "Value": "Production"}]
        }
        
        # Mock all metrics LOW (would normally be idle)
        self.mock_aws_client.get_instance_metrics_batch.return_value = {
            "cpu_utilization": 1.0,
            "gpu_utilization": None,
            "network_in": 500.0,
            "network_out": 500.0,
            "disk_read_ops": 10.0,
            "disk_write_ops": 10.0,
            "disk_read_bytes": 10_000.0,
            "disk_write_bytes": 10_000.0
        }
        
        self.mock_aws_client.get_instance_tags_dict.return_value = {
            "Environment": "Production"
        }
        
        analysis = self.analyzer.analyze_instance(instance_data)
        
        self.assertIsNotNone(analysis.exclusion_reason,
                            "Instance should have exclusion reason")
        self.assertIn("Environment=Production", analysis.exclusion_reason,
                     "Exclusion reason should mention the tag")
    
    def test_case_5_gpu_metrics_override(self):
        """Test Case 5: GPU metrics (if available) take priority"""
        instance_data = {
            "InstanceId": "i-test-005",
            "InstanceType": "p3.2xlarge",
            "Region": "us-east-1",
            "LaunchTime": datetime.utcnow(),
            "Tags": []
        }
        
        # Mock HIGH GPU utilization (overrides low CPU)
        self.mock_aws_client.get_instance_metrics_batch.return_value = {
            "cpu_utilization": 3.0,  # LOW
            "gpu_utilization": 95.0,  # HIGH
            "network_in": 1000.0,
            "network_out": 1000.0,
            "disk_read_ops": 100.0,
            "disk_write_ops": 100.0,
            "disk_read_bytes": 1_000_000.0,
            "disk_write_bytes": 1_000_000.0
        }
        
        self.mock_aws_client.get_instance_tags_dict.return_value = {}
        
        analysis = self.analyzer.analyze_instance(instance_data)
        
        self.assertFalse(analysis.is_idle, "High GPU should prevent idle classification")
        self.assertEqual(analysis.detection_method, "gpu",
                        "Should detect via GPU method (highest priority)")
        self.assertEqual(analysis.confidence_level, "high",
                        "GPU detection should have high confidence")
    
    def test_case_6_high_network_not_idle(self):
        """Test Case 6: High network activity → Not Idle"""
        instance_data = {
            "InstanceId": "i-test-006",
            "InstanceType": "g5.4xlarge",
            "Region": "us-east-1",
            "LaunchTime": datetime.utcnow(),
            "Tags": []
        }
        
        # Mock low CPU/disk but HIGH network
        self.mock_aws_client.get_instance_metrics_batch.return_value = {
            "cpu_utilization": 2.0,  # LOW
            "gpu_utilization": None,
            "network_in": 30_000_000.0,  # 30 MB
            "network_out": 25_000_000.0,  # 25 MB (total > 50 MB threshold)
            "disk_read_ops": 50.0,  # LOW
            "disk_write_ops": 30.0,  # LOW
            "disk_read_bytes": 100_000.0,
            "disk_write_bytes": 50_000.0
        }
        
        self.mock_aws_client.get_instance_tags_dict.return_value = {}
        
        analysis = self.analyzer.analyze_instance(instance_data)
        
        self.assertFalse(analysis.is_idle, "High network should prevent idle classification")
        self.assertEqual(analysis.detection_method, "network",
                        "Should detect via network method")
        self.assertEqual(analysis.confidence_level, "medium",
                        "Network detection should have medium confidence")


class TestPricingDefensiveParsing(unittest.TestCase):
    """Test suite for defensive pricing parser."""
    
    def test_pricing_returns_dict_format(self):
        """Test that pricing client returns dict with source tracking."""
        from gpu_watchdog.pricing import PricingClient
        
        with patch('boto3.client'):
            pricing_client = PricingClient(cache_ttl_hours=24, s3_bucket="test-bucket")
            
            # Test cache hit
            pricing_client.cache = {
                "g5.xlarge_us-east-1_Linux": {
                    "price": 1.006,
                    "timestamp": datetime.utcnow().isoformat() + 'Z',
                    "source": "api_live"
                }
            }
            
            result = pricing_client.get_instance_price("g5.xlarge", "us-east-1")
            
            self.assertIsInstance(result, dict, "Should return dict")
            self.assertIn("price", result, "Should contain price key")
            self.assertIn("source", result, "Should contain source key")
            self.assertEqual(result["source"], "cache", "Should indicate cache source")


if __name__ == '__main__':
    unittest.main(verbosity=2)
