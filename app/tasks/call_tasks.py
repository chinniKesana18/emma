# Complete Fixed call_tasks.py

# File: app/tasks/call_tasks.py

from celery import Celery
from app.services.call_handler import trigger_call
from app.db.client import get_db
from app.core.logger import logger
from datetime import datetime, timezone, timedelta
from bson import ObjectId
import os
import time

# Create Celery app with proper Redis URL handling
REDIS_HOST = os.getenv('REDIS_HOST', 'localhost')
REDIS_PORT = os.getenv('REDIS_PORT', '6379')
REDIS_DB = os.getenv('REDIS_DB', '0')
REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')

celery_app = Celery('call_tasks')
celery_app.conf.update(
    broker_url=REDIS_URL,
    result_backend=REDIS_URL,

    # CRITICAL: ONLY ONE CALL AT A TIME
    worker_concurrency=1,
    worker_prefetch_multiplier=1,
    task_acks_late=True,

    # Task routing for potential prioritization
    task_routes={
        'app.tasks.call_tasks.make_call': {'queue': 'calls'},
        'app.tasks.call_tasks.schedule_callback': {'queue': 'callbacks'},
    },

    # Timezone settings
    timezone='UTC',
    enable_utc=True,

    # Task result expiration
    result_expires=3600,

    # Task execution settings
    task_reject_on_worker_lost=True,
    task_ignore_result=False,
)

@celery_app.task
def process_next_candidate_call(completed_candidate_id, project_id):
    # Get next candidate in campaign (excluding completed one)
    logger.info(f"Processing next call in campaign {project_id}")
    db = get_db()
    next_call = db.call_logs.find_one({
        'project_id': project_id,
        'candidate_id': {'$ne': completed_candidate_id},
        'status': {'$in': ['scheduled', 'queued']}
    }, sort=[('created_at', 1)])
    
    if next_call:
        logger.info(f"Found next call candidate: {next_call.get('candidate_id')}")
        # Add a small delay between calls
        time.sleep(30)  # 30 seconds delay
        make_call.delay(next_call)
    else:
        # If no more calls are pending, trigger completion
        logger.info(f"No more calls in campaign {project_id}")
        if project_id:
            check_campaign_completion.delay(project_id)
            
@celery_app.task(bind=True, max_retries=2)
def make_call(self, call_doc):
    try:
        print("candidate_id in clery234",call_doc)
        # Handle both string IDs and ObjectId instances
        call_id = call_doc.get('_id')
        print("call_id567777",call_id)
        if isinstance(call_id, str):
            call_id = ObjectId(call_id)

        candidate_name = call_doc.get('candidate_name', 'Unknown')
        phone_number = call_doc.get('phone_number')
        candidate_id=call_doc.get('candidate_id')
        print("candidate_id in clery",candidate_id,candidate_name,phone_number)
        if not phone_number:
            raise ValueError(f"No phone number found for call {call_id}")

        logger.info(f"[CELERY] Starting call {call_id} for {candidate_name} at {phone_number} (INITIATED STATUS)")

        # Update call status
        db = get_db()
        db.call_logs.update_one(
            {"candidate_id": candidate_id},
            {"$set": {
                "status": "Initiated",
                "started_at": datetime.now(timezone.utc),
                "attempt_count": self.request.retries + 1,
                "celery_task_id": self.request.id,
                "last_attempted_at": datetime.now(timezone.utc)
            }}
        )

        # Create a copy with ObjectId for trigger_call
        call_doc_copy = call_doc.copy()
        call_doc_copy['_id'] = call_id

        # Make the call using your existing function
        success = trigger_call(call_doc_copy)

        if success:
            logger.info(f"[CELERY] Call {call_id} initiated successfully")
            return {"status": "initiated", "call_id": str(call_id)}
        else:
            # Trigger retry
            if self.request.retries < self.max_retries:
                logger.warning(f"[CELERY] Call {call_id} failed, will retry in 5 minutes")
                # Update status for retry
                db.call_logs.update_one(
                    {"_id": call_id},
                    {"$set": {
                        "status": "queued",
                        "retry_after": datetime.now(timezone.utc) + timedelta(minutes=5)
                    }}
                )
                raise self.retry(countdown=300)  # Retry in 5 minutes
            else:
                raise Exception("Call initiation failed")

    except Exception as e:
        logger.error(f"[CELERY] Call {call_id} failed: {str(e)}")

        # After max retries, mark as permanently failed
        if self.request.retries >= self.max_retries:
            db = get_db()
            db.call_logs.update_one(
                {"_id": call_id},
                {"$set": {
                    "status": "failed",
                    "failed_at": datetime.now(timezone.utc),
                    "failure_reason": str(e),
                    "final_attempt": True,
                    "attempt_count": self.max_retries + 1
                }}
            )
            logger.error(f"[CELERY] Call {call_id} permanently failed after {self.max_retries} attempts")

        raise


@celery_app.task
def start_campaign(project_id):
    """
    Start a campaign by queuing only the first call
    Subsequent calls will be triggered by webhook upon completion
    """
    try:
        db = get_db()

        # Ensure project_id is ObjectId
        if isinstance(project_id, str):
            project_object_id = ObjectId(project_id)
        else:
            project_object_id = project_id
            project_id = str(project_id)

        # Get campaign_id from project
        project = db.projects.find_one({"_id": project_object_id})
        if not project:
            logger.error(f"Project {project_id} not found")
            return {"status": "error", "message": "Project not found"}
            
        campaign_id = project.get("campaign_id")
        if not campaign_id:
            logger.error(f"No campaign_id found for project {project_id}")
            return {"status": "error", "message": "No campaign_id found"}

        # Get only the FIRST call that's scheduled/queued
        first_call = db.call_logs.find_one({
            "project_id": project_id,
            "campaign_id": campaign_id,
            "status": {"$in": ["scheduled", "queued"]},
            "$or": [
                {"attempt_count": {"$exists": False}},
                {"attempt_count": {"$lt": 1}}
            ]
        }, sort=[("created_at", 1)])

        if not first_call:
            logger.warning(f"[CELERY] No calls found for campaign {campaign_id}")
            return {"status": "no_calls", "calls_queued": 0}

        # Update status to queued (only for this first call)
        db.call_logs.update_one(
            {"_id": first_call["_id"]},
            {"$set": {
                "status": "queued",
                "attempt_count": 0,
                "campaign_started_at": datetime.now(timezone.utc)
            }}
        )

        # Submit only this first task
        task = make_call.delay(first_call)
        logger.info(f"[CELERY] Queued initial call {first_call['_id']} with task {task.id}")
        # logger.info(f"[CELERY] Started initial call {first_call['_id']} synchronously with result:")


        # Update project status
        db.projects.update_one(
            {"_id": project_object_id},
            {"$set": {
                "status": "in_progress",
                "campaign_started_at": datetime.now(timezone.utc),
                "total_calls_queued": db.call_logs.count_documents({
                    "project_id": project_id,
                    "status": {"$in": ["scheduled", "queued"]}
                }),
                "celery_task_ids": [task.id]  # Only store first task ID
            }}
        )

        logger.info(f"[CELERY] Campaign {campaign_id} started successfully")
        return {
            "status": "success",
            "calls_queued": 1,  # Only queued the first call
            "task_id": task.id,
            "campaign_id": campaign_id
        }

    except Exception as e:
        logger.error(f"[CELERY] Failed to start campaign {project_id}: {str(e)}")

        # Update project status to failed
        try:
            db = get_db()
            db.projects.update_one(
                {"_id": ObjectId(project_id) if isinstance(project_id, str) else project_id},
                {"$set": {
                    "status": "failed",
                    "failed_at": datetime.now(timezone.utc),
                    "failure_reason": str(e)
                }}
            )
        except Exception as db_error:
            logger.error(f"[CELERY] Failed to update project status: {str(db_error)}")

        raise

# @celery_app.task
# def check_campaign_completion(project_id):
#     """
#     Check if a campaign is complete and update project status accordingly
#     """
#     try:
#         db = get_db()

#         # Ensure ObjectId format
#         if not isinstance(project_id, ObjectId):
#             project_obj_id = ObjectId(project_id)
#         else:
#             project_obj_id = project_id
#             project_id = str(project_id)

#         # --- Call logs status counts ---
#         pipeline = [
#             {"$match": {"project_id": project_id}},
#             {"$group": {
#                 "_id": "$status",
#                 "count": {"$sum": 1}
#             }}
#         ]
#         status_counts = {result["_id"]: result["count"] for result in db.call_logs.aggregate(pipeline)}

#         total_calls = sum(status_counts.values())
#         completed_calls = status_counts.get("completed", 0)
#         failed_calls = status_counts.get("failed", 0)
#         pending_calls = (
#             status_counts.get("queued", 0) +
#             status_counts.get("in_progress", 0) +
#             status_counts.get("initiated", 0) +
#             status_counts.get("ringing", 0) +
#             status_counts.get("scheduled", 0)
#         )

#         logger.info(f"[CELERY] Campaign {project_id} status - "
#                     f"Total: {total_calls}, Completed: {completed_calls}, "
#                     f"Failed: {failed_calls}, Pending: {pending_calls}")

#         # --- Check candidate pre-screening pending ---
#         pre_screening_pending_exists = db.candidates.find_one({
#             "project_id": project_obj_id,
#             "candidate_status": "Pre-screening pending"
#         }) is not None

#         # --- Decide status ---
#         if pre_screening_pending_exists:
#             logger.info(f"[CELERY] Campaign {project_id} has candidates in 'Pre-screening pending'.")
#             project_status = "in_progress"
#         elif pending_calls == 0 and total_calls > 0:
#             project_status = "completed"
#         else:
#             project_status = "in_progress"

#         # --- Update project in DB ---
#         db.projects.update_one(
#             {"_id": project_obj_id},
#             {"$set": {
#                 "status": project_status,
#                 "completed_at": datetime.now(timezone.utc) if project_status == "completed" else None,
#                 "final_stats": {
#                     "total_calls": total_calls,
#                     "completed_calls": completed_calls,
#                     "failed_calls": failed_calls,
#                     "success_rate": round((completed_calls / total_calls) * 100, 2) if total_calls > 0 else 0
#                 }
#             }}
#         )

#         logger.info(f"[CELERY] Campaign {project_id} marked as {project_status.upper()}!")
#         return {"status": project_status, "stats": status_counts}

#     except Exception as e:
#         logger.error(f"[CELERY] Error checking campaign completion {project_id}: {str(e)}")
#         raise


@celery_app.task
def check_campaign_completion(project_id):
    """
    Check if a campaign is complete and update project status accordingly.
    Rules:
      - Completed only if:
          a) all candidates for the project are 'Pre-Screening Completed'
          b) AND there are no pending call logs
      - Otherwise in_progress
    """
    try:
        db = get_db()

        # Ensure ObjectId format for candidates/projects collections
        if not isinstance(project_id, ObjectId):
            project_obj_id = ObjectId(project_id)
        else:
            project_obj_id = project_id
            project_id = str(project_id)  # keep string for call_logs schema

        # --- Call logs aggregation ---
        pipeline = [
            {"$match": {"project_id": project_id}},   # project_id stored as string in call_logs
            {"$group": {"_id": "$status", "count": {"$sum": 1}}}
        ]
        status_counts = {r["_id"]: r["count"] for r in db.call_logs.aggregate(pipeline)}

        total_calls = sum(status_counts.values())
        completed_calls = status_counts.get("completed", 0)
        failed_calls = status_counts.get("failed", 0)
        pending_calls = (
            status_counts.get("queued", 0) +
            status_counts.get("in_progress", 0) +
            status_counts.get("initiated", 0) +
            status_counts.get("ringing", 0) +
            status_counts.get("scheduled", 0)
        )

        logger.info(f"[CELERY] Campaign {project_id} call logs - "
                    f"Total: {total_calls}, Completed: {completed_calls}, "
                    f"Failed: {failed_calls}, Pending: {pending_calls}")

        # --- Candidate aggregation ---
        cand_pipeline = [
            {"$match": {"project_id": project_obj_id}},  # here project_id is ObjectId in candidates collection
            {"$group": {"_id": "$candidate_status", "count": {"$sum": 1}}}
        ]
        cand_counts = {r["_id"]: r["count"] for r in db.candidates.aggregate(cand_pipeline)}

        total_candidates = sum(cand_counts.values())
        completed_candidates = cand_counts.get("Pre-Screening Completed", 0)

        # A project is "all completed" only when every candidate is in "Pre-Screening Completed"
        all_candidates_completed = (total_candidates > 0 and completed_candidates == total_candidates)

        # Calls are "done" if none are in a pending state
        calls_done = (pending_calls == 0)

        # --- Decide project status ---
        if all_candidates_completed and calls_done:
            project_status = "completed"
        else:
            project_status = "in_progress"

        # --- Update project document ---
        db.projects.update_one(
            {"_id": project_obj_id},
            {"$set": {
                "status": project_status,
                "completed_at": datetime.now(timezone.utc) if project_status == "completed" else None,
                "final_stats": {
                    # Call stats
                    "total_calls": total_calls,
                    "completed_calls": completed_calls,
                    "failed_calls": failed_calls,
                    "success_rate": round((completed_calls / total_calls) * 100, 2) if total_calls > 0 else 0,
                    # Candidate stats
                    "total_candidates": total_candidates,
                    "completed_candidates": completed_candidates,
                    "candidate_status_counts": cand_counts,
                    # Transparency flags
                    "all_candidates_completed": all_candidates_completed,
                    "calls_done": calls_done
                }
            }}
        )

        logger.info(f"[CELERY] Campaign {project_id} marked as {project_status.upper()}!")
        return {
            "status": project_status,
            "call_log_stats": status_counts,
            "candidate_stats": cand_counts
        }

    except Exception as e:
        logger.error(f"[CELERY] Error checking campaign completion {project_id}: {str(e)}")
        raise



# Optional: Clean up old completed tasks
@celery_app.task
def cleanup_old_tasks(days_old=7):
    """Clean up old Celery task results"""
    try:
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_old)

        # This is a placeholder - implement based on your result backend
        logger.info(f"[CELERY] Cleaning up tasks older than {days_old} days")
        return {"status": "success", "cutoff_date": cutoff_date.isoformat()}
    except Exception as e:
        logger.error(f"[CELERY] Error cleaning up old tasks: {str(e)}")
        raise

# @celery_app.task(bind=True)
# def schedule_callback(self, call_doc, callback_time_iso):
#     """
#     Execute a scheduled callback
#     """
#     try:
#         call_id = call_doc.get('_id')
#         if isinstance(call_id, str):
#             call_id = ObjectId(call_id)

#         candidate_name = call_doc.get('candidate_name', 'Unknown')

#         logger.info(f"[CELERY] Executing scheduled callback {call_id} for {candidate_name}")

#         # Update status
#         db = get_db()
#         db.call_logs.update_one(
#             {"_id": call_id},
#             {"$set": {
#                 "status": "in_progress",
#                 "callback_executed_at": datetime.now(timezone.utc),
#                 "celery_task_id": self.request.id,
#                 "is_callback": True
#             }}
#         )

#         # Create proper call doc for trigger_call
#         call_doc_copy = call_doc.copy()
#         call_doc_copy['_id'] = call_id

#         # Execute callback
#         success = trigger_call(call_doc_copy)

#         if success:
#             logger.info(f"[CELERY] Callback {call_id} completed successfully")
#             return {"status": "success", "call_id": str(call_id), "type": "callback"}
#         else:
#             logger.error(f"[CELERY] Callback {call_id} failed")
#             db.call_logs.update_one(
#                 {"_id": call_id},
#                 {"$set": {
#                     "status": "failed",
#                     "failed_at": datetime.now(timezone.utc),
#                     "failure_reason": "Callback execution failed"
#                 }}
#             )
#             raise Exception("Callback failed")

#     except Exception as e:
#         logger.error(f"[CELERY] Callback {call_id} failed: {str(e)}")
#         raise


# Monitoring and status functions
def get_celery_status():
    """Get current Celery worker and task status"""
    try:
        inspect = celery_app.control.inspect()

        active = inspect.active()
        scheduled = inspect.scheduled()
        reserved = inspect.reserved()
        stats = inspect.stats()

        return {
            "active_tasks": active,
            "scheduled_tasks": scheduled,
            "reserved_tasks": reserved,
            "worker_stats": stats,
            "total_active": sum(len(tasks) for tasks in (active or {}).values()) if active else 0,
            "total_scheduled": sum(len(tasks) for tasks in (scheduled or {}).values()) if scheduled else 0,
        }
    except Exception as e:
        logger.error(f"[CELERY] Error getting status: {str(e)}")
        return {"error": str(e)}


# Export everything
__all__ = [
    'celery_app',
    'make_call',
    'schedule_callback',
    'start_campaign',
    'check_campaign_completion',
    'cleanup_old_tasks',
    'get_celery_status'
]

# Log when module loads
logger.info("[CELERY] Call tasks module loaded successfully")