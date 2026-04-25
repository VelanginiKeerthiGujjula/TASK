from fastapi import FastAPI, Request, Depends
from fastapi.responses import JSONResponse
from rate_limiter import RateLimiter


class RateLimitExceeded(Exception):
    def __init__(self, limit: int, window_seconds: int, retry_after_seconds: int):
        self.limit = limit
        self.window_seconds = window_seconds
        self.retry_after_seconds = retry_after_seconds


app = FastAPI(title="Context-Aware Rate Limiter", version="1.0.0")


@app.exception_handler(RateLimitExceeded)
async def rate_limit_exception_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=429,
        content={
            "error": "rate_limit_exceeded",
            "limit": exc.limit,
            "window_seconds": exc.window_seconds,
            "retry_after_seconds": exc.retry_after_seconds,
        },
    )


limiter = RateLimiter()


def get_rate_limit_dependency(endpoint_type: str):
    """
    Create a route-level dependency for rate limiting.

    Args:
        endpoint_type: 'ai' or 'read'
    """

    async def check_rate_limit(request: Request):
        tier = request.headers.get("X-User-Tier", "free")
        if tier not in ["free", "paid"]:
            tier = "free"

        user_id = request.client.host
        allowed, retry_after = await limiter.check(user_id, tier, endpoint_type)

        if not allowed:
            limit = limiter.limits.get((tier, endpoint_type), 5)
            raise RateLimitExceeded(
                limit=limit,
                window_seconds=60,
                retry_after_seconds=int(retry_after),
            )

    return Depends(check_rate_limit)


@app.post("/ai/generate", dependencies=[get_rate_limit_dependency("ai")])
async def generate():
    return {"ok": True}


@app.post("/ai/summarise", dependencies=[get_rate_limit_dependency("ai")])
async def summarise():
    return {"ok": True}


@app.get("/data/list", dependencies=[get_rate_limit_dependency("read")])
async def list_data():
    return {"ok": True}


@app.get("/data/export", dependencies=[get_rate_limit_dependency("read")])
async def export_data():
    return {"ok": True}
