# Complete Fixed call_tasks.py

# File: app/tasks/call_tasks.py

from celery import Celery
from app.services.call_handler import trigger_call
from app.db.client import get_db
from app.core.logger import logger
from datetime import datetime, timezone, timedelta
from bson import ObjectId
import os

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

##Multiple call at a time
# @celery_app.task(bind=True, max_retries=2)
# def make_call(self, call_doc):
#
#     try:
#         # Handle both string IDs and ObjectId instances
#         call_id = call_doc.get('_id')
#         if isinstance(call_id, str):
#             call_id = ObjectId(call_id)
#
#         candidate_name = call_doc.get('candidate_name', 'Unknown')
#         phone_number = call_doc.get('phone_number')
#
#         if not phone_number:
#             raise ValueError(f"No phone number found for call {call_id}")
#
#         logger.info(f"[CELERY] Starting call {call_id} for {candidate_name} at {phone_number}")
#
#         # Update call status
#         db = get_db()
#         db.call_logs.update_one(
#             {"_id": call_id},
#             {"$set": {
#                 "status": "in_progress",
#                 "started_at": datetime.now(timezone.utc),
#                 "attempt_count": self.request.retries + 1,
#                 "celery_task_id": self.request.id,
#                 "last_attempted_at": datetime.now(timezone.utc)
#             }}
#         )
#
#         # Create a copy with ObjectId for trigger_call
#         call_doc_copy = call_doc.copy()
#         call_doc_copy['_id'] = call_id
#
#         # Make the call using your existing function
#         success = trigger_call(call_doc_copy)
#
#         if success:
#             logger.info(f"[CELERY] Call {call_id} initiated successfully")
#             return {"status": "initiated", "call_id": str(call_id)}
#         else:
#             # Trigger retry
#             if self.request.retries < self.max_retries:
#                 logger.warning(f"[CELERY] Call {call_id} failed, will retry in 5 minutes")
#                 # Update status for retry
#                 db.call_logs.update_one(
#                     {"_id": call_id},
#                     {"$set": {
#                         "status": "queued",
#                         "retry_after": datetime.now(timezone.utc) + timedelta(minutes=5)
#                     }}
#                 )
#                 raise self.retry(countdown=300)  # Retry in 5 minutes
#             else:
#                 raise Exception("Call initiation failed")
#
#     except Exception as e:
#         logger.error(f"[CELERY] Call {call_id} failed: {str(e)}")
#
#         # After max retries, mark as permanently failed
#         if self.request.retries >= self.max_retries:
#             db = get_db()
#             db.call_logs.update_one(
#                 {"_id": call_id},
#                 {"$set": {
#                     "status": "failed",
#                     "failed_at": datetime.now(timezone.utc),
#                     "failure_reason": str(e),
#                     "final_attempt": True,
#                     "attempt_count": self.max_retries + 1
#                 }}
#             )
#             logger.error(f"[CELERY] Call {call_id} permanently failed after {self.max_retries} attempts")
#
#         raise


# Fixed make_call Function for True Sequential Calling

# More Robust Sequential Check for make_call

@celery_app.task(bind=True, max_retries=2)
def make_call(self, call_doc):
    """
    Make a single call using global flag approach
    """
    try:
        call_id = call_doc.get('_id')
        if isinstance(call_id, str):
            call_id = ObjectId(call_id)

        candidate_name = call_doc.get('candidate_name', 'Unknown')
        phone_number = call_doc.get('phone_number')

        if not phone_number:
            raise ValueError(f"No phone number found for call {call_id}")

        db = get_db()

        # *** GLOBAL FLAG APPROACH ***
        # Try to acquire the "call_in_progress" flag
        try:
            result = db.system_flags.update_one(
                {"flag_name": "call_in_progress", "value": False},
                {
                    "$set": {
                        "value": True,
                        "call_id": str(call_id),
                        "started_at": datetime.now(timezone.utc),
                        "task_id": self.request.id
                    }
                },
                upsert=True
            )

            if result.matched_count == 0:
                # Flag already set by another task
                current_flag = db.system_flags.find_one({"flag_name": "call_in_progress"})
                logger.info(
                    f"[CELERY] Call {call_id} waiting - another call in progress: {current_flag.get('call_id')}")
                raise self.retry(countdown=10)

        except Exception as flag_error:
            logger.error(f"[CELERY] Flag acquisition failed: {flag_error}")
            raise self.retry(countdown=5)
        # *** END FLAG APPROACH ***

        # We have the lock, proceed with the call
        logger.info(f"[CELERY] Starting call {call_id} for {candidate_name} (acquired lock)")

        # Update call status
        db.call_logs.update_one(
            {"_id": call_id},
            {"$set": {
                "status": "in_progress",
                "started_at": datetime.now(timezone.utc),
                "attempt_count": self.request.retries + 1,
                "celery_task_id": self.request.id,
                "last_attempted_at": datetime.now(timezone.utc)
            }}
        )

        # Create copy for trigger_call
        call_doc_copy = call_doc.copy()
        call_doc_copy['_id'] = call_id

        try:
            # Make the actual call
            success = trigger_call(call_doc_copy)

            if success:
                logger.info(f"[CELERY] Call {call_id} initiated successfully")
                return {"status": "initiated", "call_id": str(call_id)}
            else:
                logger.warning(f"[CELERY] Call {call_id} initiation failed")
                if self.request.retries < self.max_retries:
                    # Release the flag before retrying
                    db.system_flags.update_one(
                        {"flag_name": "call_in_progress"},
                        {"$set": {"value": False}}
                    )
                    db.call_logs.update_one(
                        {"_id": call_id},
                        {"$set": {"status": "queued"}}
                    )
                    raise self.retry(countdown=300)
                else:
                    db.call_logs.update_one(
                        {"_id": call_id},
                        {"$set": {"status": "failed", "failure_reason": "Max retries exceeded"}}
                    )
                    raise Exception("Call initiation failed")

        finally:
            # Always release the flag if call fails during initiation
            if not success or "error" in str(e).lower():
                db.system_flags.update_one(
                    {"flag_name": "call_in_progress"},
                    {"$set": {"value": False}}
                )

    except Exception as e:
        logger.error(f"[CELERY] Call {call_id} failed: {str(e)}")

        # Release flag on error
        try:
            db = get_db()
            db.system_flags.update_one(
                {"flag_name": "call_in_progress"},
                {"$set": {"value": False}}
            )
        except:
            pass

        if self.request.retries >= self.max_retries:
            db.call_logs.update_one(
                {"_id": call_id},
                {"$set": {
                    "status": "failed",
                    "failed_at": datetime.now(timezone.utc),
                    "failure_reason": str(e),
                    "final_attempt": True
                }}
            )
        raise


@celery_app.task(bind=True)
def schedule_callback(self, call_doc, callback_time_iso):
    """
    Execute a scheduled callback
    """
    try:
        call_id = call_doc.get('_id')
        if isinstance(call_id, str):
            call_id = ObjectId(call_id)

        candidate_name = call_doc.get('candidate_name', 'Unknown')

        logger.info(f"[CELERY] Executing scheduled callback {call_id} for {candidate_name}")

        # Update status
        db = get_db()
        db.call_logs.update_one(
            {"_id": call_id},
            {"$set": {
                "status": "in_progress",
                "callback_executed_at": datetime.now(timezone.utc),
                "celery_task_id": self.request.id,
                "is_callback": True
            }}
        )

        # Create proper call doc for trigger_call
        call_doc_copy = call_doc.copy()
        call_doc_copy['_id'] = call_id

        # Execute callback
        success = trigger_call(call_doc_copy)

        if success:
            logger.info(f"[CELERY] Callback {call_id} completed successfully")
            return {"status": "success", "call_id": str(call_id), "type": "callback"}
        else:
            logger.error(f"[CELERY] Callback {call_id} failed")
            db.call_logs.update_one(
                {"_id": call_id},
                {"$set": {
                    "status": "failed",
                    "failed_at": datetime.now(timezone.utc),
                    "failure_reason": "Callback execution failed"
                }}
            )
            raise Exception("Callback failed")

    except Exception as e:
        logger.error(f"[CELERY] Callback {call_id} failed: {str(e)}")
        raise


@celery_app.task
def start_campaign(project_id):
    """
    Start a campaign by queuing all calls sequentially
    """
    try:
        db = get_db()

        # Ensure project_id is ObjectId
        if isinstance(project_id, str):
            project_object_id = ObjectId(project_id)
        else:
            project_object_id = project_id
            project_id = str(project_id)

        # Get all scheduled/queued calls for this project
        calls = list(db.call_logs.find({
            "project_id": project_id,
            "status": {"$in": ["scheduled", "queued"]},
            "$or": [
                {"attempt_count": {"$exists": False}},
                {"attempt_count": {"$lt": 1}}
            ]
        }).sort("created_at", 1))

        logger.info(f"[CELERY] Starting campaign {project_id} with {len(calls)} calls")

        if not calls:
            logger.warning(f"[CELERY] No calls found for campaign {project_id}")
            return {"status": "no_calls", "calls_queued": 0}

        # Queue all calls - Celery will process them one by one!
        task_ids = []
        for call_data in calls:
            # Update status to queued
            db.call_logs.update_one(
                {"_id": call_data["_id"]},
                {"$set": {
                    "status": "queued",
                    "attempt_count": 0,
                    "campaign_started_at": datetime.now(timezone.utc)
                }}
            )

            # Submit task
            task = make_call.delay(call_data)
            task_ids.append(task.id)
            logger.info(f"[CELERY] Queued call {call_data['_id']} with task {task.id}")

        # Update project status
        db.projects.update_one(
            {"_id": project_object_id},
            {"$set": {
                "status": "in_progress",
                "campaign_started_at": datetime.now(timezone.utc),
                "total_calls_queued": len(calls),
                "celery_task_ids": task_ids
            }}
        )

        logger.info(f"[CELERY] Campaign {project_id} started successfully")
        return {"status": "success", "calls_queued": len(calls), "task_ids": task_ids}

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


@celery_app.task
def check_campaign_completion(project_id):
    """
    Check if a campaign is complete and update project status accordingly
    """
    try:
        db = get_db()

        # Ensure project_id is string for MongoDB queries
        if isinstance(project_id, ObjectId):
            project_id = str(project_id)

        # Get call status counts
        pipeline = [
            {"$match": {"project_id": project_id}},
            {"$group": {
                "_id": "$status",
                "count": {"$sum": 1}
            }}
        ]

        status_counts = {result["_id"]: result["count"] for result in db.call_logs.aggregate(pipeline)}

        total_calls = sum(status_counts.values())
        completed_calls = status_counts.get("completed", 0)
        failed_calls = status_counts.get("failed", 0)
        pending_calls = (status_counts.get("queued", 0) +
                         status_counts.get("in_progress", 0) +
                         status_counts.get("initiated", 0) +
                         status_counts.get("ringing", 0) +
                         status_counts.get("scheduled", 0))

        logger.info(f"[CELERY] Campaign {project_id} status - "
                    f"Total: {total_calls}, Completed: {completed_calls}, "
                    f"Failed: {failed_calls}, Pending: {pending_calls}")

        # Check if campaign is complete
        if pending_calls == 0 and total_calls > 0:
            # Campaign is complete!
            db.projects.update_one(
                {"_id": ObjectId(project_id)},
                {"$set": {
                    "status": "completed",
                    "completed_at": datetime.now(timezone.utc),
                    "final_stats": {
                        "total_calls": total_calls,
                        "completed_calls": completed_calls,
                        "failed_calls": failed_calls,
                        "success_rate": round((completed_calls / total_calls) * 100, 2) if total_calls > 0 else 0
                    }
                }}
            )
            logger.info(f"[CELERY] Campaign {project_id} marked as completed!")
            return {"status": "completed", "stats": status_counts}
        else:
            return {"status": "in_progress", "stats": status_counts}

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