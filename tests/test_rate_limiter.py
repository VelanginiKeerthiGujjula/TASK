import asyncio
import time
import pytest
from rate_limiter import RateLimiter


class TestRateLimiter:
    """Unit tests for the RateLimiter class."""

    @pytest.fixture
    def limiter(self):
        return RateLimiter()

    @pytest.mark.asyncio
    async def test_free_ai_limit(self, limiter):
        """Test free tier AI endpoint limit."""
        user_id = "127.0.0.1"
        tier = "free"
        endpoint_type = "ai"

        # Should allow first 5 requests
        for i in range(5):
            allowed, retry = await limiter.check(user_id, tier, endpoint_type)
            assert allowed is True
            assert retry is None

        # 6th should be denied
        allowed, retry = await limiter.check(user_id, tier, endpoint_type)
        assert allowed is False
        assert retry > 0

    @pytest.mark.asyncio
    async def test_paid_ai_limit(self, limiter):
        """Test paid tier AI endpoint limit."""
        user_id = "127.0.0.1"
        tier = "paid"
        endpoint_type = "ai"

        # Should allow first 30 requests
        for i in range(30):
            allowed, retry = await limiter.check(user_id, tier, endpoint_type)
            assert allowed is True

        # 31st should be denied
        allowed, retry = await limiter.check(user_id, tier, endpoint_type)
        assert allowed is False

    @pytest.mark.asyncio
    async def test_free_read_limit(self, limiter):
        """Test free tier read endpoint limit."""
        user_id = "127.0.0.1"
        tier = "free"
        endpoint_type = "read"

        # Should allow first 30 requests
        for i in range(30):
            allowed, retry = await limiter.check(user_id, tier, endpoint_type)
            assert allowed is True

        # 31st should be denied
        allowed, retry = await limiter.check(user_id, tier, endpoint_type)
        assert allowed is False

    @pytest.mark.asyncio
    async def test_paid_read_limit(self, limiter):
        """Test paid tier read endpoint limit."""
        user_id = "127.0.0.1"
        tier = "paid"
        endpoint_type = "read"

        # Should allow first 120 requests
        for i in range(120):
            allowed, retry = await limiter.check(user_id, tier, endpoint_type)
            assert allowed is True

        # 121st should be denied
        allowed, retry = await limiter.check(user_id, tier, endpoint_type)
        assert allowed is False

    @pytest.mark.asyncio
    async def test_window_reset(self, limiter):
        """Test that limits reset after window expires."""
        user_id = "127.0.0.1"
        tier = "free"
        endpoint_type = "ai"

        # Use up the limit
        for i in range(5):
            await limiter.check(user_id, tier, endpoint_type)

        # Should be denied
        allowed, retry = await limiter.check(user_id, tier, endpoint_type)
        assert not allowed

        # Manually expire the window by setting old timestamp
        key = (user_id, tier, endpoint_type)
        limiter.store[key]['start_time'] = time.time() - 61

        # Should allow again
        allowed, retry = await limiter.check(user_id, tier, endpoint_type)
        assert allowed

    @pytest.mark.asyncio
    async def test_different_users(self, limiter):
        """Test that different users have separate limits."""
        user1 = "127.0.0.1"
        user2 = "127.0.0.2"
        tier = "free"
        endpoint_type = "ai"

        # User1 uses up limit
        for i in range(5):
            allowed, _ = await limiter.check(user1, tier, endpoint_type)
            assert allowed

        # User1 should be denied
        allowed, _ = await limiter.check(user1, tier, endpoint_type)
        assert not allowed

        # User2 should still be allowed
        allowed, _ = await limiter.check(user2, tier, endpoint_type)
        assert allowed

    @pytest.mark.asyncio
    async def test_different_tiers(self, limiter):
        """Test that different tiers have different limits."""
        user_id = "127.0.0.1"
        endpoint_type = "ai"

        # Free tier: 5 requests
        for i in range(5):
            allowed, _ = await limiter.check(user_id, "free", endpoint_type)
            assert allowed

        allowed, _ = await limiter.check(user_id, "free", endpoint_type)
        assert not allowed

        # Paid tier: 30 requests (different key)
        for i in range(30):
            allowed, _ = await limiter.check(user_id, "paid", endpoint_type)
            assert allowed

        allowed, _ = await limiter.check(user_id, "paid", endpoint_type)
        assert not allowed

    @pytest.mark.asyncio
    async def test_concurrent_requests(self, limiter):
        """Test concurrent requests are handled safely."""
        user_id = "127.0.0.1"
        tier = "free"
        endpoint_type = "ai"

        async def make_request():
            return await limiter.check(user_id, tier, endpoint_type)

        # Make 10 concurrent requests (more than limit of 5)
        tasks = [make_request() for _ in range(10)]
        results = await asyncio.gather(*tasks)

        # Exactly 5 should be allowed, 5 denied
        allowed_count = sum(1 for allowed, _ in results if allowed)
        denied_count = sum(1 for allowed, _ in results if not allowed)

        assert allowed_count == 5
        assert denied_count == 5

    @pytest.mark.asyncio
    async def test_retry_after_calculation(self, limiter):
        """Test retry_after_seconds is calculated correctly."""
        user_id = "127.0.0.1"
        tier = "free"
        endpoint_type = "ai"

        # Use up limit
        for i in range(5):
            await limiter.check(user_id, tier, endpoint_type)

        # Get denied with retry_after
        allowed, retry_after = await limiter.check(user_id, tier, endpoint_type)
        assert not allowed
        assert 0 <= retry_after <= 60

        # Wait a bit and check again
        await asyncio.sleep(1)
        allowed, retry_after2 = await limiter.check(user_id, tier, endpoint_type)
        assert not allowed
        assert retry_after2 < retry_after  # Should be decreasing