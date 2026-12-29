import secrets

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import get_settings
from app.api.auth import router as auth_router
from app.api.profile import router as profile_router
from app.api.reports import router as reports_router
from app.api.services import router as services_router
from app.api.schedule import router as schedule_router
from app.api.availability import router as availability_router
from app.api.appointments import admin_router as admin_appointments_router
from app.api.appointments import router as appointments_router
from app.api.customers import router as customers_router
from app.api.owner import router as owner_router
from app.dependencies import DbSession

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="API inicial do sistema de agendamento da barbearia.",
    docs_url="/docs" if settings.is_development else None,
    redoc_url="/redoc" if settings.is_development else None,
    openapi_url="/openapi.json" if settings.is_development else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.frontend_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    if settings.proxy_secret and request.url.path.startswith("/api/"):
        informed = request.headers.get("X-Proxy-Secret", "")
        if not secrets.compare_digest(informed.encode(), settings.proxy_secret.encode()):
            return JSONResponse({"detail": "acesse pelo endereço do sistema"}, status_code=status.HTTP_403_FORBIDDEN)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    if not settings.is_development:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(services_router)
app.include_router(schedule_router)
app.include_router(availability_router)
app.include_router(appointments_router)
app.include_router(admin_appointments_router)
app.include_router(customers_router)
app.include_router(reports_router)
app.include_router(owner_router)


@app.get("/health", tags=["system"])
async def health(db: DbSession) -> dict[str, str]:
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="banco indisponível") from exc
    return {"status": "ok", "environment": settings.environment, "database": "ok"}
