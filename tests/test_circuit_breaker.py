"""
Unit tests for global circuit breaker
"""
import pytest
import time
from app.circuit_breaker import CircuitBreaker


class TestCircuitBreaker:
    """Test circuit breaker functionality"""

    def test_allows_requests_under_threshold(self):
        """Test that requests under threshold are allowed"""
        breaker = CircuitBreaker(max_requests_per_second=10, window_seconds=5)

        # Send 20 requests over 5 seconds = 4 RPS (under threshold)
        for i in range(20):
            allowed = breaker.allow_request()
            assert allowed, f"Request {i+1} should be allowed"

    def test_opens_when_threshold_exceeded(self):
        """Test that circuit opens when threshold is exceeded"""
        breaker = CircuitBreaker(max_requests_per_second=5, window_seconds=2)

        # Send 15 requests quickly (7.5 RPS over 2s window)
        for i in range(15):
            breaker.allow_request()

        # Next request should trigger circuit breaker
        allowed = breaker.allow_request()
        assert not allowed, "Circuit should be open (degraded mode)"

        # Further requests should also be blocked
        allowed = breaker.allow_request()
        assert not allowed

    def test_recovers_after_degraded_period(self):
        """Test that circuit closes after degraded period"""
        breaker = CircuitBreaker(max_requests_per_second=5, window_seconds=1)

        # Trigger circuit breaker
        for i in range(10):
            breaker.allow_request()

        # Should be in degraded mode
        allowed = breaker.allow_request()
        assert not allowed

        # Wait for recovery (60 seconds, but we'll mock this by manipulating state)
        # In production, would wait 60s
        breaker.degraded_until = time.time() - 1  # Force expiry

        # Should allow requests again
        allowed = breaker.allow_request()
        assert allowed

    def test_metrics(self):
        """Test metrics collection"""
        breaker = CircuitBreaker(max_requests_per_second=10, window_seconds=5)

        # Send some requests
        for i in range(5):
            breaker.allow_request()
            time.sleep(0.01)  # Small delay

        metrics = breaker.get_metrics()

        assert "current_rps" in metrics
        assert "max_rps" in metrics
        assert "degraded_mode" in metrics
        assert metrics["max_rps"] == 10
        assert metrics["degraded_mode"] is False
        assert metrics["requests_in_window"] >= 5

    def test_different_window_sizes(self):
        """Test circuit breaker with different window sizes"""
        # Short window
        breaker_short = CircuitBreaker(max_requests_per_second=10, window_seconds=1)

        # Long window
        breaker_long = CircuitBreaker(max_requests_per_second=10, window_seconds=60)

        # Both should initially allow requests
        assert breaker_short.allow_request()
        assert breaker_long.allow_request()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])