"""FastAPI entry point for tax document processing pipeline.

Endpoints:
  GET /health - Service health check
  POST /process - Full pipeline (background)
  POST /process/documents - Document pipeline only
  POST /process/books - Book pipeline only
  GET /status - Runtime processing status
  GET /status/bucket - S3 bucket folder counts
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.routers import health as health_router
from app.routers import processing as processing_router
from app.routers import status as status_router
from app.routers import metrics as metrics_router
from app.config import settings
from app.limiter_config import limiter
from app.services.db_service import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    print("[STARTUP] Database initialized.")

    from app.dependencies import get_processing_service

    svc = get_processing_service()
    model = getattr(svc.pii_service, "_nlp_model", "unknown")
    print(f"[STARTUP] spaCy NLP model loaded: {model}")
    if model == "none":
        print("[STARTUP] WARNING: PII detection running in regex-only mode.")

    yield


app = FastAPI(
    title="tax-ai-pipeline",
    description="Production-grade tax document processing with LLM classification and PII redaction",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# serve static assets for the UI
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# Include routers under a single API prefix so individual route files don't need editing.
# This preserves existing router prefixes (e.g. processing has "/process") and results in
# endpoints like "/api/cleaning/process" and "/api/cleaning/health".
app.include_router(health_router.router, prefix=settings.API_PREFIX)
app.include_router(processing_router.router, prefix=settings.API_PREFIX)
app.include_router(status_router.router, prefix=settings.API_PREFIX)
app.include_router(metrics_router.router, prefix=settings.API_PREFIX)

# Backwards-compatible mounts (register same routers at root paths so older
# clients and tests using "/process", "/status", "/health", and
# "/metrics" continue to work). This keeps OpenAPI stable for the new
# prefix while preserving legacy endpoints.
app.include_router(health_router.router)
app.include_router(processing_router.router)
app.include_router(status_router.router)
app.include_router(metrics_router.router)

# provide root UI endpoint separately so it lives at /
from fastapi.templating import Jinja2Templates
from fastapi import Request

templates = Jinja2Templates(directory="app/templates")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def root(request: Request):
    # Pass the API prefix into templates so client-side code can build URLs dynamically.
    return templates.TemplateResponse("index.html", {"request": request, "api_prefix": settings.API_PREFIX})


if settings.ENABLE_DEBUG_ROUTES:

    @app.get("/test-s3", tags=["debug"])
    def test_s3():
        """Quick test of S3 connectivity (set ENABLE_DEBUG_ROUTES=1)."""
        from app.services.s3_service import S3Service

        s3 = S3Service()
        files = s3.list_files("raw/")
        return {"files": files, "count": len(files)}
