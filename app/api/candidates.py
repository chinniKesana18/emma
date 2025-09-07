# app/api/candidates.py
from bson.errors import InvalidId
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, Query,Request
from app.core.security import get_current_user
from app.db.client import get_db
from app.utils.activity_logger import log_candidate_activity
import csv
from datetime import datetime, timezone
from io import StringIO
from bson import ObjectId
from typing import List, Optional
from enum import Enum
from app.constants import ( STATUS_SHORTLISTED, STATUS_REJECTED, STATUS_PS_PENDING, STATUS_PS_COMPLETED, STATUS_PS_NOT_COMPLETED,STATUS_RELEASED)
from app.services.connectorio import send_connectorio_email
import re
import os
import requests
import asyncio
import pytz
from bson import ObjectId

class CandidateStatus(str, Enum):
    SHORTLISTED = STATUS_SHORTLISTED
    REJECTED = STATUS_REJECTED
    PS_PENDING = STATUS_PS_PENDING
    PS_COMPLETED = STATUS_PS_COMPLETED
    PS_NOT_COMPLETED = STATUS_PS_NOT_COMPLETED
    OFFER_LETTER_RELEASED=STATUS_RELEASED

router = APIRouter()
save_directory = os.path.dirname(__file__)

file_path = os.path.join(save_directory, "invalid_candidates.csv")

## To Upload candidate
@router.post("/projects/{job_id}/upload-candidates")
def upload_candidates(job_id: str, file: UploadFile = File(...), current_user: dict = Depends(get_current_user)):
    db = get_db()
    # contents = file.file.read().decode("utf-8")
    # reader = csv.DictReader(StringIO(contents))

    contents = file.file.read().decode("utf-8-sig")
    reader = csv.DictReader(StringIO(contents))
    # Clean headers just in case
    reader.fieldnames = [fn.strip().lstrip("\ufeff") for fn in reader.fieldnames]
    file.file.close()


    try:
        job_object_id = ObjectId(job_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid ID format")

    # Fetch job and project_id
    job = db["jobs"].find_one({"_id": job_object_id})
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    project_id = job.get("project_id")
    if not project_id:
        raise HTTPException(status_code=400, detail="Job has no project_id")
    job_title = job.get("job_title", "Unknown Role")

    inserted = []
    invalid_rows = []
    for row in reader:
        if not row.get("name") or not row.get("email") or not row.get("phone_number"):
            print(f"Skipping incomplete row: {row}")
            row["error"] = "Missing required field{s)"
            invalid_rows.append(row)
            continue
        try:
            p_n = row["phone_number"]
            print(f"Initial Number provided {p_n}") 
            r_n = validate_and_refine_number(row["phone_number"])
            print(f"Refined number {r_n}")
        except ValueError as e:
            print(f"Skipping due to phone number error: {e}")
            row["error"] = str(e)
            invalid_rows.append(row)
            continue
        doc = {
            "name": row["name"],
            "email": row["email"],
            "phone_number": r_n,
            "skills": row["skills"] if row.get("skills") else "Not Available",
            "experience": row["experience"] if row.get("experience") else "Not Available",
            "candidate_status": STATUS_PS_PENDING,
            "job_id": job_object_id,
            "project_id": project_id,
            "uploaded_by": current_user["email"],
            "uploaded_at": datetime.now(timezone.utc)
        }
        _id = db["candidates"].insert_one(doc).inserted_id
        inserted.append(str(_id))

        # Log activity
        log_candidate_activity(
            db=db,
            candidate_id=str(_id),
            job_id=job_id,
            action_type="shortlisted",
            message=f"{current_user} shortlisted {row['name']} for {job_title}",
            triggered_by=current_user["email"]
        )

    if not inserted:
        raise HTTPException(status_code=400, detail="No valid candidate records uploaded.")
    if invalid_rows:
        with open(file_path, mode="w", newline='') as f:
            fieldnames = list(invalid_rows[0].keys())
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(invalid_rows)
        print(f"Invalid rows written to {file_path}")
    return {"message": f"{len(inserted)} candidates uploaded", "candidate_ids": inserted}

def validate_and_refine_number(phone_number):
    """
    Validates and refines the phone number.
    Adds '+91' if the number is a valid 10-digit Indian number.
    """
    refined_number = re.sub(r"[^\d+]", "", phone_number)  # Remove non-numeric characters

    if refined_number.startswith('+91') and len(refined_number) == 13:
        return refined_number
    elif len(refined_number) == 10 and refined_number.isdigit():
        return '+91' + refined_number
    elif len(refined_number) == 11 and refined_number.startswith('0'):
        refined_number = '+91' + refined_number[1:]
        return refined_number
    elif refined_number.startswith('91'):
        return '+' + refined_number
    elif len(refined_number) in range(8,16) and refined_number.isdigit():
        return refined_number
    else:
        raise ValueError("Invalid phone number. Please provide a valid 10-digit number or one starting with '+91'.")

@router.get("/candidates/{candidate_id}")
async def get_candidate(candidate_id: str, db=Depends(get_db)):
    try:
        candidate_obj_id = ObjectId(candidate_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid candidate_id format")

    # Fetch candidate information
    candidates = list(db.candidates.find({"_id": candidate_obj_id}))
    if not candidates:
        raise HTTPException(status_code=404, detail="No candidates found for this ID")

    candidate_data = candidates[0]
    candidate_data["_id"] = str(candidate_data["_id"])
    candidate_data["project_id"] = str(candidate_data["project_id"])
    if "job_id" in candidate_data:
        candidate_data["job_id"] = str(candidate_data["job_id"])

    # Check for future rescheduled callback
    now = datetime.now(timezone.utc)
    print("noww", now)
    future_callbacks = list(db.schedule_callbacks.find({"candidate_id": candidate_id}))
    print("future_callbacks", future_callbacks)
    reschedule_time = None
    for cb in future_callbacks:
        schedule_str = cb.get("schedule_time")
        try:
            ist_naive = datetime.strptime(schedule_str, "%Y-%m-%d %H:%M")            
            # Step 2: Convert IST naive to UTC aware
            ist_tz = pytz.timezone("Asia/Kolkata")
            ist_aware = ist_tz.localize(ist_naive)
            schedule_utc = ist_aware.astimezone(timezone.utc)
            if schedule_utc > now:
                reschedule_time = schedule_str
                break
        except Exception:
            continue
    print("reschedule_time", reschedule_time)
    if reschedule_time:
        candidate_data["reschedule_callback"] = True
        print("reschedule_time", reschedule_time)
        candidate_data["reschedule_time"] = reschedule_time
        return candidate_data  # ❗️Early return if reschedule found

    # Fetch call logs with call_summary for this candidate
    call_logs = list(db.call_logs.find(
        {"candidate_id": candidate_id},
        {"call_outcome": 1, "call_duration": 1, "recording_url": 1, "created_at": 1, "ultravox_call_id": 1, "_id": 1}
    ))

    # Convert ObjectId to string for each call log
    for call_log in call_logs:
        call_log["_id"] = str(call_log["_id"])
        if "created_at" in call_log and isinstance(call_log["created_at"], datetime):
            call_log["created_at"] = call_log["created_at"].isoformat()

    # Add call logs to candidate data
    candidate_data["call_logs"] = call_logs

    # Fetch call reports and convert to list
    call_reports = list(db.call_reports.find(
        {"candidate_id": candidate_id},
        {
            "_id": 0,
            "interest_level": 1,
            "education_background": 1,
            "professional_experience": 1,
            "years_experience": 1,
            "expected_ctc": 1,
            "current_ctc": 1,
            "shift_willingness": 1,
            "work_preference": 1,
            "avg_communication_score": 1,
            "score_justification": 1,
            "emma_suggestion": 1,
            "generated_at":1,
            "summary": 1
        }
    ))

    # Convert any ObjectId or datetime fields in call reports
    for report in call_reports:
        if "generated_at" in report and isinstance(report["generated_at"], datetime):
            report["generated_at"] = report["generated_at"].isoformat()

    # Add call reports to candidate data
    candidate_data["call_reports"] = call_reports
    print("candidate_data",candidate_data)
    return candidate_data

## Write your code here
@router.get("/projects/{project_id}/candidates")
async def get_candidates_by_project(
    project_id: str,
    db=Depends(get_db),

    page: int = Query(1, ge=1),
    limit: int = Query(10, le=30),
    candidate_status: Optional[List[CandidateStatus]] = Query(None)
):
    projection = {
        "_id": 1, "name": 1, "email": 1, "phone_number": 1,
        "candidate_status": 1, "job_id": 1
    }
    skip = (page - 1) * limit

    filters = []
    try:
        object_id = ObjectId(project_id)
        filters.append({"project_id": object_id})
    except Exception:
        pass

    filters.append({"project_id": project_id})
    project_found = False
    for f in filters:
        if db.candidates.count_documents(f) > 0:
            project_filter = f
            project_found = True
            break

    if not project_found:
        raise HTTPException(status_code=404, detail="Candidate not found for this project")

    if candidate_status:
        project_filter["candidate_status"] = {"$in": candidate_status}

    total_candidates = db.candidates.count_documents(project_filter)
    if total_candidates == 0:
        raise HTTPException(status_code=404, detail="Candidate not found for this candidate_status")

    candidate_list = list(
        db.candidates.find(project_filter, projection).skip(skip).limit(limit)
    )
    candidates = []
    for c in candidate_list:
        job_id = c.get("job_id")
        job_title = None
        if job_id:
            job = db.jobs.find_one({"_id": job_id}, {"job_title": 1})
            job_title = job["job_title"] if job else None

        candidates.append({
            "id": str(c["_id"]),
            "candidate_name": c.get("name"),
            "email": c.get("email"),
            "candidate_status": c.get("candidate_status"),
            "phone_number": c.get("phone_number"),
            "job_id": str(job_id) if job_id else None,
            "job_title": job_title
        })

    return {
        "page": page,
        "page_limit": limit,
        "total_candidates": total_candidates,
        "candidates": candidates
    }

# Updating candidate status 
@router.patch("/candidates/{candidate_id}/status-update")
def update_candidate_status(
    candidate_id: str,
    db=Depends(get_db),
    modify_status: Optional[List[CandidateStatus]] = Query(None)
):
    try:
        obj_id = ObjectId(candidate_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid candidate_id")

    if modify_status and len(modify_status) > 0:
        candidate_status_str = modify_status[0].value
    else:
        candidate_status_str = None

    candidate = db.candidates.find_one({"_id": obj_id})
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    status = candidate.get("candidate_status")
    candidate_email = candidate.get("email")
    candidate_name = candidate.get("name")
    job_id = candidate.get("job_id")
    job_title = "your applied position"
    candidate_phone_number = candidate.get("phone_number")
    pipeline_id = candidate.get("hirewand_pipeline_id")
    project_id = candidate.get("project_id")
    campaign_id = str(project_id)
    
    if job_id:
        job_data = db.jobs.find_one({"_id": ObjectId(job_id)})
        if job_data:
            job_title = job_data.get("job_title", job_title)
        
    profile_url = f"https://emmahire.quiky.io/campaigns/{campaign_id}/candidates/{candidate_id}/info"
    hirewand_url = "https://www.hirewand.com/public/emmastatus"

    if candidate_status_str:
        update_data = {"candidate_status": candidate_status_str}
        ist = pytz.timezone("Asia/Kolkata")
        now_ist = datetime.now(ist)

        # Shortlisted
        if candidate_status_str == "Shortlisted":
            update_data["interview_schedule_Initiation"] = now_ist
            subject = "Interview Shortlist Confirmation"
            body = f"Hi <strong>{candidate_name}</strong>,<br><br>Congratulations on being shortlisted for the role of <strong>{job_title}</strong>!<br><br>We're excited to move forward with your application. Our team will be reaching out to you soon with the next steps in the interview process.<br><br>Best regards,<br><strong>Emma Recruitment Team</strong>"
            recipients = [candidate_email]
            
            try:
                asyncio.run(send_connectorio_email(subject, body, recipients))
                print(f"Email successfully sent to {candidate_email}")
            except Exception as e:
                print(f"Failed to send email: {str(e)}")

            # Call initiate call scheduler
            try:
                response = requests.post(
                    "https://emmascheduler.quiky.io/initiate_call",
                    json={"candidate_id": candidate_id},
                    timeout=10
                )
                response.raise_for_status()
            except requests.RequestException as e:
                print(f"Error calling initiate-stage-call endpoint: {str(e)}")

        # Rejected
        elif candidate_status_str == "Rejected":
            update_data["rejected_at"] = now_ist

        # Offer Letter Released
        elif candidate_status_str == "offer_letter_released":
            update_data["pofu_status"] = "started"
            update_data["pofu_started_date"] = now_ist

            try:
                response = requests.post(
                    "https://pofu.kodefast.com/initiate-stage-call",
                    json={"candidate_id": candidate_id, "phone_number": candidate_phone_number},
                    timeout=10
                )
                response.raise_for_status()
            except requests.RequestException as e:
                print(f"Error calling initiate-stage-call endpoint: {str(e)}")

        # Send to hirewand (common for Shortlisted and Rejected)
        if pipeline_id and candidate_status_str in ["Shortlisted", "Rejected"]:
            hirewand_payload = {
                "candidate_status": candidate_status_str,
                "url": profile_url,
                "pipelineid": pipeline_id,
                "accountid": 1105
            }
            try:
                response = requests.post(hirewand_url, json=hirewand_payload, timeout=10)
                response.raise_for_status()
                print("Hirewand response:", response.json())
            except requests.RequestException as e:
                print(f"Error sending to hirewand: {str(e)}")

        # Save updates to DB (this should be outside all the conditionals but inside candidate_status_str check)
        db.candidates.update_one({"_id": obj_id}, {"$set": update_data})

    return {"Initial_status": status, "Modified_status": candidate_status_str}

#pofu related endpoints
# @router.get("/candidate_pofu")
# async def candidate_pofu(db=Depends(get_db)):
#     """
#     Get all candidates with POFU status 'started'
#     Returns:
#         List of candidates with their id, name, email, and POFU details
#     """
#     try:
#         # Get all candidates with pofu_status = "started"
#         cursor = db.candidates.find({"pofu_status": "started"})
        
#         # Convert cursor to list
#         candidates = list(cursor)
        
#         if not candidates:
#             return {
#                 "status": "success",
#                 "message": "No candidates with POFU status 'started' found",
#                 "count": 0,
#                 "data": []
#             }
        
#         # Format the response data
#         result = []
#         for candidate in candidates:
#             result.append({
#                 "id": str(candidate["_id"]),
#                 "name": candidate.get("name", "Not Available"),
#                 "email": candidate.get("email", "Not Available"),
#                 "pofu_status": candidate.get("pofu_status"),
#                 "pofu_started_date": candidate.get("pofu_started_date"),
#                 "joining_date": candidate.get("joining_date", "Not Available")
#             })
        
#         return {
#             "status": "success",
#             "count": len(result),
#             "data": result
#         }
        
#     except Exception as e:
#         raise HTTPException(
#             status_code=500,
#             detail=f"Error fetching candidates: {str(e)}"
#         )
