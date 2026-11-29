import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from .db.seed import seed_data
from .db.seed_evals import seed_initial_evaluations_and_annotations
from .api.endpoints import router as api_router
from .api.registry import registry_router
from .auth.router import auth_router
from .auth.rate_limiter import RateLimiterMiddleware
from .auth.security_headers import SecurityHeadersMiddleware
from .auth.body_limit import BodySizeLimitMiddleware

# Configure production logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("agent_evals")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: ensure tables, domain seed data, and secure users exist
    seed_data()
    seed_initial_evaluations_and_annotations()
    yield

def _env_flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in ("1", "true", "yes")

# Interactive API docs (/docs, /redoc, /openapi.json) map out every endpoint, so they are
# off unless ENABLE_API_DOCS=true (handy for local development).
ENABLE_API_DOCS = _env_flag("ENABLE_API_DOCS")

# Debug is always off: debug mode returns stack traces to the browser.
app = FastAPI(
    title="Agent Evals — Measuring and Improving AI Agent Reliability",
    description="Production-grade AI agent evaluation platform with enterprise security, rate limiting, and RBAC authentication.",
    version="1.0.0",
    debug=False,
    docs_url="/docs" if ENABLE_API_DOCS else None,
    redoc_url="/redoc" if ENABLE_API_DOCS else None,
    openapi_url="/openapi.json" if ENABLE_API_DOCS else None,
    lifespan=lifespan
)

# Middleware runs outermost-last-added. Order (outer -> inner):
# security headers -> trusted hosts -> CORS -> rate limiting -> app,
# so even 429 and CORS responses carry the security headers.

# 0. Request body size cap (dataset uploads are the largest legit bodies, up to 2 MB)
app.add_middleware(BodySizeLimitMiddleware, max_bytes=3_000_000)

# 1. Rate Limiting (120 req/min general, 15 req/min login)
app.add_middleware(RateLimiterMiddleware, max_requests_per_minute=120)

# 2. CORS. The UI is normally served from this same origin, so CORS only matters when the
# frontend is hosted elsewhere. Auth uses a bearer header, not cookies, so credentials are
# not needed, and a wildcard origin is refused.
allowed_origins_env = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
allowed_origins = [orig.strip().rstrip("/") for orig in allowed_origins_env.split(",") if orig.strip()]
if "*" in allowed_origins:
    raise RuntimeError("ALLOWED_ORIGINS must list exact origins; '*' is not allowed.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
    max_age=600
)

# 3. Optional Host header allowlist (e.g. ALLOWED_HOSTS=myapp.example.com)
allowed_hosts = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "").split(",") if h.strip()]
if allowed_hosts:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)

# 4. Security headers (outermost)
app.add_middleware(SecurityHeadersMiddleware)

# Safe Global Exception Handler (No Stack Trace Leakage)
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled exception on %s %s", request.method, request.url.path, exc_info=True)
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
app.include_router(registry_router)

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "agent-eval-backend",
        "version": "1.0.0",
        "security": "hardened"
    }

# Serve the built dashboard (frontend/dist) from the same origin when it exists, so a
# single server can host both the UI and the API. Mounted last so /api routes win.
FRONTEND_DIST = Path(os.getenv("FRONTEND_DIST", Path(__file__).resolve().parents[2] / "frontend" / "dist"))
if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn
    # In production, debug reload is explicitly disabled
    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=8000, reload=False, server_header=False, proxy_headers=True)
