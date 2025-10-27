"""
Global circuit breaker for system-wide protection
"""
import time
import logging
import json
from collections import deque
from datetime import datetime


logger = logging.getLogger(__name__)


class CircuitBreaker:
    """
    Global circuit breaker to prevent system overload
    Tracks total requests per second across all devices
    """

    def __init__(self, max_requests_per_second: int = 100, window_seconds: int = 60):
        self.max_requests_per_second = max_requests_per_second
        self.window_seconds = window_seconds
        self.requests = deque()  # Timestamps of requests
        self.degraded_mode = False
        self.degraded_until = 0

    def allow_request(self) -> bool:
        """
        Check if request should be allowed based on global rate
        Returns: True if allowed, False if circuit is open (degraded mode)
        """
        current_time = time.time()

        # Check if still in degraded mode
        if self.degraded_mode:
            if current_time < self.degraded_until:
                return False
            else:
                # Exit degraded mode
                self.degraded_mode = False
                logger.info(json.dumps({
                    "event": "circuit_breaker_closed",
                    "message": "System recovered from degraded mode",
                    "timestamp": datetime.utcnow().isoformat()
                }))

        # Clean up old requests outside the window
        cutoff = current_time - self.window_seconds
        while self.requests and self.requests[0] < cutoff:
            self.requests.popleft()

        # Calculate current RPS (average over window)
        current_count = len(self.requests)
        current_rps = current_count / self.window_seconds

        # Check if we're exceeding the threshold
        if current_rps > self.max_requests_per_second:
            # Enter degraded mode for 60 seconds
            self.degraded_mode = True
            self.degraded_until = current_time + 60

            logger.warning(json.dumps({
                "event": "circuit_breaker_opened",
                "current_rps": round(current_rps, 2),
                "max_rps": self.max_requests_per_second,
                "degraded_duration": 60,
                "timestamp": datetime.utcnow().isoformat()
            }))

            return False

        # Add this request to the queue
        self.requests.append(current_time)

        return True

    def get_metrics(self) -> dict:
        """Get circuit breaker metrics"""
        current_time = time.time()
        cutoff = current_time - self.window_seconds

        # Clean up old requests
        while self.requests and self.requests[0] < cutoff:
            self.requests.popleft()

        current_rps = len(self.requests) / self.window_seconds

        return {
            "current_rps": round(current_rps, 2),
            "max_rps": self.max_requests_per_second,
            "degraded_mode": self.degraded_mode,
            "requests_in_window": len(self.requests),
            "window_seconds": self.window_seconds
        }