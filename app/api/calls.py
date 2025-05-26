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
    
    # Add the inserted ID to the call_doc so it can be used or returned if needed
    # call_doc["_id"] = result.inserted_id
    print("call_doc",call_doc)
    trigger_call(call_doc)
    return {"message": "Call started", "call_id": str(call_doc["_id"])}


@router.get("/call-logs")
def get_call_logs(current_user: dict = Depends(get_current_user)):
    db = get_db()
    logs = list(db["call_logs"].find({"created_by": current_user["email"]}, {"_id": 0}))
    return {"logs": logs}


# @router.post("/process-next-call")
# def process_next_call(
#         background_tasks: BackgroundTasks,
#         current_user: dict = Depends(get_current_user)
# ):
#     """
#     Manually trigger processing of the next call in the queue.
#     Useful for testing or manual intervention.
#     """
#     # Process next call in the background to avoid blocking
#     background_tasks.add_task(CallQueueManager.process_next_call)
#
#     return {
#         "message": "Processing next call in queue",
#         "requested_by": current_user["email"],
#         "timestamp": datetime.now(timezone.utc)
#     }
#
#
# @router.post("/retry-failed/{call_id}")
# def retry_failed_call(
#         call_id: str,
#         background_tasks: BackgroundTasks,
#         current_user: dict = Depends(get_current_user)
# ):
#     """
#     Retry a specific failed call
#     """
#     db = get_db()
#
#     # Find the call
#     call = db.call_logs.find_one({"_id": call_id})
#     if not call:
#         raise HTTPException(status_code=404, detail="Call not found")
#
#     # Make sure it's a failed call
#     if call.get("status") not in ["failed"]:
#         raise HTTPException(status_code=400, detail="Only failed calls can be retried")
#
#     # Reset the call status to queued
#     db.call_logs.update_one(
#         {"_id": call_id},
#         {"$set": {
#             "status": "queued",
#             "updated_at": datetime.now(timezone.utc),
#             "updated_by": current_user["email"],
#             # Reset the attempt count to 0 to give it two more attempts
#             "attempt_count": 0
#         }}
#     )
#
#     # Try to process the next call
#     background_tasks.add_task(CallQueueManager.process_next_call)
#
#     return {
#         "message": f"Call {call_id} queued for retry",
#         "call_id": call_id
#     }


# Add these debug endpoints to your campaign.py or calls.py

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


# @router.post("/{project_id}/debug-process-call")
# def debug_process_call(
#         project_id: str,
#         background_tasks: BackgroundTasks,
#         current_user: dict = Depends(get_current_user)
# ):
#     """Debug version of process next call with detailed logging"""
#     db = get_db()
#
#     # Check if there's already an active call
#     active_call = db.call_logs.find_one({
#         "project_id": project_id,
#         "status": {"$in": ["in_progress", "initiated", "ringing"]}
#     })
#
#     if active_call:
#         return {
#             "blocked": True,
#             "active_call": {
#                 "call_id": str(active_call["_id"]),
#                 "candidate_name": active_call.get("candidate_name", "Unknown"),
#                 "status": active_call["status"],
#                 "last_attempted_at": active_call.get("last_attempted_at")
#             },
#             "message": "Cannot process next call - another call is active"
#         }
#
#     # Get the next call from the queue
#     next_call = db.call_logs.find_one(
#         {
#             "project_id": project_id,
#             "status": "queued",
#             "$or": [
#                 {"retry_after": {"$exists": False}},
#                 {"retry_after": {"$lte": datetime.now(timezone.utc)}}
#             ]
#         },
#         sort=[("attempt_count", 1), ("created_at", 1)]
#     )
#
#     if not next_call:
#         # Show what calls we DO have
#         all_calls = list(db.call_logs.find({"project_id": project_id}).sort("created_at", 1))
#         return {
#             "no_calls_ready": True,
#             "message": "No calls in queue ready for processing",
#             "all_calls_summary": [
#                 {
#                     "call_id": str(call["_id"]),
#                     "status": call["status"],
#                     "attempt_count": call.get("attempt_count", 0),
#                     "retry_after": call.get("retry_after")
#                 }
#                 for call in all_calls
#             ],
#             "total_calls": len(all_calls)
#         }
#
#     # Update status to in_progress
#     attempt_count = next_call.get("attempt_count", 0) + 1
#     update_result = db.call_logs.update_one(
#         {"_id": next_call["_id"]},
#         {"$set": {
#             "status": "in_progress",
#             "attempt_count": attempt_count,
#             "last_attempted_at": datetime.now(timezone.utc)
#         },
#             "$unset": {"retry_after": ""}
#         }
#     )
#
#     if update_result.modified_count == 0:
#         return {
#             "error": True,
#             "message": f"Failed to update call {next_call['_id']} to in-progress"
#         }
#
#
#     debug_info = {
#         "call_processing": True,
#         "call_id": str(next_call["_id"]),
#         "candidate_name": next_call.get("candidate_name", "Unknown"),
#         "attempt_count": attempt_count,
#         "project_id": project_id,
#         "candidate_id": next_call.get("candidate_id"),
#         "job_id": next_call.get("job_id"),
#         "next_step": "Call trigger_call function"
#     }
#
#     # Actually trigger the call
#     from app.services.call_handler import trigger_call
#     success = trigger_call(next_call)
#
#     debug_info["call_triggered"] = success
#     debug_info["timestamp"] = datetime.now(timezone.utc)
#
#     return debug_info


# @router.get("/call-handler-debug/{call_id}")
# def debug_call_handler(
#         call_id: str,
#         current_user: dict = Depends(get_current_user)
# ):
#     """Debug specific call handler details"""
#     db = get_db()
#
#     # Get the call
#     call_doc = db.call_logs.find_one({"_id": call_id})
#     if not call_doc:
#         raise HTTPException(status_code=404, detail="Call not found")
#
#     # Get associated data
#     candidate = db.candidates.find_one({"_id": ObjectId(call_doc["candidate_id"])})
#     job = db.jobs.find_one({"_id": ObjectId(call_doc["job_id"])})
#     project = db.projects.find_one({"_id": ObjectId(call_doc["project_id"])})
#
#     # Check template
#     template = None
#     if project and project.get("template_id"):
#         template = db.templates.find_one({"_id": ObjectId(project["template_id"])})
#
#     return {
#         "call_id": call_id,
#         "call_doc": {
#             "status": call_doc.get("status"),
#             "attempt_count": call_doc.get("attempt_count", 0),
#             "failure_reason": call_doc.get("failure_reason"),
#             "call_sid": call_doc.get("call_sid")
#         },
#         "candidate": {
#             "exists": candidate is not None,
#             "id": str(candidate["_id"]) if candidate else None,
#             "name": candidate.get("name") if candidate else None,
#             "phone": candidate.get("phone_number") if candidate else None
#         },
#         "job": {
#             "exists": job is not None,
#             "id": str(job["_id"]) if job else None,
#             "title": job.get("job_title") if job else None
#         },
#         "project": {
#             "exists": project is not None,
#             "id": str(project["_id"]) if project else None,
#             "name": project.get("project_name") if project else None,
#             "template_id": str(project.get("template_id")) if project and project.get("template_id") else None
#         },
#         "template": {
#             "exists": template is not None,
#             "id": str(template["_id"]) if template else None,
#             "name": template.get("name") if template else None
#         },
#         "missing_data": {
#             "candidate": candidate is None,
#             "job": job is None,
#             "project": project is None,
#             "template": template is None
#         }
#     }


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
        "ultravox_call_id": call.get("ultravox_call_id"),
        "last_attempted_at": call.get("last_attempted_at"),
        "created_at": call.get("created_at"),
        "events": call.get("events", []),
        "full_call_doc": call  # Include full document for debugging
    }


# Add this endpoint to reset all stuck calls system-wide

# @router.post("/admin/reset-all-stuck-calls")
# def reset_all_stuck_calls(
#         background_tasks: BackgroundTasks,
#         current_user: dict = Depends(require_role(["Admin"]))
# ):
#     """Reset ALL stuck calls across the entire system"""
#     db = get_db()
#
#     # Define "stuck" as being in active status for more than 5 minutes
#     stuck_threshold = datetime.now(timezone.utc) - timedelta(minutes=5)
#
#     # Find all stuck calls system-wide
#     stuck_calls = list(db.call_logs.find({
#         "status": {"$in": ["in_progress", "initiated", "ringing"]},
#         "$or": [
#             {"last_attempted_at": {"$lt": stuck_threshold}},
#             {"last_attempted_at": {"$exists": False}}  # Never attempted
#         ]
#     }))
#
#     if not stuck_calls:
#         return {
#             "message": "No stuck calls found",
#             "stuck_count": 0
#         }
#
#     # Reset stuck calls to failed status (they were stuck too long)
#     stuck_call_ids = [call["_id"] for call in stuck_calls]
#     result = db.call_logs.update_many(
#         {"_id": {"$in": stuck_call_ids}},
#         {"$set": {
#             "status": "failed",
#             "failed_at": datetime.now(timezone.utc),
#             "failure_reason": "Reset due to being stuck in active status",
#             "reset_by": current_user["email"]
#         }}
#     )
#
#     # Get projects affected
#     projects_affected = set(call.get("project_id") for call in stuck_calls if call.get("project_id"))
#
#     logger.info(f"Reset {result.modified_count} stuck calls across {len(projects_affected)} projects")
#
#     # Try to process calls again
#     background_tasks.add_task(CallQueueManager.process_next_call)
#
#     return {
#         "message": f"Reset {result.modified_count} stuck calls",
#         "projects_affected": list(projects_affected),
#         "stuck_calls_sample": [
#             {
#                 "call_id": str(call["_id"]),
#                 "project_id": call.get("project_id"),
#                 "candidate_name": call.get("candidate_name", "Unknown"),
#                 "status": call["status"],
#                 "last_attempted_at": call.get("last_attempted_at")
#             }
#             for call in stuck_calls[:5]  # Show first 5 as sample
#         ],
#         "total_stuck": len(stuck_calls)
#     }


# @router.get("/admin/system-call-status")
# def get_system_call_status(current_user: dict = Depends(require_role(["Admin"]))):
#     """Get system-wide call status"""
#     db = get_db()
#
#     # Count calls by status system-wide
#     pipeline = [
#         {"$group": {
#             "_id": "$status",
#             "count": {"$sum": 1}
#         }}
#     ]
#     status_counts = {
#         result["_id"]: result["count"]
#         for result in db.call_logs.aggregate(pipeline)
#     }
#
#     # Find old stuck calls
#     stuck_threshold = datetime.now(timezone.utc) - timedelta(minutes=5)
#     stuck_calls = db.call_logs.count_documents({
#         "status": {"$in": ["in_progress", "initiated", "ringing"]},
#         "$or": [
#             {"last_attempted_at": {"$lt": stuck_threshold}},
#             {"last_attempted_at": {"$exists": False}}
#         ]
#     })
#
#     # Active calls by project
#     active_by_project = list(db.call_logs.aggregate([
#         {"$match": {"status": {"$in": ["in_progress", "initiated", "ringing"]}}},
#         {"$group": {
#             "_id": "$project_id",
#             "count": {"$sum": 1}
#         }}
#     ]))
#
#     return {
#         "system_status": {
#             "total_calls": sum(status_counts.values()),
#             "status_breakdown": status_counts,
#             "stuck_calls": stuck_calls,
#             "active_calls_by_project": active_by_project
#         },
#         "actions": {
#             "reset_stuck_calls": "/admin/reset-all-stuck-calls"
#         }
#     }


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


# @router.post("/admin/quick-stop")
# def quick_stop_all_calls(current_user: dict = Depends(get_current_user)):
#     """Quick stop - cancel all queued calls immediately"""
#     db = get_db()
#
#     # Just cancel everything that's not already completed/failed
#     result = db.call_logs.update_many(
#         {"status": {"$in": ["queued", "scheduled", "in_progress", "initiated", "ringing"]}},
#         {"$set": {
#             "status": "cancelled",
#             "cancelled_at": datetime.now(timezone.utc),
#             "cancelled_by": current_user["email"],
#             "cancel_reason": "Quick stop"
#         }}
#     )
#
#     return {
#         "stopped": True,
#         "calls_cancelled": result.modified_count,
#         "timestamp": datetime.now(timezone.utc)
#     }






