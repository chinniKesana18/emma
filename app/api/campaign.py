# app/api/campaign.py

from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks

from app.core.security import get_current_user, require_role
from app.db.client import get_db

from app.utils.call_queue_manager import CallQueueManager
from app.core.logger import logger
from datetime import datetime, timezone, timedelta
from bson import ObjectId
import bson

router = APIRouter()

# Assuming these are defined elsewhere in your application
STATUS_IN_PROGRESS = "in_progress"
STATUS_COMPLETED = "completed"


@router.post("/{project_id}/start-campaign")
def start_campaign(
        project_id: str,
        background_tasks: BackgroundTasks,
        current_user: dict = Depends(get_current_user)
):
    db = get_db()

    project = db["projects"].find_one({"_id": ObjectId(project_id)})
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.get("status") == STATUS_IN_PROGRESS:
        raise HTTPException(status_code=400, detail="Campaign already launched")

    if not project.get("job_id"):
        raise HTTPException(status_code=400, detail="No job added to this project yet")

    candidates = list(db["candidates"].find({"job_id": project["job_id"]}))
    if not candidates:
        raise HTTPException(status_code=400, detail="No candidates found for this job")

    # Create a new campaign
    campaign_id = str(bson.ObjectId())

    # Create call documents for all candidates
    for candidate in candidates:
        call_doc = {
            "_id": str(bson.ObjectId()),
            "candidate_id": str(candidate["_id"]),
            "job_id": str(project["job_id"]),
            "project_id": str(project["_id"]),
            "campaign_id": campaign_id,
            "status": "scheduled",  # Initial status
            "created_by": current_user["email"],
            "scheduled_at": datetime.now(timezone.utc),
            "created_at": datetime.now(timezone.utc),
            "phone_number": candidate["phone_number"],
            "candidate_name": candidate["name"]
        }
        # Insert the call document first
        db.call_logs.insert_one(call_doc)

    # Update the project status
    db["projects"].update_one(
        {"_id": ObjectId(project_id)},
        {"$set": {
            "status": STATUS_IN_PROGRESS,
            "campaign_id": campaign_id,
            "updated_at": datetime.now(timezone.utc),
            "total_candidates": len(candidates)
        }}
    )

    # Enqueue all calls and start the first one in the background
    background_tasks.add_task(CallQueueManager.enqueue_calls, str(project["_id"]), campaign_id)
    background_tasks.add_task(CallQueueManager.process_next_call)

    return {
        "message": f"Campaign launched. {len(candidates)} candidates will be contacted one at a time.",
        "job_id": str(project["job_id"]),
        "project_status": STATUS_IN_PROGRESS,
        "campaign_id": campaign_id
    }


@router.post("/{project_id}/retry-campaign")
def retry_campaign(
        project_id: str,
        background_tasks: BackgroundTasks,
        current_user: dict = Depends(get_current_user)
):
    """Re-process any failed calls that need to be retried"""
    db = get_db()

    project = db["projects"].find_one({"_id": ObjectId(project_id)})
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Find calls that need to be retried
    retry_count = db.call_logs.count_documents({
        "project_id": str(project_id),
        "status": "queued",
        "attempt_count": 1  # Already attempted once
    })

    if retry_count == 0:
        return {
            "message": "No calls to retry at this time.",
            "project_id": str(project_id)
        }

    # Start processing calls if none are active
    background_tasks.add_task(CallQueueManager.process_next_call)

    return {
        "message": f"Retrying {retry_count} failed calls.",
        "project_id": str(project_id)
    }


@router.get("/{project_id}/campaign-status")
def get_campaign_status(
        project_id: str,
        current_user: dict = Depends(get_current_user)
):
    """Get the status of a campaign"""
    db = get_db()

    project = db["projects"].find_one({"_id": ObjectId(project_id)})
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Get call statistics
    total_calls = db.call_logs.count_documents({"project_id": str(project_id)})
    completed_calls = db.call_logs.count_documents({
        "project_id": str(project_id),
        "status": "completed"
    })
    failed_calls = db.call_logs.count_documents({
        "project_id": str(project_id),
        "status": "failed"
    })
    queued_calls = db.call_logs.count_documents({
        "project_id": str(project_id),
        "status": "queued"
    })
    in_progress_calls = db.call_logs.count_documents({
        "project_id": str(project_id),
        "status": {"$in": ["in_progress", "initiated", "ringing"]}
    })

    # Create active call info if any
    active_call = None
    if in_progress_calls > 0:
        call_doc = db.call_logs.find_one({
            "project_id": str(project_id),
            "status": {"$in": ["in_progress", "initiated", "ringing"]}
        })
        if call_doc:
            active_call = {
                "call_id": str(call_doc["_id"]),
                "candidate_name": call_doc.get("candidate_name", "Unknown"),
                "status": call_doc.get("call_status", "unknown"),
                "duration": call_doc.get("call_duration", 0),
                "attempt_count": call_doc.get("attempt_count", 1)
            }

    return {
        "project_id": str(project_id),
        "project_status": project.get("status", "unknown"),
        "campaign_statistics": {
            "total_calls": total_calls,
            "completed_calls": completed_calls,
            "failed_calls": failed_calls,
            "queued_calls": queued_calls,
            "in_progress_calls": in_progress_calls,
            "active_call": active_call
        }
    }


# Additional endpoint for campaign.py
@router.get("/{project_id}/queue-status")
def get_queue_status(
        project_id: str,
        current_user: dict = Depends(get_current_user)
):
    """Get detailed status of the call queue for a specific project"""
    db = get_db()

    # Verify project exists and user has access
    project = db["projects"].find_one({"_id": ObjectId(project_id)})
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    queue_status = CallQueueManager.get_queue_status(project_id)

    # Add time until next retry
    next_retry_call = db.call_logs.find_one({
        "project_id": project_id,
        "status": "queued",
        "retry_after": {"$gt": datetime.now(timezone.utc)}
    }, sort=[("retry_after", 1)])

    if next_retry_call:
        time_until_retry = next_retry_call["retry_after"] - datetime.now(timezone.utc)
        queue_status["next_retry_in_seconds"] = int(time_until_retry.total_seconds())
    else:
        queue_status["next_retry_in_seconds"] = None

    return {
        "project_id": project_id,
        "project_status": project.get("status"),
        "queue_status": queue_status
    }


# Fixed endpoint for campaign.py - correct parameter order
from fastapi import BackgroundTasks


@router.get("/{project_id}/queue-status")
def get_queue_status(
        project_id: str,
        current_user: dict = Depends(get_current_user)
):
    """Get detailed status of the call queue for a specific project"""
    db = get_db()

    # Verify project exists and user has access
    project = db["projects"].find_one({"_id": ObjectId(project_id)})
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    queue_status = CallQueueManager.get_queue_status(project_id)

    # Add time until next retry
    next_retry_call = db.call_logs.find_one({
        "project_id": project_id,
        "status": "queued",
        "retry_after": {"$gt": datetime.now(timezone.utc)}
    }, sort=[("retry_after", 1)])

    if next_retry_call:
        time_until_retry = next_retry_call["retry_after"] - datetime.now(timezone.utc)
        queue_status["next_retry_in_seconds"] = int(time_until_retry.total_seconds())
    else:
        queue_status["next_retry_in_seconds"] = None

    return {
        "project_id": project_id,
        "project_status": project.get("status"),
        "queue_status": queue_status
    }


@router.post("/emergency-stop/{project_id}")
def emergency_stop_campaign(
        project_id: str,
        background_tasks: BackgroundTasks,  # Moved before default parameter
        current_user: dict = Depends(require_role(["Admin"]))  # Default parameter last
):
    """Emergency stop for a campaign - marks all queued calls as cancelled"""
    db = get_db()

    project = db["projects"].find_one({"_id": ObjectId(project_id)})
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Mark all queued/scheduled calls as cancelled
    result = db.call_logs.update_many(
        {
            "project_id": project_id,
            "status": {"$in": ["queued", "scheduled"]}
        },
        {"$set": {
            "status": "cancelled",
            "cancelled_at": datetime.now(timezone.utc),
            "cancelled_by": current_user["email"]
        }}
    )

    # Update project status
    db.projects.update_one(
        {"_id": ObjectId(project_id)},
        {"$set": {
            "status": "cancelled",
            "cancelled_at": datetime.now(timezone.utc)
        }}
    )

    return {
        "message": f"Campaign stopped. {result.modified_count} calls cancelled.",
        "project_id": project_id
    }


# Add these endpoints to campaign.py for debugging and manual control

@router.get("/{project_id}/queue-debug")
def debug_queue_status(
        project_id: str,
        current_user: dict = Depends(get_current_user)
):
    """Debug endpoint to get detailed queue information"""
    db = get_db()

    # Get all calls for this project with detailed info
    calls = list(db.call_logs.find(
        {"project_id": project_id},
        {"_id": 1, "status": 1, "attempt_count": 1, "retry_after": 1,
         "created_at": 1, "last_attempted_at": 1, "candidate_name": 1}
    ).sort("created_at", 1))

    # Check if any calls are ready to process
    current_time = datetime.now(timezone.utc)
    ready_calls = []
    waiting_for_retry = []

    for call in calls:
        if call["status"] == "queued":
            retry_after = call.get("retry_after")
            if retry_after and retry_after > current_time:
                wait_time = int((retry_after - current_time).total_seconds())
                waiting_for_retry.append({
                    "call_id": str(call["_id"]),
                    "candidate_name": call.get("candidate_name", "Unknown"),
                    "wait_time_seconds": wait_time
                })
            else:
                ready_calls.append({
                    "call_id": str(call["_id"]),
                    "candidate_name": call.get("candidate_name", "Unknown"),
                    "attempt_count": call.get("attempt_count", 0)
                })

    # Check scheduler status (if using background tasks)
    active_background_tasks = 0  # This would need to be implemented based on your setup

    return {
        "project_id": project_id,
        "current_time": current_time,
        "total_calls": len(calls),
        "calls_by_status": {
            status: len([c for c in calls if c["status"] == status])
            for status in ["scheduled", "queued", "in_progress", "completed", "failed"]
        },
        "ready_to_process": ready_calls,
        "waiting_for_retry": waiting_for_retry,
        "scheduler_info": {
            "active_background_tasks": active_background_tasks,
            "next_ready_call": ready_calls[0] if ready_calls else None
        }
    }


@router.post("/{project_id}/force-next-call")
def force_next_call(
        project_id: str,
        background_tasks: BackgroundTasks,
        current_user: dict = Depends(get_current_user)
):
    """Manually force processing of the next call in the queue"""
    db = get_db()

    # Check if there's already an active call
    active_call = db.call_logs.find_one({
        "project_id": project_id,
        "status": {"$in": ["in_progress", "initiated", "ringing"]}
    })

    if active_call:
        return {
            "error": "Cannot force next call - there's already an active call",
            "active_call_id": str(active_call["_id"]),
            "active_call_status": active_call["status"]
        }

    # Force process the next call
    background_tasks.add_task(CallQueueManager.process_next_call)

    return {
        "message": "Forced processing of next call in queue",
        "project_id": project_id,
        "triggered_by": current_user["email"],
        "timestamp": datetime.now(timezone.utc)
    }


# Add this endpoint to your campaign.py or calls.py

@router.post("/reset-stuck-calls")
def reset_stuck_calls(
        background_tasks: BackgroundTasks,
        current_user: dict = Depends(require_role(["Admin"]))
):
    """Reset calls that have been stuck in 'active' status for too long"""
    db = get_db()

    # Define "stuck" as being in active status for more than 10 minutes
    stuck_threshold = datetime.now(timezone.utc) - timedelta(minutes=10)

    # Find stuck calls
    stuck_calls = list(db.call_logs.find({
        "status": {"$in": ["in_progress", "initiated", "ringing"]},
        "last_attempted_at": {"$lt": stuck_threshold}
    }))

    if not stuck_calls:
        return {
            "message": "No stuck calls found",
            "stuck_count": 0
        }

    # Reset stuck calls to queued status
    stuck_call_ids = [call["_id"] for call in stuck_calls]
    result = db.call_logs.update_many(
        {"_id": {"$in": stuck_call_ids}},
        {"$set": {
            "status": "queued",
            "reset_at": datetime.now(timezone.utc),
            "reset_by": current_user["email"],
            # Reset attempt count to give them fresh attempts
            "attempt_count": 0
        }}
    )

    # Try to process calls again
    background_tasks.add_task(CallQueueManager.process_next_call)

    logger.info(f"Reset {result.modified_count} stuck calls by {current_user['email']}")

    return {
        "message": f"Reset {result.modified_count} stuck calls",
        "stuck_calls": [
            {
                "call_id": str(call["_id"]),
                "candidate_name": call.get("candidate_name", "Unknown"),
                "stuck_since": call.get("last_attempted_at")
            }
            for call in stuck_calls
        ]
    }


@router.get("/system-status")
def get_system_status(current_user: dict = Depends(get_current_user)):
    """Get overall system status including stuck calls"""
    db = get_db()

    # Count calls by status
    pipeline = [
        {"$group": {
            "_id": "$status",
            "count": {"$sum": 1}
        }}
    ]
    status_counts = {
        result["_id"]: result["count"]
        for result in db.call_logs.aggregate(pipeline)
    }

    # Count stuck calls
    stuck_threshold = datetime.now(timezone.utc) - timedelta(minutes=10)
    stuck_count = db.call_logs.count_documents({
        "status": {"$in": ["in_progress", "initiated", "ringing"]},
        "last_attempted_at": {"$lt": stuck_threshold}
    })

    # Get scheduler health
    from app.utils.call_scheduler import get_scheduler_health
    scheduler_health = get_scheduler_health()

    return {
        "timestamp": datetime.now(timezone.utc),
        "call_status_counts": status_counts,
        "stuck_calls_count": stuck_count,
        "scheduler_health": scheduler_health,
        "actions": {
            "reset_stuck_calls": "/reset-stuck-calls",
            "force_next_call": "/projects/{project_id}/force-next-call"
        }
    }


@router.get("/{project_id}/call-timeline")
def get_call_timeline(
        project_id: str,
        current_user: dict = Depends(get_current_user)
):
    """Get timeline of all call activities for a project"""
    db = get_db()

    # Get all calls with their events
    calls = list(db.call_logs.find(
        {"project_id": project_id},
        {
            "_id": 1, "candidate_name": 1, "status": 1, "attempt_count": 1,
            "created_at": 1, "last_attempted_at": 1, "completed_at": 1, "failed_at": 1,
            "events": 1, "retry_after": 1
        }
    ).sort("created_at", 1))

    timeline = []

    for call in calls:
        call_timeline = {
            "call_id": str(call["_id"]),
            "candidate_name": call.get("candidate_name", "Unknown"),
            "current_status": call["status"],
            "attempt_count": call.get("attempt_count", 0),
            "events": [
                {
                    "timestamp": call["created_at"],
                    "event": "call_created",
                    "status": "scheduled"
                }
            ]
        }

        # Add attempt events
        if call.get("last_attempted_at"):
            call_timeline["events"].append({
                "timestamp": call["last_attempted_at"],
                "event": "call_attempted",
                "status": "in_progress"
            })

        # Add completion/failure events
        if call.get("completed_at"):
            call_timeline["events"].append({
                "timestamp": call["completed_at"],
                "event": "call_completed",
                "status": "completed"
            })
        elif call.get("failed_at"):
            call_timeline["events"].append({
                "timestamp": call["failed_at"],
                "event": "call_failed",
                "status": "failed"
            })

        # Add Twilio events if available
        if call.get("events"):
            for event in call["events"]:
                call_timeline["events"].append({
                    "timestamp": event["timestamp"],
                    "event": f"twilio_{event['event_type']}",
                    "status": event["event_type"]
                })

        # Sort events by timestamp
        call_timeline["events"].sort(key=lambda x: x["timestamp"])

        # Add retry info
        if call.get("retry_after"):
            call_timeline["retry_after"] = call["retry_after"]
            current_time = datetime.now(timezone.utc)
            if call["retry_after"] > current_time:
                call_timeline["retry_in_seconds"] = int((call["retry_after"] - current_time).total_seconds())

        timeline.append(call_timeline)

    return {
        "project_id": project_id,
        "call_timeline": timeline
    }