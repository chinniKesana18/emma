# app/api/tools.py
from fastapi import APIRouter, HTTPException, Depends,Request
from app.db.client import get_db
from app.core.logger import logger
from datetime import datetime, timezone,timedelta

from app.models.schemas import TranscriptPayload
from app.utils.call_outcome import get_call_outcome, CallOutcomeEnum
from app.services.reports_generator import *
import os
import json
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
        payload['createdAt'] = datetime.now(timezone.utc)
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
    print("data34566",data)
    call_data = data.get("call", {}) 
    call_id = call_data["callId"]
    if not call_id:
        print("Error: Missing callId in payload") 
        return {"message": "Invalid payload", "data_received": data}
    
    existing_call = db.call_transcripts.find_one({"ultravox_call_id": call_id})
    if existing_call:
        print(f"Duplicate Webhook: Call ID {call_id} already exists. Skipping insert.")
        return {"message": "Duplicate callId, skipping insert"}
    
     # STEP 1: Get candidate_id from call_logs
    call_log = db.call_logs.find_one({"ultravox_call_id": call_id})
    print("call_log123",call_log)
    if not call_log:
        print(f"No call log found for callId: {call_id}")
        raise HTTPException(status_code=404, detail="Call log not found")
    
    candidate_id = call_log.get("candidate_id")
    print("call_log123",candidate_id)
    if not candidate_id:
        print(f"No candidate_id associated with callId: {call_id}")
        raise HTTPException(status_code=400, detail="No candidate_id in call log")

    url = f"https://api.ultravox.ai/api/calls/{call_id}/messages"
    headers = {"X-API-Key": ULTRAVOX_API_KEY}
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        messages_data = response.json()
    except Exception as e:
        print(f"Error fetching transcript: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to fetch transcript")

    # STEP 3: Process and store transcript
    messages = [
        f"Role: {msg['role']}\nText: {msg.get('text', '')}\nCall Stage Index: {msg['callStageMessageIndex']}\n\n"
        for msg in messages_data.get("results", [])
    ]
    print(messages,"messages3333")
    call_record = {
        "ultravox_call_id": call_id,
        "candidate_id": candidate_id,  # From call_logs
        "messages": messages,
        "created_at": datetime.now(timezone.utc)
    }
    
    try:
        # STEP 4: Store transcript
        response1=db.call_transcripts.insert_one(call_record)
        print("response1",response1)
        print(f"Transcript stored for call {call_id}")
        
        # STEP 5: Generate and store report
        try:
            # for checking user reschedule the call back
            schedules=db.schedule_callbacks.find_one({"call_id": call_id})
            if schedules:
                print(f"user rescheduled the call so it does not provide report for {call_id}")
                return {"message": "No report for reschedule calls"}
            report = await generate_report_from_transcript(call_id,db)
            if isinstance(report, str):
                report = json.loads(report) 

            print("Successfully generated report:")
            print(json.dumps(report, indent=2)) 
        except Exception as e:
            print(f"Error generating report: {str(e)}")
            
        return {
            "message": "Transcript and report processed",
            "ultravox_call_id": call_id,
            "candidate_id": candidate_id
        }
        
    except Exception as e:
        print(f"Database error: {str(e)}")
        raise HTTPException(status_code=500, detail="Database operation failed")

   
    

