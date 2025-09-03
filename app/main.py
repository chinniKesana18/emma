import os
from datetime import datetime, timezone
 
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from secure import Secure
 
from app.api import auth, projects, calls, candidates, templates, users, analytics, webhooks, tools, \
    transcripts, reports, campaign, hirewand
from app.api.admin.admin_user import router as admin_user_router
from app.api.admin.template_placeholders import router as template_placeholders_router
 
from app.db.client import init_db
from app.core.logger import logger
from app.middleware.http_logger import HTTPLoggerMiddleware
 
# REMOVED: Old scheduler imports
# from app.utils.call_scheduler import lifespan, get_scheduler_health
load_dotenv()
app = FastAPI(
    title="Emma Recruitment AI",
    description="AI-driven recruitment calling platform",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
 
)
# ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGIN", "").split(",")

ALLOWED_ORIGINS = ["https://emmahire.quiky.io/"]
# --- Init DB and Logging ---
init_db()
logger.info("FastAPI app initialized")
 
# --- CORS Middleware ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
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
app.include_router(hirewand.router)
app.include_router(webhooks.router)
app.include_router(tools.router)
app.include_router(templates.router)
app.include_router(users.router)
app.include_router(analytics.router)
#app.include_router(transcripts.router)
app.include_router(reports.router)
app.include_router(campaign.router)
 
## Admin routes
app.include_router(admin_user_router)
app.include_router(template_placeholders_router)
 
 
# REPLACED: Old scheduler health checks with Celery health checks
@app.get("/health/celery")
def celery_health_check():
    """Check if Celery worker is running"""
    from app.tasks.call_tasks import get_celery_status
 
    try:
        status = get_celery_status()
        worker_count = len(status.get("worker_stats", {})) if status.get("worker_stats") else 0
 
        return {
            "status": "healthy" if worker_count > 0 else "no_workers",
            "worker_count": worker_count,
            "active_tasks": status.get("total_active", 0),
            "scheduled_tasks": status.get("total_scheduled", 0),
            "timestamp": datetime.now(timezone.utc)
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now(timezone.utc)
        }
 
 
@app.get("/health/system")
def system_health_check():
    """Overall system health check"""
    # Check Celery
    celery_health = celery_health_check()
 
    # Check database
    try:
        from app.db.client import get_db
        db = get_db()
        db.projects.find_one({})
        db_status = "healthy"
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"
 
    # Check Redis (Celery broker)
    try:
        import redis
        import os
        redis_url = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
        r = redis.from_url(redis_url)
        r.ping()
        redis_status = "healthy"
    except Exception as e:
        redis_status = f"unhealthy: {str(e)}"
 
    # Overall status
    overall_status = "healthy"
    if (celery_health["status"] not in ["healthy", "no_workers"] or
            db_status != "healthy" or
            redis_status != "healthy"):
        overall_status = "unhealthy"
 
    return {
        "status": overall_status,
        "timestamp": datetime.now(timezone.utc),
        "components": {
            "celery": celery_health,
            "database": db_status,
            "redis": redis_status
        }
    }
 
 
@app.get("/")
def root():
    """Root endpoint with system information"""
    return {
        "service": "Emma Recruitment AI",
        "version": "1.0.0",
        "status": "running",
        "system": "celery-based",
        "health_checks": {
            "celery": "/health/celery",
            "system": "/health/system"
        }
    }
 
 
