# app/middleware/http_logger.py
import time
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from app.core.logger import get_module_logger

import json

logger = get_module_logger("middleware.http_logger")

ENABLE_HTTP_LOGGING = True

class HTTPLoggerMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if not ENABLE_HTTP_LOGGING:
            return await call_next(request)

        start_time = time.time()

        body = None
        if request.method in ["POST", "PUT", "PATCH"]:
            try:
                body_bytes = await request.body()
                body = body_bytes.decode("utf-8")
                if request.headers.get("content-type", "").startswith("application/json"):
                    body = json.loads(body)
            except Exception:
                body = "<Could not parse body>"

        response: Response = await call_next(request)
        duration = (time.time() - start_time) * 1000

        logger.info(
            f"{request.method} {request.url.path} | "  # Removed the invisible character
            f"Status: {response.status_code} | "
            f"IP: {request.client.host} | "
            f"Duration: {duration:.2f}ms | "
            f"Body: {body if body else 'N/A'}"
        )

        return response