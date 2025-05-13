# app/api/webhooks.py - Updated to work with Celery

from fastapi import APIRouter, Request, HTTPException, BackgroundTasks
from app.db.client import get_db
from app.core.logger import logger
from datetime import datetime, timezone
from app.tasks.call_tasks import check_campaign_completion

router = APIRouter()


# @router.post("/webhooks/status")
# async def twilio_status_webhook(request: Request):
#     """
#     Handle Twilio status updates - now integrates with Celery queue system
#     """
#     form = await request.form()
#     call_sid = form.get("CallSid")
#     call_status = form.get("CallStatus")  # initiated, ringing, answered, completed
#     call_duration = form.get("CallDuration", "0")
#     from_number = form.get("From")
#     to_number = form.get("To")
#
#     if not call_sid:
#         raise HTTPException(status_code=400, detail="Missing CallSid")
#
#     db = get_db()
#
#     # Find the call document
#     call_doc = db.call_logs.find_one({"call_sid": call_sid})
#     if not call_doc:
#         logger.warning(f"[WEBHOOK] Call with SID {call_sid} not found in database")
#         return {"message": "Call not found", "status": call_status}
#
#     # Update call with status and event
#     update_data = {
#         "call_status": call_status,
#         "call_duration": int(call_duration),
#         "from": from_number,
#         "to": to_number,
#         "last_updated": datetime.now(timezone.utc)
#     }
#
#     # Add event to events array
#     db.call_logs.update_one(
#         {"call_sid": call_sid},
#         {
#             "$set": update_data,
#             "$push": {
#                 "events": {
#                     "event_type": call_status,
#                     "timestamp": datetime.now(timezone.utc)
#                 }
#             }
#         }
#     )
#
#     # Handle call completion
#     if call_status in ["completed", "busy", "no-answer", "failed", "canceled"]:
#         # Determine final status
#         final_status = "completed" if call_status == "completed" else "failed"
#
#         # Update call with final status
#         db.call_logs.update_one(
#             {"call_sid": call_sid},
#             {"$set": {
#                 "status": final_status,
#                 "ended_at": datetime.now(timezone.utc),
#                 "twilio_final_status": call_status
#             }}
#         )
#
#         # Get project_id for campaign completion check
#         project_id = call_doc.get("project_id")
#         if project_id:
#             # Trigger campaign completion check asynchronously
#             check_campaign_completion.delay(project_id)
#             logger.info(f"[WEBHOOK] Triggered campaign completion check for project {project_id}")
#
#     logger.info(f"[WEBHOOK] Updated call {call_sid}: {call_status}")
#     return {"message": "Call status updated", "status": call_status}

# Updated webhook with next-call triggering

# Updated Webhook with Global Flag Release

@router.post("/webhooks/status")
async def twilio_status_webhook(request: Request):
    """
    Handle Twilio status updates - now integrates with Celery queue system
    """
    form = await request.form()
    call_sid = form.get("CallSid")
    call_status = form.get("CallStatus")  # initiated, ringing, answered, completed
    call_duration = form.get("CallDuration", "0")
    from_number = form.get("From")
    to_number = form.get("To")

    if not call_sid:
        raise HTTPException(status_code=400, detail="Missing CallSid")

    db = get_db()

    # Find the call document
    call_doc = db.call_logs.find_one({"call_sid": call_sid})
    if not call_doc:
        logger.warning(f"[WEBHOOK] Call with SID {call_sid} not found in database")
        return {"message": "Call not found", "status": call_status}

    # Update call with status and event
    update_data = {
        "call_status": call_status,
        "call_duration": int(call_duration),
        "from": from_number,
        "to": to_number,
        "last_updated": datetime.now(timezone.utc)
    }

    # Add event to events array
    db.call_logs.update_one(
        {"call_sid": call_sid},
        {
            "$set": update_data,
            "$push": {
                "events": {
                    "event_type": call_status,
                    "timestamp": datetime.now(timezone.utc)
                }
            }
        }
    )

    # Handle call completion
    if call_status in ["completed", "busy", "no-answer", "failed", "canceled"]:
        # Determine final status
        final_status = "completed" if call_status == "completed" else "failed"

        # Update call with final status
        db.call_logs.update_one(
            {"call_sid": call_sid},
            {"$set": {
                "status": final_status,
                "ended_at": datetime.now(timezone.utc),
                "twilio_final_status": call_status
            }}
        )

        # *** GLOBAL FLAG: Release the call lock ***
        # This is critical for the global flag approach
        flag_result = db.system_flags.update_one(
            {"flag_name": "call_in_progress"},
            {"$set": {
                "value": False,
                "released_at": datetime.now(timezone.utc),
                "released_by_call": call_sid,
                "release_reason": call_status
            }}
        )

        if flag_result.modified_count > 0:
            logger.info(f"[WEBHOOK] Released call lock after {call_sid} {call_status}")
        else:
            logger.warning(f"[WEBHOOK] Call lock was not found when trying to release after {call_sid}")

        # *** Trigger next queued call immediately ***
        # This ensures sequential processing (1 call at a time)
        next_call = db.call_logs.find_one({
            "status": "queued"
        }, sort=[("created_at", 1)])  # Get oldest queued call

        if next_call:
            # Import and trigger the next call
            from app.tasks.call_tasks import make_call
            task = make_call.delay(next_call)

            # Update with task ID
            db.call_logs.update_one(
                {"_id": next_call["_id"]},
                {"$set": {
                    "celery_task_id": task.id,
                    "triggered_by_webhook": True,
                    "triggered_after_call": call_sid
                }}
            )

            logger.info(
                f"[WEBHOOK] Triggered next call {next_call['_id']} ({next_call.get('candidate_name', 'Unknown')}) after {call_sid} completed")
        else:
            logger.info(f"[WEBHOOK] No queued calls remaining after {call_sid} completed")

        # Get project_id for campaign completion check
        project_id = call_doc.get("project_id")
        if project_id:
            # Trigger campaign completion check asynchronously
            from app.tasks.call_tasks import check_campaign_completion
            check_campaign_completion.delay(project_id)
            logger.info(f"[WEBHOOK] Triggered campaign completion check for project {project_id}")

    logger.info(f"[WEBHOOK] Updated call {call_sid}: {call_status}")
    return {"message": "Call status updated", "status": call_status}


@router.post("/webhooks/recording")
async def twilio_recording_webhook(request: Request):
    """
    Handle Twilio recording webhook
    """
    form = await request.form()
    call_sid = form.get("CallSid")
    recording_url = form.get("RecordingUrl")

    if not call_sid or not recording_url:
        raise HTTPException(status_code=400, detail="Missing CallSid or RecordingUrl")

    db = get_db()
    result = db.call_logs.update_one(
        {"call_sid": call_sid},
        {"$set": {
            "recording_url": recording_url + ".mp3",
            "recording_saved_at": datetime.now(timezone.utc)
        }}
    )

    if result.modified_count == 0:
        logger.warning(f"[WEBHOOK] Call {call_sid} not found when trying to save recording")
    else:
        logger.info(f"[WEBHOOK] Recording saved for call {call_sid}")

    return {"message": "Recording saved", "url": recording_url + ".mp3"}