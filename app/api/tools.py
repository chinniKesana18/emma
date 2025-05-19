# app/api/tools.py
from fastapi import APIRouter, HTTPException, Depends,Request
from app.db.client import get_db
from app.core.logger import logger
from datetime import datetime, timezone,timedelta

from app.models.schemas import TranscriptPayload
from app.utils.call_outcome import get_call_outcome, CallOutcomeEnum
import os
import requests
from dotenv import load_dotenv
load_dotenv()

ULTRAVOX_API_KEY = os.getenv("ULTRAVOX_API_KEY")

router = APIRouter()

@router.post("/calls/schedule_interview")
async def schedule_interview(payload: dict):
    call_sid = payload.get("call_sid")
    if not call_sid:
        return {"error": "Missing call_sid"}

    db = get_db()
    db.call_logs.update_one(
        {"call_sid": call_sid},
        {"$set": {
            "call_outcome": get_call_outcome(CallOutcomeEnum.interview_scheduled),
            "updated_at": datetime.now(timezone.utc)
        }}
    )

    logger.info(f"Interview Scheduled for call_sid: {call_sid}")
    return {"message": "Interview scheduled successfully."}


@router.post("/calls/reschedule_call")
async def reschedule_call(payload: dict):
    ultravox_call_id = payload.get("call_sid")  # LLM will send this
    logger.info(f"Payload received: {payload}")

    if not ultravox_call_id:
        raise HTTPException(status_code=400, detail="Missing call_id")

    db = get_db()
    call_doc = db.call_logs.find_one({"ultravox_call_id": ultravox_call_id})

    if not call_doc:
        raise HTTPException(status_code=404, detail="Call document not found")

    db.call_logs.update_one(
        {"_id": call_doc["_id"]},
        {"$set": {
            "call_outcome": get_call_outcome(CallOutcomeEnum.call_rescheduled),
            "updated_at": datetime.now(timezone.utc)
        }}
    )

    logger.info(f"Call Rescheduled for Ultravox Call ID: {ultravox_call_id}")
    return {"message": "Call rescheduled successfully", "ultravox_call_id": ultravox_call_id}

@router.post("/calls/schedule-callback")
def schedule_callback(payload: dict,db=Depends(get_db)):
    logger.info(f"Save Summary Function called with Payload of: {payload}")
    schedule_time = payload.get("schedule_time", "").lower()
    print("schedule_time",schedule_time)
    if "today" in schedule_time:
        time_str = schedule_time.replace("today", "").strip()
        today = datetime.now().strftime("%Y-%m-%d")
        full_dt = f"{today} {time_str}"
        print("full_dt",full_dt)
        payload["schedule_time"] = full_dt

    elif "tomorrow" in schedule_time:
        time_str = schedule_time.replace("tomorrow", "").strip()
        tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        full_dt = f"{tomorrow} {time_str}"
        print("full_dt",full_dt)
        payload["schedule_time"] = full_dt

    try:
        result = db.schedule_callbacks.insert_one(payload)
        logger.info(f"Inserted document with id: {result.inserted_id}")
    except Exception as e:
        logger.error(f"Error inserting into DB: {e}")

@router.post("/calls/save_summary")
async def save_summary(payload: dict):
    logger.info(f"Save Summary Function called with Payload of: {payload}")
    ultravox_call_id = payload.get("callId")
    logger.info(f"Save Summary Called on ultravox id: {ultravox_call_id}")
    summary_text = payload.get("summary")


    if not ultravox_call_id or not summary_text:
        raise HTTPException(status_code=400, detail="Missing callId or conversationSummary")

    db = get_db()
    result = db.call_logs.update_one(
        {"ultravox_call_id": ultravox_call_id},
        {"$set": {
            "call_summary": summary_text,
            "updated_at": datetime.now(timezone.utc)
        }}
    )

    if result.modified_count == 0:
        logger.warning(f"No matching call log found for Ultravox Call ID: {ultravox_call_id}")

    logger.info(f"Summary saved for Ultravox Call ID: {ultravox_call_id}")
    return {"message": "Summary saved", "ultravox_call_id": ultravox_call_id}


#which is a webhook registered with ultravox so ultravox hits this everytime whenever call is ended
@router.post("/calls/transcriptions")
async def call_end_webhook(request: Request, db=Depends(get_db)):
    """Webhook endpoint triggered when a call ends."""
    data = await request.json()
    print("data",data)
    call_data = data.get("call", {}) 
    call_id = call_data["callId"]
    print("call_id",call_id)
    if not call_id:
        print("Error: Missing callId in payload")  # Debugging print
        return {"message": "Invalid payload", "data_received": data}
    
     # **Prevent duplicate entries**
    existing_call = db.call_transcripts.find_one({"callId": call_id})
    if existing_call:
        print(f"Duplicate Webhook: Call ID {call_id} already exists. Skipping insert.")
        return {"message": "Duplicate callId, skipping insert"}

    url = f"https://api.ultravox.ai/api/calls/{call_id}/messages"
    headers = {"X-API-Key": ULTRAVOX_API_KEY}

    response = requests.get(url, headers=headers)
    if response.status_code == 200:
        messages_data = response.json()
        print("messages_data",messages_data)
        messages = [
            f"Role: {msg['role']}\nText: {msg.get("text", "")}\nCall Stage Index: {msg['callStageMessageIndex']}\n\n"
            for msg in messages_data.get("results", [])
        ]

        # Insert into MongoDB as a single document
        call_record = {
            # "userEmail": user_email,
            "callId": call_id,
            "messages": messages
        }
        print("call_record",call_record)
        # db.call_transcripts.insert_one(call_record)
        try:
            db.call_transcripts.insert_one(call_record)
            print("Inserted into DB successfully")
        except Exception as e:
            print("MongoDB Insert Error:", str(e))

        return {"message": f"Messages stored for call {call_id}"}
    
    return {"message": f"Failed to fetch messages for {call_id}", "status_code": response.status_code}

# app/api/calls.py  (same file as /schedule_interview & friends)

# @router.post("/calls/save_transcript")
# async def save_transcript(payload: dict, db = Depends(get_db)):
#     call_id  = payload.get("callId")
#     text     = payload.get("text")
#     role     = payload.get("role")
#     medium   = payload.get("medium")
#     is_final = payload.get("final", True)
#     ordinal  = payload.get("ordinal")
#
#     if not all([call_id, text, role, medium, ordinal is not None]):
#         raise HTTPException(status_code=400, detail="Missing transcript fields")
#
#     # store only final utterances to avoid dupes
#     if is_final:
#         db.call_logs.update_one(
#             {"call_sid": call_id},
#             {
#               "$push": { "transcripts": {
#                   "text": text,
#                   "role": role,
#                   "medium": medium,
#                   "ordinal": ordinal,
#                   "ts": datetime.now(timezone.utc)
#               }},
#               "$set": { "last_updated": datetime.now(timezone.utc) }
#             },
#             upsert=True
#         )
#
#     return {"status": "ok"}


# @router.post("/calls/save_transcript")
# async def save_transcript(payload: TranscriptPayload, db=Depends(get_db)):
#     """
#     Save a transcript segment to the call_logs collection.
#     Only final utterances are stored to avoid duplicates.
#     """
#     try:
#         # Extract validated data from the payload
#         call_id = payload.callId
#         text = payload.text
#         role = payload.role
#         medium = payload.medium
#         is_final = payload.final
#         ordinal = payload.ordinal
#
#         # Check if the call exists before updating
#         existing_call = db.call_logs.find_one({"ultravox_call_id": call_id})
#         if not existing_call and is_final:
#             logger.warning(f"Attempting to save transcript for non-existent call: {call_id}")
#             # Consider whether to create a new document or reject the request
#             # For now, we'll continue with the upsert to maintain compatibility
#
#         # Store only final utterances to avoid duplicates
#         if is_final:
#             # Create the transcript entry
#             transcript_entry = {
#                 "text": text,
#                 "role": role,
#                 "medium": medium,
#                 "ordinal": ordinal,
#                 "ts": datetime.now(timezone.utc)
#             }
#
#             # Update the document
#             result = db.call_logs.update_one(
#                 {"ultravox_call_id": call_id},
#                 {
#                     "$push": {"transcripts": transcript_entry},
#                     "$set": {"last_updated": datetime.now(timezone.utc)}
#                 },
#                 upsert=True  # Keep upsert to maintain existing behavior
#             )
#
#             # Log the result
#             if result.matched_count:
#                 logger.info(f"Updated transcript for call {call_id}, ordinal {ordinal}")
#             elif result.upserted_id:
#                 logger.info(f"Created new call log with transcript for call {call_id}")
#             else:
#                 logger.warning(f"No document affected when saving transcript for call {call_id}")
#
#         return {"status": "ok", "saved": is_final}
#
#     except Exception as e:
#         logger.error(f"Error saving transcript: {str(e)}")
#         raise HTTPException(status_code=500, detail=f"Failed to save transcript: {str(e)}")


