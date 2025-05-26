# app/api/webhooks.py - Updated to work with Celery
import time
from fastapi import APIRouter, Request, HTTPException, BackgroundTasks
from app.db.client import get_db
from app.core.logger import logger
from datetime import datetime, timezone, timedelta
from app.tasks.call_tasks import check_campaign_completion,make_call

router = APIRouter(
    prefix="/webhooks",
    tags=["Webhooks"]
)


def process_next_candidate_call(campaign_id, completed_candidate_id,project_id):
    # Get next candidate in campaign (excluding completed one)
    db = get_db()
    next_call = db.call_logs.find_one({
        'campaign_id': campaign_id,
        'candidate_id': {'$ne': completed_candidate_id},
        'status': {'$in': ['scheduled', 'queued']}
    }, sort=[('created_at', 1)])
     
    if next_call:
        time.sleep(20)
        make_call.delay(next_call)
    else:
        # If no more calls are pending, trigger completion
        if project_id:
            check_campaign_completion.delay(project_id)

@router.post("/status")
async def twilio_status_webhook(request: Request):

    form = await request.form()
    call_sid = form.get("CallSid")
    call_status = form.get("CallStatus")  # initiated, ringing, answered, completed
    call_duration = form.get("CallDuration", "0")
    from_number = form.get("From")
    to_number = form.get("To")
    print("call_statuscall_sid",call_sid,call_status)
    if not call_sid:
        raise HTTPException(status_code=400, detail="Missing CallSid")

    db = get_db()

    # Find the call document
    call_doc = db.call_logs.find_one({"call_sid": call_sid})
    print("call_doc",call_doc)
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
    candidate_id = call_doc['candidate_id']
    campaign_id=call_doc['campaign_id']
    print("candidate_idcampaign_id",candidate_id)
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
        project_id = call_doc.get("project_id")
        process_next_candidate_call(campaign_id, candidate_id,project_id)
        # Get project_id for campaign completion check
    logger.info(f"[WEBHOOK] Updated call {call_sid}: {call_status}")
    return {"message": "Call status updated", "status": call_status}


@router.post("/exotel/recording")
async def twilio_recording_webhook(request: Request):
    """
    Handle Twilio recording webhook
    """
    form = await request.form()
    print("form data of recording555",form)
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



@router.post("/exotel/status")
async def twilio_status_webhook(request: Request, background_tasks: BackgroundTasks):
    form = await request.form()
    print(f"Exotel Webhook Form: {form}")
    exotel_call_sid = form.get('CallSid')
    exotel_status = form.get('Status')  # initiated, ringing, answered, completed
    # exotel_recording = form.get('RecordingUrl')
    
    # if not exotel_recording or exotel_recording is None:
    #             print("Warning: RecordingUrl is None or not included in callback")
    if not exotel_call_sid:
        raise HTTPException(status_code=400, detail="Missing CallSid")
 
    db = get_db()
    # Find the call document
    call_doc = db.call_logs.find_one({"call_sid": exotel_call_sid})
    print("call_doc",call_doc)
    if not call_doc:
        logger.warning(f"[WEBHOOK] Call with SID {exotel_call_sid} not found in database")
        return {"message": "Call not found", "status": exotel_status}
    candidate_id = call_doc.get('candidate_id')
    campaign_id = call_doc.get('campaign_id')  
    project_id = call_doc.get('project_id')
    print("candidate_idcampaign_id",candidate_id)
    db.call_logs.update_one(
        {"call_sid": exotel_call_sid},
        {
            "$set": {
                "call_status": exotel_status,
                "completed_at": datetime.now(timezone.utc),
                # "recording_url": exotel_recording,
            },
            "$push": {
                "events": {
                    "event_type": exotel_status,
                    "timestamp": datetime.now(timezone.utc)
                }
            }
        }
    )
    if exotel_status in ["completed", "busy", "no-answer", "failed"]:
        # Determine final status
        final_status = "completed" if exotel_status == "completed" else "failed"
        
        # Update call with final status
        db.call_logs.update_one(
            {"call_sid": exotel_call_sid},
            {"$set": {
                "status": final_status,
                "ended_at": datetime.now(timezone.utc)
            }}
        )
        if campaign_id:
            process_next_candidate_call(campaign_id, candidate_id,project_id)
    logger.info(f"Exotel Status Webhook received for Call SID: {exotel_call_sid} | Event: { exotel_status}")
    return {"message": "Call Status updated"}
 

# Add this to your existing app/api/webhooks.py after your current webhook

# @router.post("/webhooks/status-with-callback-priority")
# async def twilio_status_webhook_with_priority(request: Request):
#     """
#     Enhanced webhook that handles callback priorities
#     """
#     form = await request.form()
#     call_sid = form.get("CallSid")
#     call_status = form.get("CallStatus")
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
#         # Check if this was a callback
#         is_callback = call_doc.get("is_callback", False)
#         if is_callback:
#             logger.info(f"[WEBHOOK] Callback {call_sid} completed with status {call_status}")
#
#         # Release the global flag if it was held by this call
#         flag_result = db.system_flags.update_one(
#             {"flag_name": "call_in_progress", "call_id": call_sid},
#             {"$set": {
#                 "value": False,
#                 "released_at": datetime.now(timezone.utc),
#                 "released_by_call": call_sid,
#                 "release_reason": call_status
#             }}
#         )
#
#         # Trigger next call - prioritize callbacks
#         next_call = _get_next_priority_call(db)
#         if next_call:
#             from app.tasks.call_tasks import make_call
#             task = make_call.delay(next_call)
#
#             # Update with task ID
#             db.call_logs.update_one(
#                 {"_id": next_call["_id"]},
#                 {"$set": {
#                     "celery_task_id": task.id,
#                     "triggered_by_webhook": True,
#                     "triggered_after_call": call_sid
#                 }}
#             )
#
#             logger.info(f"[WEBHOOK] Triggered next call {next_call['_id']} after {call_sid}")
#
#         # Check campaign completion
#         project_id = call_doc.get("project_id")
#         if project_id:
#             from app.tasks.call_tasks import check_campaign_completion
#             check_campaign_completion.delay(project_id)
#             logger.info(f"[WEBHOOK] Triggered campaign completion check for project {project_id}")
#
#     logger.info(f"[WEBHOOK] Updated call {call_sid}: {call_status}")
#     return {"message": "Call status updated", "status": call_status}
#
#
# def _get_next_priority_call(db) -> dict:
#     """
#     Get the next call with priority for callbacks
#     Returns callbacks first, then regular calls
#     """
#     # First check for scheduled callbacks
#     next_callback = db.call_logs.find_one({
#         "status": "scheduled",
#         "is_callback": True,
#         "scheduled_at": {"$lte": datetime.now(timezone.utc) + timedelta(minutes=5)}  # Due within 5 minutes
#     }, sort=[("scheduled_at", 1)])
#
#     if next_callback:
#         return next_callback
#
#     # Then check for regular queued calls
#     next_call = db.call_logs.find_one({
#         "status": "queued"
#     }, sort=[("created_at", 1)])
#
#     return next_call



