import asyncio
import time
from typing import Dict, Tuple, Optional


class RateLimiter:
    """
    In-memory rate limiter with fixed window strategy.
    Thread-safe for async operations using asyncio.Lock.
    """

    def __init__(self):
        self.store: Dict[Tuple[str, str, str], Dict[str, float]] = {}
        self.lock = asyncio.Lock()
        self.limits = {
            ('free', 'ai'): 5,
            ('free', 'read'): 30,
            ('paid', 'ai'): 30,
            ('paid', 'read'): 120,
        }

    async def check(self, user_id: str, tier: str, endpoint_type: str) -> Tuple[bool, Optional[float]]:
        """
        Check if the request is allowed under the rate limit.

        Args:
            user_id: Unique identifier for the user (e.g., IP address)
            tier: 'free' or 'paid'
            endpoint_type: 'ai' or 'read'

        Returns:
            Tuple of (allowed: bool, retry_after_seconds: Optional[float])
        """
        key = (user_id, tier, endpoint_type)
        now = time.time()

        async with self.lock:
            if key not in self.store:
                self.store[key] = {'count': 1, 'start_time': now}
                return True, None

            data = self.store[key]

            # Check if window has expired
            if now - data['start_time'] >= 60:
                data['count'] = 1
                data['start_time'] = now
                return True, None

            limit = self.limits.get((tier, endpoint_type), 5)  # Default to free ai limit

            if data['count'] >= limit:
                retry_after = 60 - (now - data['start_time'])
                return False, max(0, retry_after)

            data['count'] += 1
            return True, None

    def reset(self):
        """Reset the rate limiter store (for testing)."""
        self.store.clear()