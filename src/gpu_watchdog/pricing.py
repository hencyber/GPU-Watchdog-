"""
Pricing module for GPU Watchdog V2.

S3-persisted cache for cold-start resilience.
Survives Lambda container recycling to minimize API calls and prevent throttling.
"""

import boto3
import json
import os
from botocore.exceptions import ClientError, BotoCoreError
from typing import Optional, Dict
from datetime import datetime, timedelta
from .logging_config import get_logger

logger = get_logger(__name__)


# AWS region name mapping (API uses full names, not codes)
REGION_NAME_MAP = {
    "us-east-1": "US East (N. Virginia)",
    "us-east-2": "US East (Ohio)",
    "us-west-1": "US West (N. California)",
    "us-west-2": "US West (Oregon)",
    "eu-west-1": "EU (Ireland)",
    "eu-west-2": "EU (London)",
    "eu-west-3": "EU (Paris)",
    "eu-central-1": "EU (Frankfurt)",
    "eu-north-1": "EU (Stockholm)",
    "ap-south-1": "Asia Pacific (Mumbai)",
    "ap-northeast-1": "Asia Pacific (Tokyo)",
    "ap-northeast-2": "Asia Pacific (Seoul)",
    "ap-northeast-3": "Asia Pacific (Osaka)",
    "ap-southeast-1": "Asia Pacific (Singapore)",
    "ap-southeast-2": "Asia Pacific (Sydney)",
    "ca-central-1": "Canada (Central)",
    "sa-east-1": "South America (Sao Paulo)",
}

# Minimal fallback pricing for critical GPU instance types (USD/hour)
# Only used if AWS Price List API is unavailable
FALLBACK_PRICING = {
    "p3.2xlarge": 3.06,
    "p3.8xlarge": 12.24,
    "p3.16xlarge": 24.48,
    "p4d.24xlarge": 32.77,
    "g4dn.xlarge": 0.526,
    "g4dn.2xlarge": 0.752,
    "g4dn.4xlarge": 1.204,
    "g4dn.12xlarge": 3.912,
    "g5.xlarge": 1.006,
    "g5.2xlarge": 1.212,
    "g5.4xlarge": 1.624,
    "g5.8xlarge": 2.448,
    # Generic fallback for unknown types
    "default": 0.10,
}

# Cache file version for compatibility
CACHE_VERSION = "2.0"


class PricingClient:
    """
    AWS EC2 pricing client with S3-persisted cache.
    
    V2 Enhancement: Cache survives Lambda cold starts by persisting to S3.
    Reduces API calls from 500/execution to ~10/day.
    """
    
    def __init__(
        self, 
        cache_ttl_hours: int = 24,
        s3_bucket: Optional[str] = None,
        cache_key: str = "pricing_cache.json"
    ):
        """
        Initialize pricing client with S3 persistence.
        
        Args:
            cache_ttl_hours: Cache time-to-live in hours (default: 24).
            s3_bucket: S3 bucket for cache persistence (uses STATE_BUCKET_NAME env var if not provided).
            cache_key: S3 object key for cache file.
        """
        # Pricing API is only available in us-east-1
        self.pricing_client = boto3.client('pricing', region_name='us-east-1')
        self.s3_client = boto3.client('s3')
        
        self.cache_ttl = timedelta(hours=cache_ttl_hours)
        self.cache_key = cache_key
        
        # Determine S3 bucket
        self.s3_bucket = s3_bucket or os.environ.get('STATE_BUCKET_NAME')
        
        # Load cache from S3 (if available)
        self.cache: Dict[str, Dict] = self._load_cache_from_s3()
        self.cache_modified = False  # Track if cache needs saving
        
        logger.info(
            f"Initialized PricingClient: ttl={cache_ttl_hours}h, "
            f"s3_bucket={self.s3_bucket}, cached_items={len(self.cache)}"
        )
    
    def _load_cache_from_s3(self) -> Dict[str, Dict]:
        """
        Load pricing cache from S3.
        
        Returns:
            Loaded cache dictionary or empty dict if not available.
        """
        if not self.s3_bucket:
            logger.warning("No S3 bucket configured for pricing cache persistence")
            return {}
        
        try:
            response = self.s3_client.get_object(
                Bucket=self.s3_bucket,
                Key=self.cache_key
            )
            
            cache_data = json.loads(response['Body'].read().decode('utf-8'))
            
            # Validate cache version
            if cache_data.get('version') != CACHE_VERSION:
                logger.warning(
                    f"Cache version mismatch: {cache_data.get('version')} != {CACHE_VERSION}, "
                    "starting fresh"
                )
                return {}
            
            # Filter expired entries
            prices = cache_data.get('prices', {})
            current_time = datetime.utcnow()
            valid_cache = {}
            
            for key, entry in prices.items():
                try:
                    timestamp = datetime.fromisoformat(entry['timestamp'].replace('Z', '+00:00'))
                    age = current_time - timestamp.replace(tzinfo=None)
                    
                    if age < self.cache_ttl:
                        valid_cache[key] = entry
                except (ValueError, KeyError) as e:
                    logger.warning(f"Invalid cache entry for {key}: {e}")
                    continue
            
            logger.info(
                f"Loaded {len(valid_cache)} valid price entries from S3 cache "
                f"({len(prices) - len(valid_cache)} expired)",
                extra={"loaded": len(valid_cache), "expired": len(prices) - len(valid_cache)}
            )
            
            return valid_cache
            
        except self.s3_client.exceptions.NoSuchKey:
            logger.info("No existing pricing cache in S3, starting fresh")
            return {}
        
        except (ClientError, BotoCoreError) as e:
            logger.error(
                f"Failed to load pricing cache from S3: {str(e)}",
                exc_info=True
            )
            return {}
        
        except Exception as e:
            logger.error(
                f"Unexpected error loading pricing cache: {str(e)}",
                exc_info=True
            )
            return {}
    
    def save_cache(self) -> bool:
        """
        Save pricing cache to S3.
        
        Should be called at the end of Lambda execution to persist updates.
        
        Returns:
            True if save successful.
        """
        if not self.s3_bucket:
            logger.warning("No S3 bucket configured, cannot save pricing cache")
            return False
        
        if not self.cache_modified:
            logger.debug("Cache not modified, skipping S3 save")
            return True
        
        try:
            cache_data = {
                'version': CACHE_VERSION,
                'updated_at': datetime.utcnow().isoformat() + 'Z',
                'prices': self.cache
            }
            
            cache_json = json.dumps(cache_data, indent=2)
            
            self.s3_client.put_object(
                Bucket=self.s3_bucket,
                Key=self.cache_key,
                Body=cache_json.encode('utf-8'),
                ContentType='application/json'
            )
            
            logger.info(
                f"Saved pricing cache to S3: {len(self.cache)} entries",
                extra={"cached_items": len(self.cache)}
            )
            
            self.cache_modified = False
            return True
            
        except (ClientError, BotoCoreError) as e:
            logger.error(
                f"Failed to save pricing cache to S3: {str(e)}",
                exc_info=True
            )
            return False
        
        except Exception as e:
            logger.error(
                f"Unexpected error saving pricing cache: {str(e)}",
                exc_info=True
            )
            return False
    
    def get_instance_price(
        self,
        instance_type: str,
        region: str,
        operating_system: str = "Linux"
    ) -> Dict[str, any]:
        """
        V3 ENTERPRISE: Get hourly on-demand price with defensive parsing.
        
        Returns dict with price and source for transparency/auditing.
        
        Args:
            instance_type: EC2 instance type (e.g., "g5.xlarge").
            region: AWS region code (e.g., "us-east-1").
            operating_system: Operating system (default: "Linux").
            
        Returns:
            {
                "price": float,  # USD per hour
                "source": str    # "api_live" | "cache" | "api_parse_error" | "api_no_data" | "fallback"
            }
        """
        cache_key = f"{instance_type}_{region}_{operating_system}"
        
        # Check cache first
        if cache_key in self.cache:
            cached_data = self.cache[cache_key]
            try:
                timestamp = datetime.fromisoformat(cached_data['timestamp'].replace('Z', '+00:00'))
                cache_age = datetime.utcnow() - timestamp.replace(tzinfo=None)
                
                if cache_age < self.cache_ttl:
                    logger.debug(
                        f"Cache HIT for {cache_key} (age: {cache_age.total_seconds() / 3600:.1f}h)",
                        extra={"cache_key": cache_key, "cache_age_hours": cache_age.total_seconds() / 3600}
                    )
                    return {
                        "price": cached_data["price"],
                        "source": "cache"
                    }
                else:
                    # Cache expired
                    logger.debug(f"Cache EXPIRED for {cache_key}")
                    del self.cache[cache_key]
                    self.cache_modified = True
            except (ValueError, KeyError) as e:
                logger.warning(f"Invalid cache entry for {cache_key}: {e}")
                del self.cache[cache_key]
                self.cache_modified = True
        
        # Cache miss - query API
        logger.debug(f"Cache MISS for {cache_key}, querying AWS Price List API")
        pricing_result = self._query_price_api(instance_type, region, operating_system)
        
        # Cache the result
        self.cache[cache_key] = {
            "price": pricing_result["price"],
            "timestamp": datetime.utcnow().isoformat() + 'Z',
            "source": pricing_result["source"]
        }
        self.cache_modified = True
        
        return pricing_result
    
    def _query_price_api(
        self,
        instance_type: str,
        region: str,
        operating_system: str
    ) -> Dict[str, any]:
        """
        V3 ENTERPRISE: Query AWS Price List API with defensive JSON parsing.
        
        Bulletproof against AWS API schema changes with comprehensive error handling.
        
        Args:
            instance_type: EC2 instance type.
            region: AWS region code.
            operating_system: Operating system.
            
        Returns:
            {"price": float, "source": str}
        """
        try:
            # Convert region code to full name
            location = REGION_NAME_MAP.get(region)
            
            if not location:
                logger.warning(
                    f"Unknown region {region}, using fallback pricing",
                    extra={"region": region, "instance_type": instance_type}
                )
                return self._get_fallback_price(instance_type, source="unknown_region")
            
            # Build filters for Price List API
            filters = [
                {"Type": "TERM_MATCH", "Field": "instanceType", "Value": instance_type},
                {"Type": "TERM_MATCH", "Field": "location", "Value": location},
                {"Type": "TERM_MATCH", "Field": "operatingSystem", "Value": operating_system},
                {"Type": "TERM_MATCH", "Field": "tenancy", "Value": "Shared"},
                {"Type": "TERM_MATCH", "Field": "capacitystatus", "Value": "Used"},
                {"Type": "TERM_MATCH", "Field": "preInstalledSw", "Value": "NA"},
            ]
            
            response = self.pricing_client.get_products(
                ServiceCode='AmazonEC2',
                Filters=filters,
                MaxResults=1
            )
            
            price_list = response.get('PriceList', [])
            
            if not price_list:
                logger.warning(
                    f"No pricing data found for {instance_type} in {region}",
                    extra={"instance_type": instance_type, "region": region}
                )
                return self._get_fallback_price(instance_type, source="api_no_data")
            
            # V3 DEFENSIVE PARSING: Wrap complex JSON navigation in safety net
            try:
                price_item = json.loads(price_list[0])
                
                # Use .get() with defaults instead of direct dict access
                terms = price_item.get('terms', {})
                on_demand = terms.get('OnDemand', {})
                
                if not on_demand:
                    logger.warning(
                        f"No OnDemand pricing for {instance_type}",
                        extra={"instance_type": instance_type}
                    )
                    return self._get_fallback_price(instance_type, source="api_no_ondemand")
                
                # Navigate nested structure defensively
                for offer_term in on_demand.values():
                    price_dimensions = offer_term.get('priceDimensions', {})
                    
                    for dimension in price_dimensions.values():
                        price_per_unit = dimension.get('pricePerUnit', {})
                        usd_price = price_per_unit.get('USD')
                        
                        if usd_price:
                            try:
                                price = float(usd_price)
                                logger.info(
                                    f"Retrieved price for {instance_type} in {region}: ${price:.4f}/hour",
                                    extra={"instance_type": instance_type, "region": region, "price": price}
                                )
                                return {"price": price, "source": "api_live"}
                            except (ValueError, TypeError) as convert_error:
                                logger.error(
                                    f"Failed to convert price to float for {instance_type}: {usd_price}",
                                    extra={"raw_value": usd_price}
                                )
                                continue
                
                # Reached end of pricing structure without finding price
                raise ValueError("No valid price found in response structure")
                
            except (KeyError, IndexError, ValueError, TypeError, json.JSONDecodeError) as parse_error:
                # SAFETY NET: Log raw payload for debugging and fallback
                logger.error(
                    f"Failed to parse AWS Pricing API response for {instance_type}: {type(parse_error).__name__}: {str(parse_error)}",
                    extra={
                        "instance_type": instance_type,
                        "region": region,
                        "error_type": type(parse_error).__name__,
                        "raw_payload_preview": str(price_list[0])[:500]  # First 500 chars for debugging
                    },
                    exc_info=True
                )
                return self._get_fallback_price(instance_type, source="api_parse_error")
            
        except (ClientError, BotoCoreError) as api_error:
            logger.error(
                f"AWS Pricing API error for {instance_type}: {str(api_error)}",
                extra={"instance_type": instance_type, "region": region},
                exc_info=True
            )
            return self._get_fallback_price(instance_type, source="api_failure")
        
        except Exception as unexpected_error:
            # Catch-all for truly unexpected errors
            logger.error(
                f"Unexpected error querying pricing for {instance_type}: {str(unexpected_error)}",
                extra={"instance_type": instance_type},
                exc_info=True
            )
            return self._get_fallback_price(instance_type, source="unexpected_error")
    
    def _get_fallback_price(self, instance_type: str, source: str = "fallback") -> Dict[str, any]:
        """
        V3 ENTERPRISE: Get fallback price with source tracking.
        
        Args:
            instance_type: EC2 instance type.
            source: Reason for fallback (for auditing).
            
        Returns:
            {"price": float, "source": str}
        """
        price = FALLBACK_PRICING.get(instance_type, FALLBACK_PRICING["default"])
        
        logger.warning(
            f"Using fallback pricing for {instance_type}: ${price}/hour (source: {source})",
            extra={"instance_type": instance_type, "price": price, "source": source}
        )
        
        return {"price": price, "source": source}
    
    def get_cache_stats(self) -> Dict[str, any]:
        """
        Get cache statistics.
        
        Returns:
            Dictionary with cache metrics.
        """
        return {
            "cached_items": len(self.cache),
            "cache_ttl_hours": int(self.cache_ttl.total_seconds() / 3600),
            "cache_modified": self.cache_modified,
            "s3_persistence_enabled": self.s3_bucket is not None
        }
