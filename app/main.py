from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from secure import Secure

from app.api import auth, projects, calls, candidates, templates, users, analytics, webhooks, tools, \
    transcripts, reports, campaign
from app.api.admin.admin_user import router as admin_user_router
from app.api.admin.template_placeholders import router as template_placeholders_router
# Remove this line if you don't want to use the health router:
# from app.api.health import health_router

from app.db.client import init_db
from app.core.logger import logger
from app.middleware.http_logger import HTTPLoggerMiddleware
from app.utils.call_scheduler import lifespan, get_scheduler_health

app = FastAPI(
    title="Emma Recruitment AI",
    description="AI-driven recruitment calling platform using Twilio, Ultravox, and FastAPI",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# --- Init DB and Logging ---
init_db()
logger.info("FastAPI app initialized")

# --- CORS Middleware ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "https://your-production-frontend.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Secure Headers Middleware ---
secure_headers = Secure.with_default_headers()


@app.middleware("http")
async def set_secure_headers(request, call_next):
    if request.url.path.startswith(("/docs", "/redoc", "/openapi.json")):
        return await call_next(request)
    response = await call_next(request)
    await secure_headers.set_headers_async(response)
    return response


# --- HTTP Request Logging ---
app.add_middleware(HTTPLoggerMiddleware)

# --- Register API Routers ---

## Normal routes
app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(calls.router)
app.include_router(candidates.router)
app.include_router(webhooks.router)
app.include_router(tools.router)
app.include_router(templates.router)
app.include_router(users.router)
app.include_router(analytics.router)
app.include_router(transcripts.router)
app.include_router(reports.router)
app.include_router(campaign.router)
# Remove this line if not using health router:
# app.include_router(health_router)

## Admin routes
app.include_router(admin_user_router)
app.include_router(template_placeholders_router)


# Health check endpoints
@app.get("/health/scheduler")
def scheduler_health_check():
    """Check if the scheduler is running"""
    return get_scheduler_health()


@app.get("/health/system")
def system_health_check():
    """Overall system health check"""
    scheduler_health = get_scheduler_health()

    # Check database
    try:
        from app.db.client import get_db
        db = get_db()
        db.projects.find_one({})
        db_status = "healthy"
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"

    # Overall status
    overall_status = "healthy"
    if scheduler_health["status"] != "healthy" or db_status != "healthy":
        overall_status = "unhealthy"

    return {
        "status": overall_status,
        "timestamp": datetime.now(timezone.utc),
        "components": {
            "scheduler": scheduler_health,
            "database": db_status
        }
    }


@app.get("/")
def root():
    """Root endpoint with system information"""
    return {
        "service": "Emma Recruitment AI",
        "version": "1.0.0",
        "status": "running",
        "health_checks": {
            "scheduler": "/health/scheduler",
            "system": "/health/system"
        }
    }