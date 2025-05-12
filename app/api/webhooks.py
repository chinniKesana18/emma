# app/api/webhooks.py

from fastapi import APIRouter, Request, HTTPException, BackgroundTasks
from app.db.client import get_db
from app.core.logger import logger
from datetime import datetime, timezone
from app.utils.call_queue_manager import CallQueueManager

# from redis.asyncio import Redis
# from app.utils.redis_client import safe_decr

router = APIRouter()


# redis = Redis(host="redis", port=6379, decode_responses=True)


# To get Status of Twilio Call
@router.post("/webhooks/status")
async def twilio_status_webhook(request: Request, background_tasks: BackgroundTasks):
    form = await request.form()
    call_sid = form.get("CallSid")
    call_status = form.get("CallStatus")  # initiated, ringing, answered, completed
    call_duration = form.get("CallDuration", "0")
    from_number = form.get("From")
    to_number = form.get("To")

    if not call_sid:
        raise HTTPException(status_code=400, detail="Missing CallSid")

    db = get_db()

    # Add event to events array
    db.call_logs.update_one(
        {"call_sid": call_sid},
        {
            "$set": {
                "call_status": call_status,
                "call_duration": int(call_duration),
                "from": from_number,
                "to": to_number,
                "last_updated": datetime.now(timezone.utc)
            },
            "$push": {
                "events": {
                    "event_type": call_status,
                    "timestamp": datetime.now(timezone.utc)
                }
            }
        },
        upsert=True
    )

    # Process the next call only if the current call is completed or failed
    if call_status in ["completed", "busy", "no-answer", "failed", "canceled"]:
        # Process the next call in background to avoid delaying response
        background_tasks.add_task(
            CallQueueManager.handle_completed_call,
            call_sid,
            call_status
        )

        # Get the call's project ID to check if campaign is complete
        call_doc = db.call_logs.find_one({"call_sid": call_sid})
        if call_doc and call_doc.get("project_id"):
            background_tasks.add_task(
                CallQueueManager.check_campaign_completion,
                call_doc["project_id"]
            )

    logger.info(f"Twilio Status Webhook received for Call SID: {call_sid} | Event: {call_status}")
    return {"message": "Call status updated", "status": call_status}


# To get Call recordings
@router.post("/webhooks/recording")
async def twilio_recording_webhook(request: Request):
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
            "updated_at": datetime.now(timezone.utc)
        }}
    )

    logger.info(f"Twilio Recording Webhook received for Call SID: {call_sid} | Recording URL saved")
    return {"message": "Recording saved", "url": recording_url + ".mp3"}