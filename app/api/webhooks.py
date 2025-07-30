# app/api/webhooks.py - Updated to work with Celery

from fastapi import APIRouter, Request, HTTPException, BackgroundTasks, Response
from app.db.client import get_db
from app.core.logger import logger
from datetime import datetime, timezone
from bson import ObjectId
from app.tasks.call_tasks import process_next_candidate_call
from app.utils.helpers import process_transcript_and_fetch_exotel
router = APIRouter(
    prefix="/webhooks",
    tags=["Webhooks"]
)

@router.post("/status")
async def twilio_status_webhook(request: Request, background_tasks: BackgroundTasks):
    form = await request.form()
    print(f"Exotel Webhook Form: {form}")
    exotel_call_sid = form.get('CallSid')
    exotel_status = form.get('Status')  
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
    ultravox_id = call_doc.get('ultravox_call_id')
    print("candidate_idcampaign_id",candidate_id,ultravox_id)
    db.call_logs.update_one(
        {"call_sid": exotel_call_sid},
        {
            "$set": {
                "call_status": exotel_status,
                "completed_at": datetime.now(timezone.utc),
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
        # 4. Update candidate status
        if candidate_id:
            # Check for callback entry
            callback_exists = db.schedule_callbacks.find_one({"call_id": ultravox_id})
            print("callback_exists", callback_exists)
            if exotel_status == "completed" and not callback_exists:
                print("callback not exists")
                candidate_status = "Pre-Screening Completed"
            else:
                print("callback exists")
                candidate_status = "Pre-Screening Pending"

            db.candidates.update_one(
                {"_id": ObjectId(candidate_id)},
                {"$set": {"candidate_status": candidate_status}}
            )
        if campaign_id:
            process_next_candidate_call.delay(campaign_id,candidate_id,project_id)
    logger.info(f"Exotel Status Webhook received for Call SID: {exotel_call_sid} | Event: { exotel_status}")
    return Response(status_code=200)



@router.post("/calls/transcriptions")
async def call_end_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
):
    """Webhook endpoint that responds immediately and processes in background"""
    try:
        db=get_db()
        data = await request.json()
        call_data = data.get("call", {})
        call_id = call_data["callId"]

        if not call_id:
            return {"message": "Invalid payload", "data_received": data}
        print("data send to the background to process the tasks")
        # Check if we need to fetch Exotel details
        background_tasks.add_task(process_transcript_and_fetch_exotel, call_id, db)
        return Response(status_code=204)

    except Exception as e:
        print(f"Error in webhook handler: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


