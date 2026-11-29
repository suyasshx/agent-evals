import time
from typing import Dict, List
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

class RateLimiterMiddleware(BaseHTTPMiddleware):
    history_store: Dict[str, List[float]] = {}

    def __init__(self, app, max_requests_per_minute: int = 120):
        super().__init__(app)
        self.max_requests_per_minute = max_requests_per_minute

    @classmethod
    def clear_history(cls):
        cls.history_store.clear()

    async def dispatch(self, request: Request, call_next):
        # Only rate-limit API routes
        if not request.url.path.startswith("/api"):
            return await call_next(request)

        client_ip = request.client.host if request.client else "127.0.0.1"
        now = time.time()
        window_start = now - 60.0

        # Login endpoint has a stricter limit to slow brute force. It gets its own bucket so
        # normal browsing doesn't use up a visitor's login attempts.
        is_login = request.url.path in ("/api/auth/login", "/api/auth/signup")
        limit = 15 if is_login else self.max_requests_per_minute
        bucket = f"{client_ip}:login" if is_login else client_ip

        # Drop idle clients now and then so the in-memory store can't grow without bound
        if len(self.history_store) > 10000:
            for key in [k for k, v in self.history_store.items() if not v or v[-1] <= window_start]:
                del self.history_store[key]

        history = self.history_store.get(bucket, [])
        # Filter timestamps within the 60 second window
        recent_requests = [ts for ts in history if ts > window_start]

        if len(recent_requests) >= limit:
            return JSONResponse(
                status_code=429,
                content={
                    "error": "Too Many Requests",
                    "detail": "Rate limit exceeded. Please wait a moment before trying again."
                },
                headers={
                    "Retry-After": "60",
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0"
                }
            )

        recent_requests.append(now)
        self.history_store[bucket] = recent_requests

        response = await call_next(request)
        remaining = max(0, limit - len(recent_requests))
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response
