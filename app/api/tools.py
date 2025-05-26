# app/api/tools.py
from fastapi import APIRouter, HTTPException, Depends,Request,Query
from app.db.client import get_db
from app.core.logger import logger
from datetime import datetime, timezone,timedelta
from pydantic import BaseModel

from app.models.schemas import TranscriptPayload
from app.utils.call_outcome import get_call_outcome, CallOutcomeEnum
from app.services.reports_generator import *
from bson import ObjectId
from app.utils.ultravox_helper import get_ultravox_config, create_ultravox_call
from app.services.script_generator import generate_script_text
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


class CallResponse(BaseModel):
    url: str | None = None
    error: str | None = None
    status_code: int | None = None
    details: str | None = None

@router.get("/connect-call")
async def connect_exotel_call( CustomField : str = Query(...),CallSid: str = Query(...)):
    # data=await req.json()
    db = get_db()
    print("ProjectID12333",CustomField,type(CustomField))
    print(f"CallSid: {CallSid}")

    # Step 1: Fetch candidate, job, and project
    candidate = db.candidates.find_one({"_id": ObjectId(CustomField)})
    job = db.jobs.find_one({"_id": ObjectId(candidate['job_id'])})
    project = db.projects.find_one({"_id": ObjectId(candidate['project_id'])})
    if not candidate or not job or not project:
        logger.error("Invalid candidate, job, or project ID")
        mark_call_failed(candidate["_id"], "Missing required data")
        return False
    
    # Step 2: Fetch the associated script template from the project
    template_id = project.get("template_id")
    if not template_id:
        logger.error("No template_id found in project")
        mark_call_failed(candidate["_id"], "No template found")
        return False

    template_doc = db.templates.find_one({"_id": ObjectId(template_id)})
    if not template_doc:
        logger.error(f"Template with ID {template_id} not found")
        mark_call_failed(candidate["_id"], "Template not found")
        return False

    # Step 3: Render the prompt from template + data
    template_str = template_doc["template"]
    prompt = generate_script_text(candidate,job,template_str)
    logger.info(f"Generated script prompt for {candidate['name']}")
    # print("prompt12344455",prompt)
    # Step 4: Create config
    ultravox_config = get_ultravox_config(prompt)
    logger.info(f"Creating Ultravox call with payload: {ultravox_config}")
    
    response = create_ultravox_call(ultravox_config)
    logger.info(f"Response from Ultravox is: {response}")
    
    if response is None:
        logger.error("Ultravox failed to create call")
        mark_call_failed(candidate["_id"], "Ultravox API failure")
        return False

    join_url = response.get('joinUrl')
    ultravox_call_id = response.get('callId')

    logger.info(f"JoinURL is: {join_url}")
    logger.info(f"Call_Handler Ultravox ID: {ultravox_call_id}")

    if not join_url:
        logger.error("Error: Failed to create Ultravox call")
        mark_call_failed(candidate["_id"], "No join URL")
        return False
 
    ultravox_call_id = response.get('callId')
    print("ultravox_call_id",ultravox_call_id)
    result = db.call_logs.update_one(
        {"call_sid": CallSid},
        {"$set": {"ultravox_call_id": ultravox_call_id}}
    )
    join_url = response.get("joinUrl")
    if not join_url:
        raise HTTPException(status_code=500, detail="joinUrl not found in response")
 
    return CallResponse(url=join_url)



def mark_call_failed(call_id, reason="Unknown error"):
    """Mark a call as failed in the database"""
    db = get_db()

    db.call_logs.update_one(
        {"_id": call_id},
        {"$set": {
            "status": "failed",
            "failure_reason": reason,
            "failed_at": datetime.datetime.now(timezone.utc)
        }}
    )

    logger.error(f"Call {call_id} marked as failed: {reason}")
 
    

