"""
Rate limiter with Redis backend and in-memory fallback
"""
import time
import logging
import json
from typing import Optional, Tuple, Dict
from datetime import datetime
from collections import defaultdict, deque

import redis.asyncio as redis


logger = logging.getLogger(__name__)


class InMemoryStore:
    """Fallback in-memory store when Redis is unavailable"""

    def __init__(self):
        self.requests: Dict[str, deque] = defaultdict(deque)
        self.blocked: Dict[str, float] = {}  # dev_eui -> block_until_timestamp

    def add_request(self, dev_eui: str, timestamp: float, window_seconds: int):
        """Add a request and cleanup old ones"""
        cutoff = timestamp - window_seconds
        # Remove old requests
        while self.requests[dev_eui] and self.requests[dev_eui][0] < cutoff:
            self.requests[dev_eui].popleft()
        # Add new request
        self.requests[dev_eui].append(timestamp)

    def count_requests(self, dev_eui: str, window_seconds: int) -> int:
        """Count requests in the current window"""
        cutoff = time.time() - window_seconds
        # Cleanup old requests
        while self.requests[dev_eui] and self.requests[dev_eui][0] < cutoff:
            self.requests[dev_eui].popleft()
        return len(self.requests[dev_eui])

    def is_blocked(self, dev_eui: str) -> bool:
        """Check if device is blocked"""
        if dev_eui in self.blocked:
            if time.time() < self.blocked[dev_eui]:
                return True
            else:
                # Block expired
                del self.blocked[dev_eui]
        return False

    def block_device(self, dev_eui: str, duration_seconds: int):
        """Block a device for specified duration"""
        self.blocked[dev_eui] = time.time() + duration_seconds

    def unblock_device(self, dev_eui: str):
        """Unblock a device"""
        if dev_eui in self.blocked:
            del self.blocked[dev_eui]

    def get_metrics(self) -> dict:
        """Get current metrics"""
        return {
            "type": "in_memory",
            "tracked_devices": len(self.requests),
            "blocked_devices": len(self.blocked)
        }


class RateLimiter:
    """
    Rate limiter with Redis primary store and in-memory fallback
    Implements sliding window rate limiting per dev_eui
    """

    def __init__(
        self,
        redis_client: Optional[redis.Redis],
        max_requests: int = 15,
        window_seconds: int = 600,
        block_duration_seconds: int = 900
    ):
        self.redis_client = redis_client
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.block_duration_seconds = block_duration_seconds

        # Fallback in-memory store
        self.memory_store = InMemoryStore()

        # Track which store is being used
        self.using_redis = redis_client is not None

        if not self.using_redis:
            logger.warning(json.dumps({
                "event": "rate_limiter_fallback_mode",
                "message": "Using in-memory store (not persistent)",
                "timestamp": datetime.utcnow().isoformat()
            }))

    async def check_rate_limit(self, dev_eui: str) -> Tuple[bool, Optional[str]]:
        """
        Check if request is allowed for this dev_eui
        Returns: (allowed: bool, reason: Optional[str])
        """
        current_time = time.time()

        try:
            if self.using_redis and self.redis_client:
                return await self._check_redis(dev_eui, current_time)
        except Exception as e:
            logger.error(json.dumps({
                "event": "redis_error_fallback_to_memory",
                "dev_eui": dev_eui,
                "error": str(e),
                "timestamp": datetime.utcnow().isoformat()
            }))
            # Fallback to memory on Redis error
            self.using_redis = False

        # Use in-memory store
        return self._check_memory(dev_eui, current_time)

    async def _check_redis(self, dev_eui: str, current_time: float) -> Tuple[bool, Optional[str]]:
        """Check rate limit using Redis"""
        block_key = f"blocked:{dev_eui}"
        count_key = f"requests:{dev_eui}"

        # Check if blocked
        is_blocked = await self.redis_client.exists(block_key)
        if is_blocked:
            ttl = await self.redis_client.ttl(block_key)
            return False, f"Device blocked for {ttl} more seconds due to rate limit violation"

        # Use sorted set for sliding window
        # Remove old entries
        cutoff = current_time - self.window_seconds
        await self.redis_client.zremrangebyscore(count_key, 0, cutoff)

        # Count requests in window
        count = await self.redis_client.zcard(count_key)

        if count >= self.max_requests:
            # Block the device
            await self.redis_client.setex(
                block_key,
                self.block_duration_seconds,
                "blocked"
            )

            logger.warning(json.dumps({
                "event": "device_blocked",
                "dev_eui": dev_eui,
                "request_count": count,
                "max_allowed": self.max_requests,
                "window_seconds": self.window_seconds,
                "block_duration": self.block_duration_seconds,
                "store": "redis",
                "timestamp": datetime.utcnow().isoformat()
            }))

            return False, f"Rate limit exceeded: {count}/{self.max_requests} requests in {self.window_seconds}s. Blocked for {self.block_duration_seconds}s"

        # Add current request to sorted set
        await self.redis_client.zadd(count_key, {str(current_time): current_time})
        # Set expiry on the count key
        await self.redis_client.expire(count_key, self.window_seconds + self.block_duration_seconds)

        return True, None

    def _check_memory(self, dev_eui: str, current_time: float) -> Tuple[bool, Optional[str]]:
        """Check rate limit using in-memory store"""
        # Check if blocked
        if self.memory_store.is_blocked(dev_eui):
            return False, f"Device blocked due to rate limit violation (in-memory mode)"

        # Count requests in window
        count = self.memory_store.count_requests(dev_eui, self.window_seconds)

        if count >= self.max_requests:
            # Block the device
            self.memory_store.block_device(dev_eui, self.block_duration_seconds)

            logger.warning(json.dumps({
                "event": "device_blocked",
                "dev_eui": dev_eui,
                "request_count": count,
                "max_allowed": self.max_requests,
                "window_seconds": self.window_seconds,
                "block_duration": self.block_duration_seconds,
                "store": "in_memory",
                "timestamp": datetime.utcnow().isoformat()
            }))

            return False, f"Rate limit exceeded: {count}/{self.max_requests} requests in {self.window_seconds}s. Blocked for {self.block_duration_seconds}s"

        # Add current request
        self.memory_store.add_request(dev_eui, current_time, self.window_seconds)

        return True, None

    async def unblock_device(self, dev_eui: str):
        """Manually unblock a device"""
        if self.using_redis and self.redis_client:
            try:
                block_key = f"blocked:{dev_eui}"
                await self.redis_client.delete(block_key)
                logger.info(json.dumps({
                    "event": "device_unblocked",
                    "dev_eui": dev_eui,
                    "store": "redis",
                    "timestamp": datetime.utcnow().isoformat()
                }))
                return
            except Exception as e:
                logger.error(json.dumps({
                    "event": "redis_unblock_error",
                    "dev_eui": dev_eui,
                    "error": str(e),
                    "timestamp": datetime.utcnow().isoformat()
                }))

        # Fallback to memory
        self.memory_store.unblock_device(dev_eui)
        logger.info(json.dumps({
            "event": "device_unblocked",
            "dev_eui": dev_eui,
            "store": "in_memory",
            "timestamp": datetime.utcnow().isoformat()
        }))

    async def get_metrics(self) -> dict:
        """Get rate limiter metrics"""
        if self.using_redis and self.redis_client:
            try:
                # Count blocked devices
                blocked_keys = []
                async for key in self.redis_client.scan_iter(match="blocked:*"):
                    blocked_keys.append(key)

                return {
                    "type": "redis",
                    "blocked_devices": len(blocked_keys),
                    "config": {
                        "max_requests": self.max_requests,
                        "window_seconds": self.window_seconds,
                        "block_duration_seconds": self.block_duration_seconds
                    }
                }
            except Exception as e:
                logger.error(json.dumps({
                    "event": "metrics_error",
                    "error": str(e),
                    "timestamp": datetime.utcnow().isoformat()
                }))

        # Return memory metrics
        metrics = self.memory_store.get_metrics()
        metrics["config"] = {
            "max_requests": self.max_requests,
            "window_seconds": self.window_seconds,
            "block_duration_seconds": self.block_duration_seconds
        }
        return metrics