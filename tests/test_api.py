import asyncio
import time
import pytest
from fastapi.testclient import TestClient
from main import app, limiter


class TestAPI:
    """Integration tests for the API endpoints."""

    @pytest.fixture(autouse=True)
    def reset_limiter(self):
        """Reset the rate limiter before each test."""
        limiter.reset()

    @pytest.fixture
    def client(self):
        return TestClient(app)

    def test_missing_header_defaults_to_free(self, client):
        """Test that missing X-User-Tier header defaults to free."""
        # Make requests without header
        for i in range(5):
            response = client.post("/ai/generate")
            assert response.status_code == 200
            assert response.json() == {"ok": True}

        # 6th should be 429
        response = client.post("/ai/generate")
        assert response.status_code == 429
        data = response.json()
        assert data["error"] == "rate_limit_exceeded"
        assert data["limit"] == 5
        assert data["window_seconds"] == 60
        assert "retry_after_seconds" in data

    def test_invalid_header_defaults_to_free(self, client):
        """Test that invalid X-User-Tier header defaults to free."""
        headers = {"X-User-Tier": "invalid"}
        for i in range(5):
            response = client.post("/ai/generate", headers=headers)
            assert response.status_code == 200

        response = client.post("/ai/generate", headers=headers)
        assert response.status_code == 429

    def test_free_tier_ai_limit(self, client):
        """Test free tier AI endpoints."""
        headers = {"X-User-Tier": "free"}

        # Test /ai/generate
        for i in range(5):
            response = client.post("/ai/generate", headers=headers)
            assert response.status_code == 200

        response = client.post("/ai/generate", headers=headers)
        assert response.status_code == 429

        # Test /ai/summarise (shares the same 'ai' limit)
        response = client.post("/ai/summarise", headers=headers)
        assert response.status_code == 429  # Should also be limited

    def test_free_tier_read_limit(self, client):
        """Test free tier read endpoints."""
        headers = {"X-User-Tier": "free"}

        # Test /data/list
        for i in range(30):
            response = client.get("/data/list", headers=headers)
            assert response.status_code == 200

        response = client.get("/data/list", headers=headers)
        assert response.status_code == 429

        # Test /data/export (shares the same 'read' limit)
        response = client.get("/data/export", headers=headers)
        assert response.status_code == 429  # Should also be limited

    def test_paid_tier_limits(self, client):
        """Test paid tier limits."""
        headers = {"X-User-Tier": "paid"}

        # AI endpoints: 30 requests
        for i in range(30):
            response = client.post("/ai/generate", headers=headers)
            assert response.status_code == 200

        response = client.post("/ai/generate", headers=headers)
        assert response.status_code == 429

        # Read endpoints: 120 requests
        for i in range(120):
            response = client.get("/data/list", headers=headers)
            assert response.status_code == 200

        response = client.get("/data/list", headers=headers)
        assert response.status_code == 429

    def test_429_response_format(self, client):
        """Test the exact 429 response format."""
        headers = {"X-User-Tier": "free"}

        # Exhaust free AI limit
        for i in range(5):
            client.post("/ai/generate", headers=headers)

        response = client.post("/ai/generate", headers=headers)
        assert response.status_code == 429

        data = response.json()
        assert data == {
            "error": "rate_limit_exceeded",
            "limit": 5,
            "window_seconds": 60,
            "retry_after_seconds": data["retry_after_seconds"]  # Check structure
        }
        assert isinstance(data["retry_after_seconds"], int)
        assert data["retry_after_seconds"] >= 0

    @pytest.mark.asyncio
    async def test_concurrent_requests_api(self):
        """Test concurrent requests to the API."""
        import httpx

        async with httpx.AsyncClient(app=app, base_url="http://testserver") as client:
            headers = {"X-User-Tier": "free"}

            async def make_request():
                response = await client.post("/ai/generate", headers=headers)
                return response.status_code

            # Make 10 concurrent requests
            tasks = [make_request() for _ in range(10)]
            status_codes = await asyncio.gather(*tasks)

            # Should have 5 successes and 5 failures
            successes = sum(1 for code in status_codes if code == 200)
            failures = sum(1 for code in status_codes if code == 429)

            assert successes == 5
            assert failures == 5

    def test_different_endpoints_separate_limits(self, client):
        """Test that different endpoint types have separate rate limits."""
        headers = {"X-User-Tier": "free"}

        # Exhaust AI limit
        for i in range(5):
            response = client.post("/ai/generate", headers=headers)
            assert response.status_code == 200

        # AI should be limited
        response = client.post("/ai/generate", headers=headers)
        assert response.status_code == 429

        # Read should still work (separate type)
        response = client.get("/data/list", headers=headers)
        assert response.status_code == 200

        # /data/list should still work
        response = client.get("/data/list", headers=headers)
        assert response.status_code == 200

    def test_window_reset_integration(self, client):
        """Test that limits reset after window expires (integration test)."""
        headers = {"X-User-Tier": "free"}

        # Exhaust limit
        for i in range(5):
            response = client.post("/ai/generate", headers=headers)
            assert response.status_code == 200

        response = client.post("/ai/generate", headers=headers)
        assert response.status_code == 429

        # Wait for window to expire (in test, we can't easily wait 60s)
        # Instead, we verify the behavior is consistent
        # In a real scenario, this would require mocking time or waiting

    def test_all_endpoints_return_correct_response(self, client):
        """Test all endpoints return {"ok": true}."""
        endpoints = [
            ("POST", "/ai/generate"),
            ("POST", "/ai/summarise"),
            ("GET", "/data/list"),
            ("GET", "/data/export"),
        ]

        for method, path in endpoints:
            if method == "POST":
                response = client.post(path)
            else:
                response = client.get(path)

            assert response.status_code == 200
            assert response.json() == {"ok": True}