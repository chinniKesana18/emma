# app/api/campaign.py - Updated to use Celery

from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks

from app.constants import STATUS_IN_PROGRESS, STATUS_COMPLETED
from app.core.security import get_current_user
from app.db.client import get_db
from app.core.logger import logger
from datetime import datetime, timezone
from bson import ObjectId
import bson

# Import Celery tasks
from app.tasks.call_tasks import start_campaign, check_campaign_completion

router = APIRouter(
    prefix="/campaigns",
    tags=["Campaign"]
)

# Constants



@router.post("/{project_id}/start-campaign")
async def start_campaign_endpoint(
        project_id: str,
        current_user: dict = Depends(get_current_user)
):
    """
    Start a campaign using Celery for sequential call processing
    """
    db = get_db()

    project = db["projects"].find_one({"_id": ObjectId(project_id)})
    print("project112234545",project)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.get("status") == STATUS_IN_PROGRESS:
        raise HTTPException(status_code=400, detail="Campaign already launched")

    if not project.get("job_id"):
        raise HTTPException(status_code=400, detail="No job added to this project yet")

    candidates = list(db["candidates"].find({"job_id": project["job_id"]}))
    if not candidates:
        raise HTTPException(status_code=400, detail="No candidates found for this job")

    # Create a new campaign ID
    campaign_id = str(bson.ObjectId())

    # Create call documents for all candidates
    call_docs_created = 0
    for candidate in candidates:
        # Check if call already exists for this candidate in this project
        can_id=str(candidate["_id"])
        existing_call = db.call_logs.find_one({
            "candidate_id": str(candidate["_id"]),
            "project_id": str(project["_id"])
        })
        print("candidate_id",can_id)
        if existing_call:
            # Update existing call instead of creating new one
            db.call_logs.update_one(
                {"_id": existing_call["_id"]},
                {"$set": {
                    "campaign_id": campaign_id,
                    "status": "scheduled",
                    "updated_at": datetime.now(timezone.utc),
                    "updated_by": current_user["email"],
                    # Reset attempt count for retry
                    "attempt_count": 0
                }}
            )        
        else:
            # Create new call document
            call_doc = {
                "_id": str(bson.ObjectId()),
                "candidate_id": str(candidate["_id"]),
                "job_id": str(project["job_id"]),
                "project_id": str(project["_id"]),
                "campaign_id": campaign_id,
                "status": "scheduled",
                "created_by": current_user["email"],
                "scheduled_at": datetime.now(timezone.utc),
                "created_at": datetime.now(timezone.utc),
                "phone_number": candidate["phone_number"],
                "candidate_name": candidate["name"],
                "attempt_count": 0
            }
            print("call_doc123333",call_doc)
            db.call_logs.insert_one(call_doc)
        print("existing_call",existing_call)
        call_docs_created += 1

    # Update the project status
    db["projects"].update_one(
        {"_id": ObjectId(project_id)},
        {"$set": {
            "status": STATUS_IN_PROGRESS,
            "campaign_id": campaign_id,
            "updated_at": datetime.now(timezone.utc),
            "total_candidates": call_docs_created,
            "campaign_initiated_by": current_user["email"]
        }}
    )

    # Start the campaign using Celery
    try:
        task = start_campaign.delay(project_id)

        # Store the campaign task ID
        db["projects"].update_one(
            {"_id": ObjectId(project_id)},
            {"$set": {
                "campaign_task_id": task.id,
                "campaign_task_started_at": datetime.now(timezone.utc)
            }}
        )

        logger.info(f"[CAMPAIGN] Started campaign for project {project_id} with task {task.id}")

        return {
            "message": f"Campaign launched. {call_docs_created} candidates will be contacted one at a time.",
            "job_id": str(project["job_id"]),
            "project_status": STATUS_IN_PROGRESS,
            "campaign_id": campaign_id,
            "task_id": task.id,
            "total_calls": call_docs_created
        }

    except Exception as e:
        logger.error(f"[CAMPAIGN] Failed to start campaign: {str(e)}")
        # Revert project status
        db["projects"].update_one(
            {"_id": ObjectId(project_id)},
            {"$set": {"status": "ready"}}
        )
        raise HTTPException(status_code=500, detail=f"Failed to start campaign: {str(e)}")


# @router.post("/{project_id}/retry-campaign")
# def retry_campaign(
#         project_id: str,
#         current_user: dict = Depends(get_current_user)
# ):
#     """
#     Retry failed calls in a campaign using Celery
#     """
#     db = get_db()
#
#     project = db["projects"].find_one({"_id": ObjectId(project_id)})
#     if not project:
#         raise HTTPException(status_code=404, detail="Project not found")
#
#     # Find calls that can be retried (failed calls with less than max attempts)
#     retry_calls = list(db.call_logs.find({
#         "project_id": str(project_id),
#         "status": "failed",
#         "$or": [
#             {"attempt_count": {"$lt": 2}},  # Less than 2 attempts
#             {"final_attempt": {"$ne": True}}  # Not marked as final attempt
#         ]
#     }))
#
#     if not retry_calls:
#         return {
#             "message": "No calls to retry at this time.",
#             "project_id": str(project_id)
#         }
#
#     # Reset status of retryable calls
#     retry_call_ids = [call["_id"] for call in retry_calls]
#     db.call_logs.update_many(
#         {"_id": {"$in": retry_call_ids}},
#         {"$set": {
#             "status": "scheduled",
#             "retry_initiated_at": datetime.now(timezone.utc),
#             "retry_initiated_by": current_user["email"]
#         }}
#     )
#
#     # Start retry campaign
#     try:
#         task = start_campaign.delay(project_id)
#
#         db["projects"].update_one(
#             {"_id": ObjectId(project_id)},
#             {"$set": {
#                 "retry_task_id": task.id,
#                 "retry_started_at": datetime.now(timezone.utc)
#             }}
#         )
#
#         logger.info(f"[CAMPAIGN] Started retry for project {project_id} with {len(retry_calls)} calls")
#
#         return {
#             "message": f"Retrying {len(retry_calls)} failed calls.",
#             "project_id": str(project_id),
#             "task_id": task.id,
#             "retry_count": len(retry_calls)
#         }
#
#     except Exception as e:
#         logger.error(f"[CAMPAIGN] Failed to retry campaign: {str(e)}")
#         raise HTTPException(status_code=500, detail=f"Failed to retry campaign: {str(e)}")


@router.get("/{project_id}/campaign-status")
def get_campaign_status(
        project_id: str,
        current_user: dict = Depends(get_current_user)
):
    """
    Get detailed campaign status including Celery task information
    """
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

    # Get active call info
    active_call = None
    if in_progress_calls > 0:
        call_doc = db.call_logs.find_one({
            "project_id": str(project_id),
            "status": {"$in": ["in_progress", "initiated", "ringing"]}
        })
        if call_doc:
            # Calculate duration if call is in progress
            duration = 0
            if call_doc.get("started_at"):
                started_at = call_doc["started_at"]
                if started_at.tzinfo is None:
                    started_at = started_at.replace(tzinfo=timezone.utc)
                current_time = datetime.now(timezone.utc)
                duration = int((current_time - started_at).total_seconds())

            active_call = {
                "call_id": str(call_doc["_id"]),
                "candidate_name": call_doc.get("candidate_name", "Unknown"),
                "phone_number": call_doc.get("phone_number"),
                "status": call_doc.get("status", "unknown"),
                "duration": duration,
                "attempt_count": call_doc.get("attempt_count", 1),
                "started_at": call_doc.get("started_at"),
                "celery_task_id": call_doc.get("celery_task_id")
            }

    # Get Celery task information
    celery_info = {}
    if project.get("campaign_task_id"):
        celery_info["campaign_task_id"] = project["campaign_task_id"]
        celery_info["campaign_task_started_at"] = project.get("campaign_task_started_at")

    if project.get("retry_task_id"):
        celery_info["retry_task_id"] = project["retry_task_id"]
        celery_info["retry_started_at"] = project.get("retry_started_at")

    # Calculate success rate
    success_rate = 0
    if total_calls > 0:
        success_rate = round((completed_calls / total_calls) * 100, 2)

    return {
        "project_id": str(project_id),
        "project_status": project.get("status", "unknown"),
        "campaign_id": project.get("campaign_id"),
        "campaign_statistics": {
            "total_calls": total_calls,
            "completed_calls": completed_calls,
            "failed_calls": failed_calls,
            "queued_calls": queued_calls,
            "in_progress_calls": in_progress_calls,
            "success_rate": success_rate,
            "active_call": active_call
        },
        "celery_info": celery_info,
        "timestamps": {
            "campaign_started_at": project.get("campaign_started_at"),
            "completed_at": project.get("completed_at"),
            "updated_at": project.get("updated_at")
        }
    }


@router.post("/{project_id}/check-completion")
def check_completion(
        project_id: str,
        current_user: dict = Depends(get_current_user)
):
    """
    Manually trigger campaign completion check
    """
    try:
        task = check_campaign_completion.delay(project_id)

        db = get_db()
        db["projects"].update_one(
            {"_id": ObjectId(project_id)},
            {"$set": {
                "completion_check_task_id": task.id,
                "completion_check_initiated_at": datetime.now(timezone.utc),
                "completion_check_initiated_by": current_user["email"]
            }}
        )

        return {
            "message": "Campaign completion check initiated",
            "task_id": task.id,
            "project_id": project_id
        }

    except Exception as e:
        logger.error(f"[CAMPAIGN] Failed to check completion: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to check completion: {str(e)}")


@router.get("/{project_id}/celery-status")
def get_celery_status_for_project(
        project_id: str,
        current_user: dict = Depends(get_current_user)
):
    """
    Get Celery task status for this specific project
    """
    from app.tasks.call_tasks import get_celery_status

    try:
        # Get general Celery status
        celery_status = get_celery_status()

        # Get project-specific task IDs
        db = get_db()
        project = db["projects"].find_one({"_id": ObjectId(project_id)})

        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        # Extract relevant task IDs for this project
        project_tasks = {}
        if project.get("campaign_task_id"):
            project_tasks["campaign_task_id"] = project["campaign_task_id"]
        if project.get("retry_task_id"):
            project_tasks["retry_task_id"] = project["retry_task_id"]
        if project.get("completion_check_task_id"):
            project_tasks["completion_check_task_id"] = project["completion_check_task_id"]

        return {
            "project_id": project_id,
            "project_tasks": project_tasks,
            "celery_status": celery_status,
            "worker_online": bool(celery_status.get("worker_stats")),
            "total_active_tasks": celery_status.get("total_active", 0),
            "total_scheduled_tasks": celery_status.get("total_scheduled", 0)
        }

    except Exception as e:
        logger.error(f"[CAMPAIGN] Failed to get Celery status: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get Celery status: {str(e)}")