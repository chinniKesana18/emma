# app/api/calls.py
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from bson import ObjectId
import bson
from pydantic import BaseModel

from app.core.logger import logger
from app.db.client import get_db
from app.core.security import get_current_user, require_role
from app.models.schemas import CallbackRequest
from app.services.call_handler import trigger_call
from datetime import datetime, timezone
#from app.utils.call_queue_manager import CallQueueManager
from app.utils.exotel_helper import is_number_dnd

router = APIRouter()

@router.post("/call/start/{candidate_id}")
def start_call(candidate_id: str, current_user: dict = Depends(get_current_user)):
    db = get_db()
    candidate = db["candidates"].find_one({"_id": ObjectId(candidate_id)})
    print("candidate23",candidate)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    job = db["jobs"].find_one({"_id": ObjectId(candidate["job_id"])})
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    project = db["projects"].find_one({"job_id": ObjectId(candidate["job_id"])})
    print("project123",project)
    call_doc = {
        "_id": str(bson.ObjectId()),
        "candidate_id": str(candidate["_id"]),
        "job_id": str(candidate["job_id"]),
        "project_id": str(project["_id"]) if project else None,
        "status": "Initiated",
        "created_by": current_user["email"],
        "scheduled_at": datetime.now(timezone.utc),
        "created_at": datetime.now(timezone.utc),
        "phone_number": candidate["phone_number"]
    }

    # Insert the call_doc into the call_logs collection
    result = db.call_logs.insert_one(call_doc)
    # if is_number_dnd(call_doc["phone_number"]):
    #     logger.info(f"Number {call_doc['phone_number']} is in DND. Marking call as failed.")
    #     db.call_logs.update_one(
    #         {"_id": call_doc["_id"]},
    #         {"$set": {
    #             "status": "failed",
    #             "failure_reason": "Number is in DND",
    #             "failed_at": datetime.now(timezone.utc)
    #         }}
    #     )
    #     return {"message": "Call not initiated. Number is in DND.", "call_id": str(call_doc["_id"])}
    
    trigger_call(call_doc)
    return {"message": "Call started", "call_id": str(call_doc["_id"])}


@router.get("/call-logs")
def get_call_logs(current_user: dict = Depends(get_current_user)):
    db = get_db()
    logs = list(db["call_logs"].find({"created_by": current_user["email"]}, {"_id": 0}))
    return {"logs": logs}


@router.get("/{project_id}/debug-calls")
def debug_calls_detailed(
        project_id: str,
        current_user: dict = Depends(get_current_user)
):
    """Get detailed debug information about calls"""
    db = get_db()

    # Get all calls for this project with full details
    calls = list(db.call_logs.find(
        {"project_id": project_id},
        {
            "_id": 1, "status": 1, "attempt_count": 1, "retry_after": 1,
            "created_at": 1, "last_attempted_at": 1, "candidate_name": 1,
            "scheduled_at": 1, "call_sid": 1, "failure_reason": 1
        }
    ).sort("created_at", 1))

    current_time = datetime.now(timezone.utc)

    # Organize calls by status
    calls_by_status = {
        "scheduled": [],
        "queued": [],
        "in_progress": [],
        "initiated": [],
        "ringing": [],
        "completed": [],
        "failed": []
    }

    ready_for_processing = []
    waiting_for_retry = []

    for call in calls:
        status = call["status"]
        call_info = {
            "call_id": str(call["_id"]),
            "candidate_name": call.get("candidate_name", "Unknown"),
            "status": status,
            "attempt_count": call.get("attempt_count", 0),
            "created_at": call["created_at"],
            "last_attempted_at": call.get("last_attempted_at"),
            "call_sid": call.get("call_sid"),
            "failure_reason": call.get("failure_reason")
        }

        calls_by_status[status].append(call_info)

        # Check if ready for processing
        if status == "queued":
            retry_after = call.get("retry_after")
            if retry_after and retry_after > current_time:
                wait_time = int((retry_after - current_time).total_seconds())
                waiting_for_retry.append({
                    **call_info,
                    "retry_after": retry_after,
                    "wait_time_seconds": wait_time
                })
            else:
                ready_for_processing.append(call_info)

    return {
        "project_id": project_id,
        "current_time": current_time,
        "summary": {
            "total_calls": len(calls),
            "by_status": {status: len(calls_by_status[status]) for status in calls_by_status},
            "ready_for_processing": len(ready_for_processing),
            "waiting_for_retry": len(waiting_for_retry)
        },
        "calls_by_status": calls_by_status,
        "ready_for_processing": ready_for_processing,
        "waiting_for_retry": waiting_for_retry,
        "next_action": {
            "message": "Manually trigger next call" if ready_for_processing else "No calls ready",
            "endpoint": f"/projects/{project_id}/force-next-call"
        }
    }


@router.get("/call-status/{call_id}")
def get_call_status(
        call_id: str,
        current_user: dict = Depends(get_current_user)
):
    """Get current status of a specific call"""
    db = get_db()

    call = db.call_logs.find_one({"_id": call_id})
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")

    return {
        "call_id": call_id,
        "status": call.get("status"),
        "attempt_count": call.get("attempt_count", 0),
        "failure_reason": call.get("failure_reason"),
        "call_sid": call.get("call_sid"),
        "ai_call_id": call.get("ai_call_id"),
        "last_attempted_at": call.get("last_attempted_at"),
        "created_at": call.get("created_at"),
        "events": call.get("events", []),
        "full_call_doc": call  # Include full document for debugging
    }


# EMERGENCY STOP - Add this endpoint immediately
@router.post("/admin/emergency-stop-all")
def emergency_stop_all_campaigns(
        current_user: dict = Depends(require_role(["Admin"]))
):
    """EMERGENCY: Stop all campaigns and cancel all calls"""
    db = get_db()

    # 1. Mark all in-progress projects as paused
    projects_result = db.projects.update_many(
        {"status": "in_progress"},
        {"$set": {
            "status": "paused",
            "paused_at": datetime.now(timezone.utc),
            "paused_by": current_user["email"],
            "emergency_stop": True
        }}
    )

    # 2. Cancel all queued calls
    queued_result = db.call_logs.update_many(
        {"status": {"$in": ["queued", "scheduled"]}},
        {"$set": {
            "status": "cancelled",
            "cancelled_at": datetime.now(timezone.utc),
            "cancelled_by": current_user["email"],
            "cancel_reason": "Emergency stop - all campaigns"
        }}
    )

    # 3. Mark all active calls as interrupted
    active_result = db.call_logs.update_many(
        {"status": {"$in": ["in_progress", "initiated", "ringing"]}},
        {"$set": {
            "status": "interrupted",
            "interrupted_at": datetime.now(timezone.utc),
            "interrupted_by": current_user["email"],
            "interrupt_reason": "Emergency stop - all campaigns"
        }}
    )

    logger.critical(f"EMERGENCY STOP executed by {current_user['email']}")
    logger.critical(f"Paused {projects_result.modified_count} projects")
    logger.critical(f"Cancelled {queued_result.modified_count} queued calls")
    logger.critical(f"Interrupted {active_result.modified_count} active calls")

    return {
        "emergency_stop": True,
        "timestamp": datetime.now(timezone.utc),
        "executed_by": current_user["email"],
        "results": {
            "projects_paused": projects_result.modified_count,
            "queued_calls_cancelled": queued_result.modified_count,
            "active_calls_interrupted": active_result.modified_count
        },
        "message": "All campaigns have been emergency stopped"
    }



