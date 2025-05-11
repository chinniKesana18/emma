from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from secure import Secure

from app.api import auth, projects, calls, candidates, templates, users, analytics, webhooks, tools, \
    transcripts, reports
from app.api.admin.admin_user import router as admin_user_router
from app.api.admin.template_placeholders import router as template_placeholders_router

from app.db.client import init_db
from app.core.logger import logger
from app.middleware.http_logger import HTTPLoggerMiddleware

app = FastAPI(
    title="Emma Recruitment AI",
    description="AI-driven recruitment calling platform using Twilio, Ultravox, and FastAPI",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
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


## Admin routes
app.include_router(admin_user_router)
app.include_router(template_placeholders_router)

