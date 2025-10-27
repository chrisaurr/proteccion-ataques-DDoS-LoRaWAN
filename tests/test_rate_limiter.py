"""
Unit tests for rate limiter with in-memory fallback
"""
import pytest
import time
from app.rate_limiter import RateLimiter, InMemoryStore


class TestInMemoryStore:
    """Test in-memory store functionality"""

    def test_add_and_count_requests(self):
        """Test adding requests and counting them in window"""
        store = InMemoryStore()
        dev_eui = "70B3D57ED0070407"
        window = 10

        # Add 5 requests
        current_time = time.time()
        for i in range(5):
            store.add_request(dev_eui, current_time + i, window)

        # Should count all 5
        count = store.count_requests(dev_eui, window)
        assert count == 5

    def test_request_expiry(self):
        """Test that old requests are removed from window"""
        store = InMemoryStore()
        dev_eui = "70B3D57ED0070407"
        window = 5

        current_time = time.time()

        # Add old request (outside window)
        store.add_request(dev_eui, current_time - 10, window)

        # Add new request
        store.add_request(dev_eui, current_time, window)

        # Should only count the new one
        count = store.count_requests(dev_eui, window)
        assert count == 1

    def test_blocking(self):
        """Test device blocking functionality"""
        store = InMemoryStore()
        dev_eui = "70B3D57ED0070407"

        # Should not be blocked initially
        assert not store.is_blocked(dev_eui)

        # Block device for 1 second
        store.block_device(dev_eui, 1)
        assert store.is_blocked(dev_eui)

        # Wait for block to expire
        time.sleep(1.1)
        assert not store.is_blocked(dev_eui)

    def test_manual_unblock(self):
        """Test manual unblocking"""
        store = InMemoryStore()
        dev_eui = "70B3D57ED0070407"

        # Block device
        store.block_device(dev_eui, 60)
        assert store.is_blocked(dev_eui)

        # Unblock
        store.unblock_device(dev_eui)
        assert not store.is_blocked(dev_eui)

    def test_metrics(self):
        """Test metrics collection"""
        store = InMemoryStore()

        # Add requests for different devices
        store.add_request("dev1", time.time(), 10)
        store.add_request("dev2", time.time(), 10)
        store.block_device("dev1", 60)

        metrics = store.get_metrics()

        assert metrics["type"] == "in_memory"
        assert metrics["tracked_devices"] == 2
        assert metrics["blocked_devices"] == 1


@pytest.mark.asyncio
class TestRateLimiterMemoryMode:
    """Test rate limiter using in-memory fallback (no Redis)"""

    async def test_allows_requests_under_limit(self):
        """Test that requests under limit are allowed"""
        limiter = RateLimiter(
            redis_client=None,  # Force memory mode
            max_requests=5,
            window_seconds=10,
            block_duration_seconds=5
        )

        dev_eui = "70B3D57ED0070407"

        # Send 5 requests (at limit)
        for i in range(5):
            allowed, reason = await limiter.check_rate_limit(dev_eui)
            assert allowed, f"Request {i+1} should be allowed"
            assert reason is None

    async def test_blocks_when_limit_exceeded(self):
        """Test that requests are blocked when limit is exceeded"""
        limiter = RateLimiter(
            redis_client=None,
            max_requests=3,
            window_seconds=10,
            block_duration_seconds=5
        )

        dev_eui = "70B3D57ED0070407"

        # Send 3 requests (at limit)
        for i in range(3):
            allowed, _ = await limiter.check_rate_limit(dev_eui)
            assert allowed

        # 4th request should be blocked
        allowed, reason = await limiter.check_rate_limit(dev_eui)
        assert not allowed
        assert "Rate limit exceeded" in reason

        # Further requests should also be blocked
        allowed, reason = await limiter.check_rate_limit(dev_eui)
        assert not allowed
        assert "blocked" in reason.lower()

    async def test_unblock_removes_block(self):
        """Test manual unblocking"""
        limiter = RateLimiter(
            redis_client=None,
            max_requests=2,
            window_seconds=10,
            block_duration_seconds=60
        )

        dev_eui = "70B3D57ED0070407"

        # Trigger block
        for i in range(3):
            await limiter.check_rate_limit(dev_eui)

        # Should be blocked
        allowed, _ = await limiter.check_rate_limit(dev_eui)
        assert not allowed

        # Unblock
        await limiter.unblock_device(dev_eui)

        # Should be allowed again (but will count towards limit)
        allowed, _ = await limiter.check_rate_limit(dev_eui)
        assert allowed

    async def test_different_devices_independent_limits(self):
        """Test that different devices have independent rate limits"""
        limiter = RateLimiter(
            redis_client=None,
            max_requests=2,
            window_seconds=10,
            block_duration_seconds=5
        )

        dev1 = "70B3D57ED0070407"
        dev2 = "80C4D68FE1181518"

        # Exhaust dev1 limit
        for i in range(3):
            await limiter.check_rate_limit(dev1)

        # dev1 should be blocked
        allowed, _ = await limiter.check_rate_limit(dev1)
        assert not allowed

        # dev2 should still be allowed
        allowed, _ = await limiter.check_rate_limit(dev2)
        assert allowed

    async def test_sliding_window(self):
        """Test that sliding window works correctly"""
        limiter = RateLimiter(
            redis_client=None,
            max_requests=3,
            window_seconds=2,
            block_duration_seconds=5
        )

        dev_eui = "70B3D57ED0070407"

        # Send 3 requests quickly
        for i in range(3):
            allowed, _ = await limiter.check_rate_limit(dev_eui)
            assert allowed

        # 4th should trigger block
        allowed, _ = await limiter.check_rate_limit(dev_eui)
        assert not allowed

    async def test_get_metrics(self):
        """Test metrics retrieval"""
        limiter = RateLimiter(
            redis_client=None,
            max_requests=5,
            window_seconds=10,
            block_duration_seconds=15
        )

        metrics = await limiter.get_metrics()

        assert metrics["type"] == "in_memory"
        assert "config" in metrics
        assert metrics["config"]["max_requests"] == 5
        assert metrics["config"]["window_seconds"] == 10
        assert metrics["config"]["block_duration_seconds"] == 15


if __name__ == "__main__":
    pytest.main([__file__, "-v"])