# app/core/hirewand_auth.py

import os
from fastapi import HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.core.logger import logger

# Load single Hirewand API key from environment
HIREWAND_API_KEY = os.getenv("HIREWAND_API_KEY")

if not HIREWAND_API_KEY:
    logger.warning("HIREWAND_API_KEY not configured in environment variables")

# Create security scheme for OpenAPI documentation
security = HTTPBearer(
    scheme_name="Hirewand API Key",
    description="Hirewand API Key as Bearer token"
)


def validate_hirewand_bearer_token(
        credentials: HTTPAuthorizationCredentials = Depends(security)
) -> str:
    """
    Validate Hirewand API key from Authorization: Bearer header

    Args:
        credentials: Bearer token credentials from Authorization header

    Returns:
        str: Valid API key

    Raises:
        HTTPException: If API key is missing or invalid
    """
    if not credentials:
        logger.warning("Missing Authorization header in Hirewand request")
        raise HTTPException(
            status_code=401,
            detail="Missing Authorization header"
        )

    if not HIREWAND_API_KEY:
        logger.error("HIREWAND_API_KEY not configured")
        raise HTTPException(
            status_code=500,
            detail="API key validation not configured"
        )

    api_key = credentials.credentials

    if api_key != HIREWAND_API_KEY:
        logger.warning(f"Invalid Hirewand API key attempted: {api_key[:8]}...")
        raise HTTPException(
            status_code=401,
            detail="Invalid API key"
        )

    logger.info("Hirewand API key validated successfully")
    return api_key