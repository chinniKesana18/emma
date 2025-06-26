# from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
# from pydantic import BaseModel, Field
# from datetime import datetime, timezone, timedelta
# from typing import Optional, List
# from app.core.security import get_current_user, require_role
# from app.db.client import get_db
# from app.utils.call_queue_manager import CallQueueManager
#
# router = APIRouter(prefix="/callbacks", tags=["Callbacks"])
#
#
# class CallbackRequest(BaseModel):
#     callback_time: datetime
#     reason: str = "Candidate requested callback"
#     priority_level: Optional[int] = Field(default=3, ge=1, le=5)
#
#
# class CallbackResponse(BaseModel):
#     call_id: str
#     callback_time: datetime
#     reason: str
#     priority_level: int
#     estimated_position: int
#     conflicts: int
#
#
# @router.post("/schedule/{call_id}")
# def schedule_callback(
#         call_id: str,
#         callback_request: CallbackRequest,
#         current_user: dict = Depends(get_current_user)
# ) -> CallbackResponse:
#     """Schedule a callback for a specific time"""
#
#     # Validate callback time is in the future
#     if callback_request.callback_time <= datetime.now(timezone.utc):
#         raise HTTPException(status_code=400, detail="Callback time must be in the future")
#
#     # Schedule the callback
#     result = CallQueueManager.schedule_callback(
#         call_id,
#         callback_request.callback_time,
#         callback_request.reason,
#         callback_request.priority_level
#     )
#
#     if not result["success"]:
#         raise HTTPException(status_code=500, detail=result.get("error", "Failed to schedule callback"))
#
#     return CallbackResponse(
#         call_id=result["callback_id"],
#         callback_time=callback_request.callback_time,
#         reason=callback_request.reason,
#         priority_level=callback_request.priority_level,
#         estimated_position=result["estimated_position"],
#         conflicts=result["conflicts"]
#     )
#
#
# @router.get("/upcoming")
# def get_upcoming_callbacks(
#         current_user: dict = Depends(get_current_user),
#         hours_ahead: int = 24
# ):
#     """Get all upcoming callbacks within specified hours"""
#     db = get_db()
#
#     end_time = datetime.now(timezone.utc) + timedelta(hours=hours_ahead)
#
#     callbacks = list(db.call_logs.find({
#         "status": "scheduled_callback",
#         "callback_time": {
#             "$gte": datetime.now(timezone.utc),
#             "$lte": end_time
#         }
#     }).sort("callback_time", 1))
#
#     return {
#         "upcoming_callbacks": [
#             {
#                 "call_id": str(callback["_id"]),
#                 "candidate_name": callback.get("candidate_name", "Unknown"),
#                 "callback_time": callback["callback_time"],
#                 "reason": callback.get("callback_reason", ""),
#                 "priority_level": callback.get("priority_level", 3),
#                 "phone_number": callback.get("phone_number")
#             }
#             for callback in callbacks
#         ],
#         "total_count": len(callbacks)
#     }
#
#
# @router.get("/conflicts")
# def get_callback_conflicts(
#         current_user: dict = Depends(get_current_user),
#         time_window_hours: int = 24
# ):
#     """Get all callback conflicts within specified time window"""
#     db = get_db()
#
#     end_time = datetime.now(timezone.utc) + timedelta(hours=time_window_hours)
#
#     callbacks = list(db.call_logs.find({
#         "status": "scheduled_callback",
#         "callback_time": {
#             "$gte": datetime.now(timezone.utc),
#             "$lte": end_time
#         }
#     }).sort("callback_time", 1))
#
#     # Group by time slots (5-minute buckets)
#     time_slots = {}
#     conflicts = []
#
#     for callback in callbacks:
#         slot_time = callback["callback_time"].replace(
#             minute=(callback["callback_time"].minute // 5) * 5,
#             second=0,
#             microsecond=0
#         )
#
#         if slot_time not in time_slots:
#             time_slots[slot_time] = []
#         time_slots[slot_time].append(callback)
#
#     # Identify conflicts
#     for slot_time, slot_callbacks in time_slots.items():
#         if len(slot_callbacks) > 1:
#             conflicts.append({
#                 "time_slot": slot_time,
#                 "callback_count": len(slot_callbacks),
#                 "callbacks": [
#                     {
#                         "call_id": str(cb["_id"]),
#                         "candidate_name": cb.get("candidate_name", "Unknown"),
#                         "priority_level": cb.get("priority_level", 3)
#                     }
#                     for cb in sorted(slot_callbacks, key=lambda x: x.get("priority_level", 3), reverse=True)
#                 ]
#             })
#
#     return {
#         "total_callbacks": len(callbacks),
#         "conflicts_found": len(conflicts),
#         "conflicts": conflicts
#     }
#
#
# @router.delete("/{call_id}")
# def cancel_callback(
#         call_id: str,
#         current_user: dict = Depends(get_current_user)
# ):
#     """Cancel a scheduled callback"""
#     db = get_db()
#
#     result = db.call_logs.update_one(
#         {"_id": call_id, "status": "scheduled_callback"},
#         {"$set": {
#             "status": "cancelled",
#             "cancelled_at": datetime.now(timezone.utc),
#             "cancelled_by": current_user["email"]
#         }}
#     )
#
#     if result.modified_count > 0:
#         return {"message": "Callback cancelled successfully"}
#     else:
#         raise HTTPException(status_code=404, detail="Callback not found")