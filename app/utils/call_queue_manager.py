# Enhanced call_queue_manager.py
import asyncio
from app.db.client import get_db
from app.core.logger import logger
from datetime import datetime, timezone, timedelta
from bson import ObjectId
from app.services.call_handler import trigger_call
from typing import Optional, Dict, List
from enum import Enum


class CallStatus(Enum):
    SCHEDULED = "scheduled"
    QUEUED = "queued"
    IN_PROGRESS = "in_progress"
    INITIATED = "initiated"
    RINGING = "ringing"
    COMPLETED = "completed"
    FAILED = "failed"


class RetryPolicy:
    MAX_ATTEMPTS = 3
    RETRY_DELAYS = [timedelta(minutes=5), timedelta(minutes=30), timedelta(hours=2)]

    @classmethod
    def get_retry_delay(cls, attempt_count: int) -> Optional[timedelta]:
        """Get delay for next retry based on attempt count"""
        if attempt_count >= cls.MAX_ATTEMPTS:
            return None
        return cls.RETRY_DELAYS[attempt_count - 1]


class CallQueueManager:
    """
    Enhanced call queue manager with improved retry logic and monitoring
    """

    # Class-level lock to ensure thread safety
   # _processing_lock = asyncio.Lock() if asyncio else None

    @staticmethod
    def enqueue_calls(project_id: str, campaign_id: Optional[str] = None) -> int:
        """Add all candidates for a project to the call queue"""
        db = get_db()

        # Get all calls that are in "scheduled" state and not yet attempted
        calls = list(db.call_logs.find({
            "project_id": project_id,
            "status": CallStatus.SCHEDULED.value,
            "$or": [
                {"attempt_count": {"$exists": False}},
                {"attempt_count": 0}
            ]
        }).sort("created_at", 1))

        if not calls:
            logger.info(f"No new calls to enqueue for project {project_id}")
            return 0

        # Batch update all calls to queued status
        call_ids = [call["_id"] for call in calls]
        update_result = db.call_logs.update_many(
            {"_id": {"$in": call_ids}},
            {"$set": {
                "attempt_count": 0,
                "campaign_id": campaign_id,
                "status": CallStatus.QUEUED.value,
                "queued_at": datetime.now(timezone.utc)
            }}
        )

        logger.info(f"Enqueued {update_result.modified_count} calls for project {project_id}")
        return update_result.modified_count

    @staticmethod
    def process_next_call() -> Optional[str]:
        return CallQueueManager._process_next_call_sync()
        # """Process the next call in the queue if no call is active"""
        # if CallQueueManager._processing_lock is None:
        #     return CallQueueManager._process_next_call_sync()

        # async with CallQueueManager._processing_lock:
        #     return CallQueueManager._process_next_call_sync()


    @staticmethod
    def _process_next_call_sync() -> Optional[str]:
        """Synchronous version of process_next_call"""
        db = get_db()

        # Check if there's any active call
        active_call = db.call_logs.find_one({
            "status": {"$in": [
                CallStatus.IN_PROGRESS.value,
                CallStatus.INITIATED.value,
                CallStatus.RINGING.value
            ]}
        })

        if active_call:
            logger.info(f"Call {active_call['_id']} is still active. Status: {active_call['status']}")
            return None

        # Get the next call from the queue, prioritizing:
        # 1. Calls with fewer attempts
        # 2. Calls that have waited enough for retry
        # 3. Older calls first
        next_call = db.call_logs.find_one({
            "status": CallStatus.QUEUED.value,
            "$or": [
                {"retry_after": {"$exists": False}},
                {"retry_after": {"$lte": datetime.now(timezone.utc)}}
            ]
        }, sort=[
            ("attempt_count", 1),
            ("created_at", 1)
        ])

        if not next_call:
            logger.info("No calls in queue ready for processing.")
            return None

        # Update status to in_progress
        attempt_count = next_call.get("attempt_count", 0) + 1
        update_result = db.call_logs.update_one(
            {"_id": next_call["_id"]},
            {"$set": {
                "status": CallStatus.IN_PROGRESS.value,
                "attempt_count": attempt_count,
                "last_attempted_at": datetime.now(timezone.utc)
            },
                "$unset": {"retry_after": ""}
            }
        )

        if update_result.modified_count == 0:
            logger.warning(f"Failed to update call {next_call['_id']} to in-progress")
            return None

        # Trigger the call
        candidate_name = next_call.get('candidate_name', 'Unknown')
        logger.info(f"Processing call {next_call['_id']} for candidate {candidate_name} (attempt {attempt_count})")

        success = trigger_call(next_call)

        if not success:
            # If trigger_call failed, the call is already marked as failed
            # Schedule retry if possible
            CallQueueManager._schedule_retry(next_call["_id"], attempt_count)

        return str(next_call["_id"])

    @staticmethod
    def _schedule_retry(call_id: str, attempt_count: int):
        """Schedule a retry for a failed call if attempts haven't been exhausted"""
        retry_delay = RetryPolicy.get_retry_delay(attempt_count)

        if retry_delay is None:
            logger.info(f"Call {call_id} exceeded maximum retry attempts")
            return

        db = get_db()
        db.call_logs.update_one(
            {"_id": call_id},
            {"$set": {
                "status": CallStatus.QUEUED.value,
                "retry_after": datetime.now(timezone.utc) + retry_delay
            }}
        )

        logger.info(f"Call {call_id} scheduled for retry in {retry_delay}")

    @staticmethod
    def handle_completed_call(call_sid: str, call_status: str) -> bool:
        """Handle when a call completes"""
        db = get_db()

        # Find the call by SID
        call = db.call_logs.find_one({"call_sid": call_sid})
        if not call:
            logger.error(f"Could not find call with SID {call_sid}")
            return False

        call_id = call["_id"]
        attempt_count = call.get("attempt_count", 1)

        # Update the call status based on Twilio status
        if call_status == "completed":
            db.call_logs.update_one(
                {"_id": call_id},
                {"$set": {
                    "status": CallStatus.COMPLETED.value,
                    "completed_at": datetime.now(timezone.utc)
                }}
            )
            logger.info(f"Call {call_id} completed successfully")

        elif call_status in ["busy", "no-answer", "failed", "canceled"]:
            # Check if we should retry
            retry_delay = RetryPolicy.get_retry_delay(attempt_count)

            if retry_delay:
                db.call_logs.update_one(
                    {"_id": call_id},
                    {"$set": {
                        "status": CallStatus.QUEUED.value,
                        "retry_after": datetime.now(timezone.utc) + retry_delay
                    }}
                )
                logger.info(f"Call {call_id} failed (status: {call_status}), will retry in {retry_delay}")
            else:
                db.call_logs.update_one(
                    {"_id": call_id},
                    {"$set": {
                        "status": CallStatus.FAILED.value,
                        "failed_at": datetime.now(timezone.utc),
                        "failure_reason": f"Twilio status: {call_status}"
                    }}
                )
                logger.info(f"Call {call_id} failed permanently after {attempt_count} attempts")

        # Trigger the next call
        return CallQueueManager._process_next_call_sync()

    @staticmethod
    def check_campaign_completion(project_id: str) -> bool:
        """Check if all calls in the campaign are completed or failed"""
        db = get_db()

        # Get statistics about calls for this project
        pipeline = [
            {"$match": {"project_id": project_id}},
            {"$group": {
                "_id": None,
                "total": {"$sum": 1},
                "completed": {"$sum": {"$cond": [{"$eq": ["$status", CallStatus.COMPLETED.value]}, 1, 0]}},
                "failed": {"$sum": {"$cond": [{"$eq": ["$status", CallStatus.FAILED.value]}, 1, 0]}},
                "in_progress": {"$sum": {"$cond": [{"$in": ["$status", [
                    CallStatus.QUEUED.value,
                    CallStatus.IN_PROGRESS.value,
                    CallStatus.INITIATED.value,
                    CallStatus.RINGING.value
                ]]}, 1, 0]}}
            }}
        ]

        result = list(db.call_logs.aggregate(pipeline))

        if not result:
            logger.warning(f"No calls found for project {project_id}")
            return False

        stats = result[0]
        total = stats["total"]
        completed = stats["completed"]
        failed = stats["failed"]
        in_progress = stats["in_progress"]

        logger.info(
            f"Project {project_id} stats - Total: {total}, Completed: {completed}, Failed: {failed}, In progress: {in_progress}")

        # Campaign is complete if no calls are in progress and all are either completed or failed
        if in_progress == 0 and (completed + failed) == total and total > 0:
            # Update project status to completed
            db.projects.update_one(
                {"_id": ObjectId(project_id)},
                {"$set": {
                    "status": "completed",
                    "completed_at": datetime.now(timezone.utc),
                    "final_stats": {
                        "total_calls": total,
                        "completed_calls": completed,
                        "failed_calls": failed
                    }
                }}
            )
            logger.info(
                f"Campaign for project {project_id} completed. Stats: {completed} completed, {failed} failed out of {total} total")
            return True

        return False

    @staticmethod
    def get_queue_status(project_id: Optional[str] = None) -> Dict:
        """Get current status of the call queue"""
        db = get_db()

        match_filter = {"project_id": project_id} if project_id else {}

        # Count calls by status
        pipeline = [
            {"$match": match_filter},
            {"$group": {
                "_id": "$status",
                "count": {"$sum": 1}
            }}
        ]

        status_counts = {result["_id"]: result["count"] for result in db.call_logs.aggregate(pipeline)}

        # Get currently active call
        active_call = db.call_logs.find_one({
            "status": {"$in": [
                CallStatus.IN_PROGRESS.value,
                CallStatus.INITIATED.value,
                CallStatus.RINGING.value
            ]},
            **match_filter
        })

        return {
            "status_counts": status_counts,
            "active_call": {
                "call_id": str(active_call["_id"]),
                "candidate_name": active_call.get("candidate_name", "Unknown"),
                "status": active_call["status"],
                "attempt_count": active_call.get("attempt_count", 1)
            } if active_call else None,
            "total_queued": status_counts.get(CallStatus.QUEUED.value, 0),
            "calls_waiting_retry": db.call_logs.count_documents({
                "status": CallStatus.QUEUED.value,
                "retry_after": {"$exists": True, "$gt": datetime.now(timezone.utc)},
                **match_filter
            })
        }