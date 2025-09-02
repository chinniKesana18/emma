# app/api/webhooks.py - Updated to work with Celery

from fastapi import APIRouter, Request, HTTPException, BackgroundTasks, Response
from app.db.client import get_db
from app.core.logger import logger
from datetime import datetime, timezone,timedelta
from bson import ObjectId
from app.tasks.call_tasks import process_next_candidate_call
from app.utils.helpers import process_transcript_and_fetch_exotel
import pytz

router = APIRouter(
    prefix="/webhooks",
    tags=["Webhooks"]
)

# @router.post("/status")
# async def twilio_status_webhook(request: Request, background_tasks: BackgroundTasks):
#     form = await request.form()
#     print(f"Exotel Webhook Form: {form}")
#     exotel_call_sid = form.get('CallSid')
#     exotel_status = form.get('Status')  
#     if not exotel_call_sid:
#         raise HTTPException(status_code=400, detail="Missing CallSid")

#     db = get_db()
#     # Find the call document
#     call_doc = db.call_logs.find_one({"call_sid": exotel_call_sid})
#     print("call_doc",call_doc)
#     if not call_doc:
#         logger.warning(f"[WEBHOOK] Call with SID {exotel_call_sid} not found in database")
#         return {"message": "Call not found", "status": exotel_status}
#     candidate_id = call_doc.get('candidate_id')
#     campaign_id = call_doc.get('campaign_id')  
#     project_id = call_doc.get('project_id')
#     ai_call_id = call_doc.get('ai_call_id')
#     print("candidate_idcampaign_id",candidate_id,ai_call_id)
#     db.call_logs.update_one(
#         {"call_sid": exotel_call_sid},
#         {
#             "$set": {
#                 "call_status": exotel_status,
#                 "completed_at": datetime.now(timezone.utc),
#             },
#             "$push": {
#                 "events": {
#                     "event_type": exotel_status,
#                     "timestamp": datetime.now(timezone.utc)
#                 }
#             }
#         }
#     )
#     if exotel_status in ["completed", "busy", "no-answer", "failed"]:
#         # Determine final status
#         final_status = "completed" if exotel_status == "completed" else "failed"
        
#         # Update call with final status
#         db.call_logs.update_one(
#             {"call_sid": exotel_call_sid},
#             {"$set": {
#                 "status": final_status,
#                 "ended_at": datetime.now(timezone.utc)
#             }}
#         )
        
#         if candidate_id:
#             # Check for callback entry
#             callback = db.schedule_callbacks.find_one({"call_id": ai_call_id})

#             if exotel_status == "completed":
#                 # If no callback is scheduled, mark as completed
#                 if not callback:
#                     candidate_status = "Pre-Screening Completed"
#                 else:
#                     # Compare hit time with scheduled time
#                     schedule_time_str = callback.get("schedule_time")  # Expected format: "2025-07-29 13:24"
#                     schedule_time = datetime.strptime(schedule_time_str, "%Y-%m-%d %H:%M")
                    
#                     # Assuming hitted_time is provided or current time
#                     hitted_time = datetime.now()  # Or use actual call time if available

#                     if hitted_time >= schedule_time:
#                         print("hitted_time",hitted_time)
#                         candidate_status = "Pre-Screening Completed"
#                     else:
#                         print("schedule_time",schedule_time)
#                         candidate_status = "Pre-Screening Pending"
#             else:
#                 candidate_status = "Pre-Screening Pending"
#             # Update candidate status    
#             db.candidates.update_one(
#                 {"_id": ObjectId(candidate_id)},
#                 {"$set": {"candidate_status": candidate_status}}
#             )

#         if campaign_id:
#             process_next_candidate_call.delay(campaign_id,candidate_id,project_id)
#     logger.info(f"Exotel Status Webhook received for Call SID: {exotel_call_sid} | Event: { exotel_status}")
#     return Response(status_code=200)

MAX_RETRIES = 2  
IST = pytz.timezone("Asia/Kolkata") 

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
    print("call_doc", call_doc)
    if not call_doc:
        logger.warning(f"[WEBHOOK] Call with SID {exotel_call_sid} not found in database")
        return {"message": "Call not found", "status": exotel_status}

    candidate_id = call_doc.get('candidate_id')
    campaign_id = call_doc.get('campaign_id')  
    project_id = call_doc.get('project_id')
    ai_call_id = call_doc.get('ai_call_id')
    print("candidate_idcampaign_id", candidate_id, ai_call_id)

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
        final_status = "completed" if exotel_status == "completed" else "failed"

        db.call_logs.update_one(
            {"call_sid": exotel_call_sid},
            {"$set": {
                "status": final_status,
                "ended_at": datetime.now(timezone.utc)
            }}
        )

        if candidate_id and ai_call_id:
            callback = db.schedule_callbacks.find_one({"call_id": ai_call_id})
            print("callback", callback)
            if exotel_status == "completed":
                if not callback:
                    candidate_status = "Pre-Screening Completed"
                else:
                    schedule_time_str = callback.get("schedule_time")
                    schedule_time = datetime.strptime(schedule_time_str, "%Y-%m-%d %H:%M")
                    schedule_time = IST.localize(schedule_time)
                    hitted_time = datetime.now(IST)
                    print("hitted_time", hitted_time)
                    print("schedule_time", schedule_time)
                    candidate_status = (
                        "Pre-Screening Completed" if hitted_time >= schedule_time
                        else "Pre-Screening Pending"
                    )
            else:
                candidate_status = "Pre-Screening Pending"

            db.candidates.update_one(
                {"_id": ObjectId(candidate_id)},
                {"$set": {"candidate_status": candidate_status}}
            )

        # 🚀 Reschedule logic with retry tracking
        if final_status == "failed" and candidate_id:
            last_callback = db.schedule_callbacks.find_one(
                {"call_sid": exotel_call_sid},
                sort=[("schedule_time", -1)]
            )
            print("last_callback", last_callback)
            attempt_count = 0
            if last_callback:
                attempt_count = last_callback.get("attempt_count", 0)

            if attempt_count < MAX_RETRIES:
                # Schedule in IST
                reschedule_time = datetime.now(IST) + timedelta(minutes=15)
                schedule_time_str = reschedule_time.strftime("%Y-%m-%d %H:%M")

                db.schedule_callbacks.insert_one({
                    "candidate_id": candidate_id,
                    "schedule_time": schedule_time_str,
                    "call_sid": exotel_call_sid,
                    "attempt_count": attempt_count + 1
                })
                print("Rescheduled at:", schedule_time_str)
                # Log event in call_logs
                db.call_logs.update_one(
                    {"call_sid": exotel_call_sid},
                    {"$push": {
                        "events": {
                            "event_type": "reschedule",
                            "attempt_count": attempt_count + 1,
                            "schedule_time": schedule_time_str,
                            "timestamp": datetime.now(timezone.utc)
                        }
                    }}
                )

                logger.info(
                    f"[WEBHOOK] Rescheduled call for candidate {candidate_id} "
                    f"at {schedule_time_str} IST (attempt {attempt_count + 1})"
                )
            else:
                # Mark candidate as failed after max retries
                # db.candidates.update_one(
                #     {"_id": ObjectId(candidate_id)},
                #     {"$set": {"candidate_status": "Pre-Screening Failed"}}
                # )

                # Log failure event in call_logs
                db.call_logs.update_one(
                    {"call_sid": exotel_call_sid},
                    {"$push": {
                        "events": {
                            "event_type": "max_retries_reached",
                            "attempt_count": attempt_count,
                            "timestamp": datetime.now(timezone.utc)
                        }
                    }}
                )

                logger.info(
                    f"[WEBHOOK] Max retries reached for candidate {candidate_id}, marked as Pre-Screening Failed."
                )

        if campaign_id:
            process_next_candidate_call.delay(campaign_id, candidate_id, project_id)

    logger.info(f"Exotel Status Webhook received for Call SID: {exotel_call_sid} | Event: {exotel_status}")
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


