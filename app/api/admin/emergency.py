from fastapi import APIRouter, HTTPException, Depends
from app.core.security import require_role
from app.db.client import get_db
from datetime import datetime, timezone, timedelta
from app.core.logger import logger
from app.tasks.call_tasks import celery_app

router = APIRouter(prefix="/emergency", tags=["Emergency Controls"])


@router.post("/stop-all-campaigns")
def emergency_stop_all(current_user: dict = Depends(require_role(["Admin"]))):
    """Emergency stop - purge all Celery queues"""

    # Purge all queues
    celery_app.control.purge()

    # Update database
    db = get_db()

    # Stop all projects
    projects_result = db.projects.update_many(
        {"status": "in_progress"},
        {"$set": {
            "status": "paused",
            "paused_at": datetime.now(timezone.utc),
            "paused_by": current_user["email"]
        }}
    )

    # Cancel queued calls
    calls_result = db.call_logs.update_many(
        {"status": {"$in": ["queued", "scheduled_callback"]}},
        {"$set": {
            "status": "cancelled",
            "cancelled_at": datetime.now(timezone.utc),
            "cancelled_by": current_user["email"]
        }}
    )

    return {
        "message": "All campaigns stopped",
        "projects_paused": projects_result.modified_count,
        "calls_cancelled": calls_result.modified_count
    }


@router.post("/reset-stuck-calls")
def reset_stuck_calls(
        current_user: dict = Depends(require_role(["Admin"]))
):
    """Reset calls stuck in active status"""
    db = get_db()

    stuck_threshold = datetime.now(timezone.utc) - timedelta(minutes=5)

    result = db.call_logs.update_many(
        {
            "status": {"$in": ["in_progress", "initiated", "ringing"]},
            "$or": [
                {"last_attempted_at": {"$lt": stuck_threshold}},
                {"last_attempted_at": {"$exists": False}}
            ]
        },
        {"$set": {
            "status": "failed",
            "failed_at": datetime.now(timezone.utc),
            "failure_reason": "Reset due to being stuck",
            "reset_by": current_user["email"]
        }}
    )

    return {
        "message": f"Reset {result.modified_count} stuck calls",
        "timestamp": datetime.now(timezone.utc)
    }