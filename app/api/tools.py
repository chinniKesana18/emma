# app/api/tools.py
from fastapi import APIRouter, HTTPException, Depends,Request,Query,Response,BackgroundTasks
from app.db.client import get_db
from app.core.logger import logger
from datetime import datetime,timezone,timedelta


from app.models.schemas import CallResponse
from app.utils.call_outcome import get_call_outcome, CallOutcomeEnum
from bson import ObjectId
from app.utils.voice_agent_helper import get_voice_agent_config, create_voice_agent_call
from app.services.script_generator import generate_script_text
from app.utils.helpers import mark_call_failed
from io import BytesIO
import requests
import os
from requests.auth import HTTPBasicAuth
from starlette.responses import StreamingResponse
from pydantic import BaseModel
from typing import List, Dict, Any,Optional
from pydantic import BaseModel, EmailStr
import re
import pytz

# Define IST timezone
ist = pytz.timezone("Asia/Kolkata")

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


@router.post("/calls/schedule-callback") 
async def schedule_callback(payload: dict, db=Depends(get_db)):
    logger.info(f"Schedule Callback Function called with Payload: {payload}")
    schedule_time = payload.get("schedule_time", "").lower()
    print("Original schedule_time:", schedule_time)

    now = datetime.now(ist)

    # Normalize input BEFORE condition checking
    normalized_time = (
        schedule_time.replace("half an hour", "0.5 hour")
                     .replace("half hour", "0.5 hour")
                     .replace("and half", ".5")
                     .replace("in ", "")
                     .replace("after ", "")
                     .replace("later", "")
                     .strip()
    )

    print("Normalized schedule_time:", normalized_time)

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


    elif any(x in normalized_time for x in ["hour", "minute"]):
        hours = 0
        minutes = 0

        hour_match = re.search(r"(\d+(?:\.\d+)?)\s*hour", normalized_time)
        if hour_match:
            raw_hours = float(hour_match.group(1))
            full_hours = int(raw_hours)
            fractional_minutes = int((raw_hours - full_hours) * 60)
            hours = full_hours
            minutes += fractional_minutes

        minute_match = re.search(r"(\d+)\s*minute", normalized_time)
        if minute_match:
            minutes += int(minute_match.group(1))

        if hours == 0 and minutes == 0:
            logger.warning(f"Could not parse duration from: {normalized_time}")
        else:
            new_time = now + timedelta(hours=hours, minutes=minutes)
            new_time_ist = new_time.astimezone(ist)
            full_dt_ist = new_time_ist.strftime("%Y-%m-%d %H:%M")
            payload["schedule_time"] = full_dt_ist
            print(f"Final Scheduled time (IST): {full_dt_ist}")

    else:
        logger.warning(f"Unrecognized schedule_time format: {schedule_time}")

    try:
        payload['createdAt'] = datetime.now(ist).strftime("%Y-%m-%d %H:%M")  # Store in IST
        result = db.schedule_callbacks.insert_one(payload)
        logger.info(f"Inserted document with id: {result.inserted_id}")
    except Exception as e:
        logger.error(f"Error inserting into DB: {e}")
        return {"status": "error", "message": str(e)}

    return {"status": "success", "inserted_id": str(result.inserted_id)}

@router.post("/calls/save_summary")
async def save_summary(payload: dict):
    logger.info(f"Save Summary Function called with Payload of: {payload}")
    ai_call_id = payload.get("callId")
    logger.info(f"Save Summary Called on voice agent id: {ai_call_id}")
    summary_text = payload.get("summary")

    if not ai_call_id or not summary_text:
        raise HTTPException(status_code=400, detail="Missing callId or conversationSummary")

    db = get_db()
    result = db.call_logs.update_one(
        {"ai_call_id": ai_call_id},
        {"$set": {
            "call_summary": summary_text,
            "updated_at": datetime.now(timezone.utc)
        }}
    )

    if result.modified_count == 0:
        logger.warning(f"No matching call log found for voice agent Call ID: {ai_call_id}")

    logger.info(f"Summary saved for voice agent Call ID: {ai_call_id}")
    return {"message": "Summary saved", "voice_agent_call_id": ai_call_id}

@router.post("/calls/store_uninterested_candidates")
async def store_uninterested_candidates(payload: dict):
    logger.info(f"Store Uninterested Candidates Function called with Payload of: {payload}")

    
    db = get_db()
    ai_call_id = payload.get("callId")
    candidate_id = payload.get("candidate_id")
    if not ai_call_id or not candidate_id:
        raise HTTPException(status_code=400, detail="Missing callId or candidate_id")
        
    result = db.call_logs.update_one(
        {"ai_call_id": ai_call_id},
        {"$set": {
            "status": "not_interested",
            "reason":"not_interested" ,
            "updated_at": datetime.now(timezone.utc)
        }}
    )

    candidate_result = db.candidates.update_one(
        {"_id": ObjectId(candidate_id)},
        {"$set": {
            "candidate_status": "pre-screening Completed",
            "reason": "not_interested",
            "updated_at": datetime.now(timezone.utc)
        }}
    )

    if result.modified_count == 0:
        logger.warning(f"No matching call log found for Call SID: {ai_call_id}")

    logger.info(f"Uninterested reason saved for Call SID: {ai_call_id}")
    return {"message": "Uninterested reason saved", "call_sid": ai_call_id}

@router.get("/connect_call")
async def connect_exotel_call( CustomField : str = Query(...),CallSid: str = Query(...)):
    db = get_db()
    print("CanID123",CustomField,type(CustomField))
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
    logger.info(f"Generated script prompt for {candidate['name']}: {prompt}...")  # Log first 100 chars
    
    # Step 4: Create config
    voice_agent_config = get_voice_agent_config(prompt)
    logger.info(f"Creating voice_agent call with payload:")
    
    response = create_voice_agent_call(voice_agent_config)
    logger.info(f"Response from voice_agent is: {response.get('callId')}")
    
    if response is None:
        logger.error("voice_agent failed to create call")
        mark_call_failed(candidate["_id"], "voice_agent API failure")
        return False

    join_url = response.get('joinUrl')
    ai_call_id = response.get('callId')

    logger.info(f"JoinURL is: {join_url}")
    logger.info(f"Call_Handler voice_agent ID: {ai_call_id}")

    if not join_url:
        logger.error("Error: Failed to create voice_agent call")
        mark_call_failed(candidate["_id"], "No join URL")
        return False
    
    print("voice_agent_call_id",ai_call_id)
    result = db.call_logs.update_one(
        {"call_sid": CallSid},
        {"$set": {"ai_call_id": ai_call_id}}
    )
    join_url = response.get("joinUrl")
    if not join_url:
        raise HTTPException(status_code=500, detail="joinUrl not found in response")
 
    return CallResponse(url=join_url)

@router.get("/recordings")
async def get_recording(recording_url: str = Query(...)):
    # Fetch the recording with your auth credentials
    api_key = os.getenv("EXOTEL_API_KEY")
    api_token = os.getenv("EXOTEL_API_TOKEN")
    
    # Stream the response directly from Exotel to client
    response = requests.get(
        recording_url,
        auth=HTTPBasicAuth(api_key, api_token),
        stream=True
    )
    print("234444",response)
    if response.status_code != 200:
        return Response(status_code=response.status_code)
    
    return StreamingResponse(
        response.iter_content(chunk_size=8192),
        media_type="audio/mpeg"
    )

@router.post("/verify-candidate")
async def verify_candidate(request: Request):
    db = get_db()
    try:
        data = await request.json()
        candidate_id = data.get("candidate_id")
        if not candidate_id:
            raise HTTPException(status_code=400, detail="Candidate ID is required")

        # Find candidate in EMMA's collection
        candidate = db.candidates.find_one({"_id": ObjectId(candidate_id)})
        if not candidate:
            raise HTTPException(status_code=404, detail="Candidate not found")

        return {"status": "success", "message": "Candidate found"}
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# class CandidateLWDUpdate(BaseModel):
#     candidate_id: str
#     candidate_lwd: Optional[str] = None 
#     onboarding_completion_date: Optional[str] = None  # optional
#     candidate_onboarding_status: Optional[str] = None  # optional

@router.post("/update_candidate_lwd")
async def update_candidate_lwd(req: Request):
    try:
        db = get_db()
        data = await req.json()
        candidate_id = data.get("candidate_id")
        print("updated 4", data)

        if not candidate_id:
            raise HTTPException(status_code=400, detail="candidate_id is required")

        update_fields = {}

        if data.get("candidate_lwd"):
            try:
                datetime.strptime(data["candidate_lwd"], "%Y-%m-%d")
                update_fields["candidate_lwd"] = data["candidate_lwd"]
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid format for candidate_lwd. Use YYYY-MM-DD.")

        if data.get("onboarding_completion_date"):
            try:
                datetime.strptime(data["onboarding_completion_date"], "%Y-%m-%d")
                update_fields["onboarding_completion_date"] = data["onboarding_completion_date"]
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid format for onboarding_completion_date. Use YYYY-MM-DD.")

        if data.get("candidate_onboarding_status"):
            update_fields["candidate_onboarding_status"] = data["candidate_onboarding_status"]

        if data.get("candidate_status"):
            update_fields["candidate_status"] = data["candidate_status"]

        if not update_fields:
            raise HTTPException(status_code=400, detail="No update fields provided")

        result = db.candidates.update_one(
            {"_id": ObjectId(candidate_id)},
            {"$set": update_fields}
        )

        if result.matched_count == 0:
            raise HTTPException(status_code=404, detail="Candidate not found in collection")

        return {
            "status": "success",
            "message": "Candidate updated successfully",
            "updated_fields": update_fields
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
          
@router.get("/{candidate_id}/full-profile")
async def get_candidate_full_profile(candidate_id: str):
    db = get_db()
    try:
        # Validate candidate_id format
        candidate_oid = ObjectId(candidate_id)
    except:
        raise HTTPException(status_code=400, detail="Invalid candidate ID format")

    pipeline = [
        # Stage 1: Match the candidate
        {
            "$match": {
                "_id": candidate_oid
            }
        },
        # Stage 2: Lookup the job
        {
            "$lookup": {
                "from": "jobs",
                "localField": "job_id",
                "foreignField": "_id",
                "as": "job"
            }
        },
        # Stage 3: Unwind the job array
        {
            "$unwind": {
                "path": "$job",
                "preserveNullAndEmptyArrays": True
            }
        },
        # Stage 4: Lookup the project
        {
            "$lookup": {
                "from": "projects",
                "localField": "job.project_id",
                "foreignField": "_id",
                "as": "project"
            }
        },
        # Stage 5: Unwind the project array
        {
            "$unwind": {
                "path": "$project",
                "preserveNullAndEmptyArrays": True
            }
        },
        # Stage 6: Project the final structure
        {
            "$project": {
                "_id": 0,
                "candidate": {
                    "_id": {"$toString": "$_id"},
                    "name": "$name",
                    "email": "$email",
                    "phone_number": "$phone_number",
                    "joining_date":"$joining_date",
                    "pofu_started_date":"$pofu_started_date",
                    "candidate_lwd": {
                        "$cond": {
                            "if": { "$ne": [ { "$type": "$candidate_lwd" }, "missing" ] },
                            "then": "$candidate_lwd",
                            "else": None
                        }
                    }
                },
                "job": {
                    "_id": {"$toString": "$job._id"},
                    "job_title": "$job.job_title",
                    "job_description": "$job.job_description",
                    "roles_and_responsibilities": "$job.roles_and_responsibilities",
                    "experience_required": "$job.experience_required",
                    "skills_required": "$job.skills_required",
                    "qualification_required": "$job.qualification_required",
                    "certifications": "$job.certifications",
                    "job_location": "$job.job_location",
                    "job_shift": "$job.job_shift",
                    "work_mode": "$job.work_mode",
                    "company_name": "$job.company_name",
                    "company_description": "$job.company_description",
                    "company_website": "$job.company_website",
                    "interview_process": "$job.interview_process",
                    "why_join_us": "$job.why_join_us"
                },
                "project": {
                    "$cond": {
                        "if": {"$eq": [{"$type": "$project"}, "object"]},
                        "then": {
                            "_id": {"$toString": "$project._id"},
                            "project_name": "$project.project_name",
                            "created_by": "$project.created_by",
                            "is_complete": "$project.is_complete",
                            # "is_campaign_launched": "$project.is_campaign_launched",
                            "created_at": "$project.created_at",
                            "recruiter_name": "$project.recruiter_name",
                            "updated_at": "$project.updated_at"
                        },
                        "else": None
                    }
                }
            }
        }
    ]

    try:
        result = list(db.candidates.aggregate(pipeline))
        
        if not result:
            raise HTTPException(status_code=404, detail="Candidate not found")
        
        return {
            "success": True,
            "data": result[0]
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    

