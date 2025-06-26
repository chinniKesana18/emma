# # File: app/utils/call_queue_manager.py
#
# from app.db.client import get_db
# from app.core.logger import logger
# from datetime import datetime, timezone, timedelta
# from bson import ObjectId
# from app.services.call_handler import trigger_call
# from typing import Optional, Dict, List
# from enum import Enum
#
#
# class CallStatus(Enum):
#     SCHEDULED = "scheduled"
#     QUEUED = "queued"
#     IN_PROGRESS = "in_progress"
#     INITIATED = "initiated"
#     RINGING = "ringing"
#     COMPLETED = "completed"
#     FAILED = "failed"
#     SCHEDULED_CALLBACK = "scheduled_callback"
#     CANCELLED = "cancelled"
#
#
# class CallbackPriority:
#     URGENT = 5  # VIP candidates, rescheduled meetings
#     HIGH = 4  # Manager references, repeated requests
#     NORMAL = 3  # Standard callback requests (default)
#     LOW = 2  # Follow-up calls, optional callbacks
#     REMINDER = 1  # Gentle reminders, non-urgent
#
#
# class CallQueueManager:
#     """Enhanced call queue manager with callback support"""
#
#     @staticmethod
#     def enqueue_calls(project_id: str, campaign_id: Optional[str] = None) -> int:
#         """Add all candidates for a project to the call queue"""
#         db = get_db()
#
#         calls = list(db.call_logs.find({
#             "project_id": project_id,
#             "status": CallStatus.SCHEDULED.value,
#             "$or": [
#                 {"attempt_count": {"$exists": False}},
#                 {"attempt_count": 0}
#             ]
#         }).sort("created_at", 1))
#
#         if not calls:
#             logger.info(f"No new calls to enqueue for project {project_id}")
#             return 0
#
#         call_ids = [call["_id"] for call in calls]
#         update_result = db.call_logs.update_many(
#             {"_id": {"$in": call_ids}},
#             {"$set": {
#                 "attempt_count": 0,
#                 "campaign_id": campaign_id,
#                 "status": CallStatus.QUEUED.value,
#                 "queued_at": datetime.now(timezone.utc)
#             }}
#         )
#
#         logger.info(f"Enqueued {update_result.modified_count} calls for project {project_id}")
#         return update_result.modified_count
#
#     @staticmethod
#     def get_due_callbacks() -> List[Dict]:
#         """Get callbacks that are due, ordered by priority and request time"""
#         db = get_db()
#         current_time = datetime.now(timezone.utc)
#
#         due_callbacks = list(db.call_logs.find({
#             "status": CallStatus.SCHEDULED_CALLBACK.value,
#             "callback_time": {
#                 "$lte": current_time + timedelta(minutes=2),
#                 "$gte": current_time - timedelta(minutes=5)
#             }
#         }).sort([
#             ("priority_level", -1),
#             ("callback_time", 1),
#             ("requested_at", 1)
#         ]))
#
#         return due_callbacks
#
#     @staticmethod
#     def process_next_call() -> Optional[str]:
#         """Process the next call with callback priority"""
#         db = get_db()
#
#         # Check if there's any active call
#         active_call = db.call_logs.find_one({
#             "status": {"$in": [
#                 CallStatus.IN_PROGRESS.value,
#                 CallStatus.INITIATED.value,
#                 CallStatus.RINGING.value
#             ]}
#         })
#
#         if active_call:
#             logger.info(f"Call {active_call['_id']} is still active. Status: {active_call['status']}")
#             return None
#
#         # Priority 1: Due callbacks
#         due_callbacks = CallQueueManager.get_due_callbacks()
#         if due_callbacks:
#             next_callback = due_callbacks[0]
#             db.call_logs.update_one(
#                 {"_id": next_callback["_id"]},
#                 {"$set": {"status": CallStatus.QUEUED.value}}
#             )
#             logger.info(f"Processing callback for {next_callback.get('candidate_name', 'Unknown')}")
#             logger.info(f"Remaining callbacks due: {len(due_callbacks) - 1}")
#             return CallQueueManager._process_next_call_sync()
#
#         # Priority 2: Regular campaign calls
#         return CallQueueManager._process_next_call_sync()
#
#     @staticmethod
#     def _process_next_call_sync() -> Optional[str]:
#         """Process next queued call"""
#         db = get_db()
#
#         next_call = db.call_logs.find_one({
#             "status": CallStatus.QUEUED.value,
#             "$or": [
#                 {"retry_after": {"$exists": False}},
#                 {"retry_after": {"$lte": datetime.now(timezone.utc)}}
#             ]
#         }, sort=[
#             ("priority_level", -1),  # Higher priority first
#             ("attempt_count", 1),
#             ("created_at", 1)
#         ])
#
#         if not next_call:
#             logger.info("No calls in queue ready for processing.")
#             return None
#
#         # Update status to in_progress
#         attempt_count = next_call.get("attempt_count", 0) + 1
#         update_result = db.call_logs.update_one(
#             {"_id": next_call["_id"]},
#             {"$set": {
#                 "status": CallStatus.IN_PROGRESS.value,
#                 "attempt_count": attempt_count,
#                 "last_attempted_at": datetime.now(timezone.utc)
#             },
#                 "$unset": {"retry_after": ""}
#             }
#         )
#
#         if update_result.modified_count == 0:
#             logger.warning(f"Failed to update call {next_call['_id']} to in-progress")
#             return None
#
#         # Trigger the call
#         candidate_name = next_call.get('candidate_name', 'Unknown')
#         is_callback = next_call.get('is_callback', False)
#         call_type = "callback" if is_callback else "campaign call"
#
#         logger.info(f"Processing {call_type} {next_call['_id']} for {candidate_name} (attempt {attempt_count})")
#
#         success = trigger_call(next_call)
#
#         if not success:
#             CallQueueManager._schedule_retry(next_call["_id"], attempt_count)
#
#         return str(next_call["_id"])
#
#     @staticmethod
#     def _schedule_retry(call_id: str, attempt_count: int):
#         """Schedule a retry for a failed call"""
#         retry_delays = [timedelta(minutes=5), timedelta(minutes=30), timedelta(hours=2)]
#
#         if attempt_count >= 3:
#             logger.info(f"Call {call_id} exceeded maximum retry attempts")
#             return
#
#         retry_delay = retry_delays[attempt_count - 1]
#         db = get_db()
#         db.call_logs.update_one(
#             {"_id": call_id},
#             {"$set": {
#                 "status": CallStatus.QUEUED.value,
#                 "retry_after": datetime.now(timezone.utc) + retry_delay
#             }}
#         )
#         logger.info(f"Call {call_id} scheduled for retry in {retry_delay}")
#
#     @staticmethod
#     def schedule_callback(
#             call_id: str,
#             callback_time: datetime,
#             reason: str,
#             priority_level: int = CallbackPriority.NORMAL
#     ) -> Dict:
#         """Schedule a callback with conflict detection"""
#         db = get_db()
#
#         # Get original call info
#         original_call = db.call_logs.find_one({"_id": call_id})
#         if not original_call:
#             return {"success": False, "error": "Call not found"}
#
#         # Check for conflicts
#         existing_callbacks = db.call_logs.count_documents({
#             "status": CallStatus.SCHEDULED_CALLBACK.value,
#             "callback_time": {
#                 "$gte": callback_time - timedelta(minutes=5),
#                 "$lte": callback_time + timedelta(minutes=5)
#             }
#         })
#
#         # Mark original call as completed
#         db.call_logs.update_one(
#             {"_id": call_id},
#             {"$set": {
#                 "status": CallStatus.COMPLETED.value,
#                 "completion_reason": "Callback requested",
#                 "completed_at": datetime.now(timezone.utc)
#             }}
#         )
#
#         # Create new callback entry
#         new_callback = {
#             "_id": str(ObjectId()),
#             "candidate_id": original_call["candidate_id"],
#             "project_id": original_call["project_id"],
#             "job_id": original_call.get("job_id"),
#             "campaign_id": original_call.get("campaign_id"),
#             "status": CallStatus.SCHEDULED_CALLBACK.value,
#             "callback_time": callback_time,
#             "callback_reason": reason,
#             "is_callback": True,
#             "priority_level": priority_level,
#             "parent_call_id": call_id,
#             "requested_at": datetime.now(timezone.utc),
#             "candidate_name": original_call.get("candidate_name"),
#             "phone_number": original_call.get("phone_number"),
#             "estimated_position": existing_callbacks + 1
#         }
#
#         result = db.call_logs.insert_one(new_callback)
#
#         logger.info(f"Created callback for call {call_id} at {callback_time}")
#
#         return {
#             "success": True,
#             "callback_id": str(result.inserted_id),
#             "estimated_position": existing_callbacks + 1,
#             "conflicts": existing_callbacks
#         }
#
#     @staticmethod
#     def handle_completed_call(call_sid: str, call_status: str) -> bool:
#         """Handle when a call completes and trigger next call"""
#         db = get_db()
#
#         call = db.call_logs.find_one({"call_sid": call_sid})
#         if not call:
#             logger.error(f"Could not find call with SID {call_sid}")
#             return False
#
#         call_id = call["_id"]
#         attempt_count = call.get("attempt_count", 1)
#
#         if call_status == "completed":
#             db.call_logs.update_one(
#                 {"_id": call_id},
#                 {"$set": {
#                     "status": CallStatus.COMPLETED.value,
#                     "completed_at": datetime.now(timezone.utc)
#                 }}
#             )
#             logger.info(f"Call {call_id} completed successfully")
#
#         elif call_status in ["busy", "no-answer", "failed", "canceled"]:
#             if attempt_count < 3:
#                 retry_delay = timedelta(minutes=30)
#                 db.call_logs.update_one(
#                     {"_id": call_id},
#                     {"$set": {
#                         "status": CallStatus.QUEUED.value,
#                         "retry_after": datetime.now(timezone.utc) + retry_delay
#                     }}
#                 )
#                 logger.info(f"Call {call_id} failed, will retry in 30 minutes")
#             else:
#                 db.call_logs.update_one(
#                     {"_id": call_id},
#                     {"$set": {
#                         "status": CallStatus.FAILED.value,
#                         "failed_at": datetime.now(timezone.utc),
#                         "failure_reason": f"Twilio status: {call_status}"
#                     }}
#                 )
#                 logger.info(f"Call {call_id} failed permanently after {attempt_count} attempts")
#
#         # Trigger the next call (callbacks have priority)
#         return CallQueueManager.process_next_call()
#
#     @staticmethod
#     def check_campaign_completion(project_id: str) -> bool:
#         """Check if campaign is complete"""
#         db = get_db()
#
#         pipeline = [
#             {"$match": {"project_id": project_id}},
#             {"$group": {
#                 "_id": None,
#                 "total": {"$sum": 1},
#                 "completed": {"$sum": {"$cond": [{"$eq": ["$status", CallStatus.COMPLETED.value]}, 1, 0]}},
#                 "failed": {"$sum": {"$cond": [{"$eq": ["$status", CallStatus.FAILED.value]}, 1, 0]}},
#                 "in_progress": {"$sum": {"$cond": [{"$in": ["$status", [
#                     CallStatus.QUEUED.value,
#                     CallStatus.IN_PROGRESS.value,
#                     CallStatus.INITIATED.value,
#                     CallStatus.RINGING.value,
#                     CallStatus.SCHEDULED_CALLBACK.value
#                 ]]}, 1, 0]}}
#             }}
#         ]
#
#         result = list(db.call_logs.aggregate(pipeline))
#         if not result:
#             return False
#
#         stats = result[0]
#         total = stats["total"]
#         completed = stats["completed"]
#         failed = stats["failed"]
#         in_progress = stats["in_progress"]
#
#         logger.info(
#             f"Project {project_id} stats - Total: {total}, Completed: {completed}, Failed: {failed}, In progress: {in_progress}")
#
#         if in_progress == 0 and (completed + failed) == total and total > 0:
#             db.projects.update_one(
#                 {"_id": ObjectId(project_id)},
#                 {"$set": {
#                     "status": "completed",
#                     "completed_at": datetime.now(timezone.utc)
#                 }}
#             )
#             logger.info(f"Campaign for project {project_id} completed")
#             return True
#
#         return False