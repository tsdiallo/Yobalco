"""Point d'entrée FastAPI — YobalCo Backend."""
import structlog
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.core.config import settings
from app.api.v1 import auth, rides, deliveries, payments, admin, admin_extended
from app.websocket.tracking import router as ws_router

log = structlog.get_logger()

limiter = Limiter(key_func=get_remote_address)

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="API backend YobalCo — Mobilité & Livraison P2P (Dakar, Sénégal)",
    openapi_url="/openapi.json" if settings.debug else None,
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
)

# ============================================================
# MIDDLEWARES
# ============================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Prometheus metrics
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)

# ============================================================
# ROUTES
# ============================================================

API_PREFIX = "/v1"

app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(rides.router, prefix=API_PREFIX)
app.include_router(deliveries.router, prefix=API_PREFIX)
app.include_router(payments.router, prefix=API_PREFIX)
app.include_router(admin.router, prefix=API_PREFIX)
app.include_router(admin_extended.router, prefix=API_PREFIX)
app.include_router(ws_router)  # WebSocket sans prefix versioning

# Carpools (à compléter en V1)
from fastapi import APIRouter
carpools_stub = APIRouter(prefix=f"{API_PREFIX}/carpools", tags=["carpools"])
app.include_router(carpools_stub)

# Support IA
from app.api.v1.support import router as support_router
app.include_router(support_router, prefix=API_PREFIX)

# ============================================================
# EVENTS
# ============================================================

@app.on_event("startup")
async def on_startup():
    log.info("YobalCo API starting", env=settings.app_env, version=settings.app_version)


@app.on_event("shutdown")
async def on_shutdown():
    log.info("YobalCo API shutting down")


# ============================================================
# GLOBAL EXCEPTION HANDLER
# ============================================================

@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    log.error("Unhandled exception", path=request.url.path, error=str(exc))
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error_code": "INTERNAL_ERROR", "message": "Une erreur inattendue s'est produite"},
    )


# ============================================================
# HEALTH CHECK
# ============================================================

@app.get("/health", include_in_schema=False)
async def health_check():
    return {"status": "ok", "version": settings.app_version, "env": settings.app_env}


@app.get("/", include_in_schema=False)
async def root():
    return {"name": settings.app_name, "version": settings.app_version}
