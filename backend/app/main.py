import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from .db.seed import seed_data
from .db.seed_evals import seed_initial_evaluations_and_annotations
from .api.endpoints import router as api_router
from .auth.router import auth_router
from .auth.rate_limiter import RateLimiterMiddleware
from .auth.security_headers import SecurityHeadersMiddleware

# Configure production logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("agent_evals")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: ensure tables, domain seed data, and secure users exist
    seed_data()
    seed_initial_evaluations_and_annotations()
    yield

# Production hardened FastAPI instance (Debug explicitly disabled)
app = FastAPI(
    title="Agent Evals — Measuring and Improving AI Agent Reliability",
    description="Production-grade AI agent evaluation platform with enterprise security, rate limiting, and RBAC authentication.",
    version="1.0.0",
    debug=False,
    lifespan=lifespan
)

# 1. Security Headers Middleware
app.add_middleware(SecurityHeadersMiddleware)

# 2. Rate Limiting Middleware (120 req/min general, 15 req/min login)
app.add_middleware(RateLimiterMiddleware, max_requests_per_minute=120)

# 3. Hardened CORS Configuration
allowed_origins_env = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
allowed_origins = [orig.strip() for orig in allowed_origins_env.split(",") if orig.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Requested-With"],
    max_age=600
)

# 4. Safe Global Exception Handler (No Stack Trace Leakage)
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception on {request.method} {request.url.path}: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "InternalServerError",
            "message": "An unexpected server error occurred. Internal details have been securely logged."
        }
    )

# Mount Routers
app.include_router(auth_router)
app.include_router(api_router)

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "agent-eval-backend",
        "version": "1.0.0",
        "security": "hardened"
    }

if __name__ == "__main__":
    import uvicorn
    # In production, debug reload is explicitly disabled
    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=8000, reload=False)
