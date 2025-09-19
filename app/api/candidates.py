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
        {"attempt_count": 1, "duration": 1, "recording_url": 1, "created_at": 1, "ai_call_id": 1, "_id": 1}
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
    candidate_status: Optional[List[str]] = Query(None),
    interest_level: Optional[str] = Query(None),
    years_experience: Optional[str] = Query(None),
    current_ctc: Optional[str] = Query(None),
    communication_score: Optional[float] = Query(None)
):
    print(f"🚀 DEBUG: Starting API call with parameters:")
    print(f"   - project_id: {project_id}")
    print(f"   - page: {page}, limit: {limit}")
    print(f"   - candidate_status: {candidate_status}")
    print(f"   - interest_level: {interest_level}")
    print(f"   - years_experience: {years_experience}")
    print(f"   - current_ctc: {current_ctc}")
    print(f"   - communication_score: {communication_score}")
    
    skip = (page - 1) * limit
    print(f"📄 DEBUG: Pagination - skip: {skip}, limit: {limit}")

    # ---- build project_id filter (support ObjectId and string) ----
    filters = []
    try:
        oid = ObjectId(project_id)
        filters.append({"project_id": oid})
        print(f"🔑 DEBUG: Added ObjectId filter: {{'project_id': {oid}}}")
    except Exception as e:
        print(f"❌ DEBUG: Failed to create ObjectId: {e}")
    
    filters.append({"project_id": project_id})
    print(f"🔑 DEBUG: Added string filter: {{'project_id': '{project_id}'}}")
    print(f"🔑 DEBUG: All filters to test: {filters}")

    # pick the working filter (exists in candidates)
    project_filter = None
    for i, f in enumerate(filters):
        count = db.candidates.count_documents(f)
        print(f"🔍 DEBUG: Filter {i+1} {f} found {count} candidates")
        if count > 0:
            project_filter = f
            print(f"✅ DEBUG: Selected working filter: {project_filter}")
            break

    if not project_filter:
        print("❌ DEBUG: No candidates found for any filter")
        raise HTTPException(status_code=404, detail="No candidates found for this project")

    # Get sample candidates to see what we're working with
    sample_candidates = list(db.candidates.find(project_filter).limit(3))
    print(f"🔍 DEBUG: Sample candidates found: {len(sample_candidates)}")
    for i, candidate in enumerate(sample_candidates):
        print(f"   Candidate {i+1}: id={candidate.get('_id')}, name={candidate.get('name')}, status={candidate.get('candidate_status')}")

    # include candidate_status filter if provided
    original_project_filter = project_filter.copy()
    if candidate_status:
        project_filter["candidate_status"] = {"$in": candidate_status}
        print(f"📊 DEBUG: Added candidate_status filter: {project_filter}")
        
        # Check how many candidates match after status filter
        status_count = db.candidates.count_documents(project_filter)
        print(f"📊 DEBUG: After status filter, found {status_count} candidates")
    else:
        print("📊 DEBUG: No candidate_status filter applied")

    # ---- Check call_reports collection ----
    print(f"\n🔍 DEBUG: Checking call_reports collection...")
    
    # Get sample candidate IDs to check call records
    sample_candidate_ids = [str(c["_id"]) for c in sample_candidates]
    print(f"🔍 DEBUG: Sample candidate IDs: {sample_candidate_ids}")
    
    for cand_id in sample_candidate_ids[:2]:  # Check first 2
        call_records = list(db.call_reports.find({"candidate_id": cand_id}))
        print(f"📞 DEBUG: Candidate {cand_id} has {len(call_records)} call records")
        for j, record in enumerate(call_records):
            print(f"   Record {j+1}: interest_level={record.get('interest_level')}, years_exp={record.get('years_experience')}, ctc={record.get('current_ctc')}, comm_score={record.get('avg_communication_score')}")

    # Check if there are any call records with the requested interest_level
    if interest_level:
        interest_count = db.call_reports.count_documents({"interest_level": interest_level})
        print(f"📞 DEBUG: Total call records with interest_level '{interest_level}': {interest_count}")
        
        # Show some examples
        interest_samples = list(db.call_reports.find({"interest_level": interest_level}).limit(3))
        print(f"📞 DEBUG: Sample call records with interest_level '{interest_level}':")
        for i, record in enumerate(interest_samples):
            print(f"   Record {i+1}: candidate_id={record.get('candidate_id')}, interest_level={record.get('interest_level')}")

    # ---- aggregation pipeline ----
    print(f"\n🔧 DEBUG: Building aggregation pipeline...")
    
    pipeline = [
        # Step 1: Match candidates by project_id and candidate_status
        {"$match": project_filter},
        
        # Step 2: Lookup call_reports for each candidate
        {
            "$lookup": {
                "from": "call_reports",
                "let": {"cand_id": {"$toString": "$_id"}},
                "pipeline": [
                    {"$match": {"$expr": {"$eq": ["$candidate_id", "$$cand_id"]}}}
                ],
                "as": "call_records"
            }
        },
        
        # Step 3: Add a field to determine if candidate has call records
        {
            "$addFields": {
                "has_call_records": {"$gt": [{"$size": "$call_records"}, 0]},
                "call_record": {"$arrayElemAt": ["$call_records", 0]}  # Get first call record
            }
        }
    ]

    print(f"🔧 DEBUG: Initial pipeline steps: {len(pipeline)}")
    print(f"🔧 DEBUG: Match filter: {project_filter}")

    # Test pipeline so far
    test_pipeline = pipeline.copy()
    test_results = list(db.candidates.aggregate(test_pipeline + [{"$limit": 3}]))
    print(f"🔧 DEBUG: After lookup, got {len(test_results)} candidates")
    for i, result in enumerate(test_results):
        call_records_count = len(result.get("call_records", []))
        has_records = result.get("has_call_records", False)
        call_record = result.get("call_record", {})
        print(f"   Candidate {i+1}: name={result.get('name')}, call_records_count={call_records_count}, has_records={has_records}")
        if call_record:
            print(f"      Call record: interest={call_record.get('interest_level')}, exp={call_record.get('years_experience')}")

    # ---- Apply call_record filters only if any are provided ----
    call_match_conditions = []
    
    if interest_level:
        call_match_conditions.append({"call_record.interest_level": interest_level})
        print(f"🎯 DEBUG: Added interest_level filter: call_record.interest_level = '{interest_level}'")
    if years_experience:
        call_match_conditions.append({"call_record.years_experience": years_experience})
        print(f"🎯 DEBUG: Added years_experience filter: call_record.years_experience = '{years_experience}'")
    if current_ctc:
        call_match_conditions.append({"call_record.current_ctc": current_ctc})
        print(f"🎯 DEBUG: Added current_ctc filter: call_record.current_ctc = '{current_ctc}'")
    if communication_score is not None:
        call_match_conditions.append({"call_record.avg_communication_score": communication_score})
        print(f"🎯 DEBUG: Added communication_score filter: call_record.avg_communication_score = {communication_score}")

    print(f"🎯 DEBUG: Total call_match_conditions: {len(call_match_conditions)}")
    print(f"🎯 DEBUG: Call match conditions: {call_match_conditions}")

    # If any call record filters are provided, apply them
    if call_match_conditions:
        match_filter = {
            "$and": [
                {"has_call_records": True},  # Must have call records
                {"$and": call_match_conditions}  # Must match all call record filters
            ]
        }
        pipeline.append({"$match": match_filter})
        print(f"🎯 DEBUG: Added call record match filter: {match_filter}")
        
        # Test after call record filters
        test_results_after_filter = list(db.candidates.aggregate(pipeline + [{"$limit": 10}]))
        print(f"🎯 DEBUG: After call record filters, got {len(test_results_after_filter)} candidates")
        for i, result in enumerate(test_results_after_filter):
            call_record = result.get("call_record", {})
            print(f"   Filtered candidate {i+1}: name={result.get('name')}, interest={call_record.get('interest_level')}")
    else:
        print("🎯 DEBUG: No call record filters applied")

    # ---- Get total count before pagination ----
    print(f"\n📊 DEBUG: Getting total count...")
    count_pipeline = pipeline + [{"$count": "total"}]
    print(f"📊 DEBUG: Count pipeline length: {len(count_pipeline)}")
    
    count_result = list(db.candidates.aggregate(count_pipeline))
    total_candidates = count_result[0]["total"] if count_result else 0
    print(f"📊 DEBUG: Total candidates after all filters: {total_candidates}")
    print(f"📊 DEBUG: Count result: {count_result}")

    # ---- Add pagination and projection ----
    pipeline.extend([
        {"$skip": skip},
        {"$limit": limit},
        {"$project": {
            "_id": 1,
            "name": 1,
            "email": 1,
            "phone_number": 1,
            "candidate_status": 1,
            "job_id": 1,
            "call_record.interest_level": 1,
            "call_record.years_experience": 1,
            "call_record.current_ctc": 1,
            "call_record.avg_communication_score": 1
        }}
    ])

    print(f"📄 DEBUG: Final pipeline length: {len(pipeline)}")
    print(f"📄 DEBUG: Running final aggregation...")

    candidate_list = list(db.candidates.aggregate(pipeline))
    print(f"📋 DEBUG: Final candidate list length: {len(candidate_list)}")

    # ---- Format response ----
    candidates = []
    print(f"🔧 DEBUG: Formatting response...")
    
    for i, c in enumerate(candidate_list):
        print(f"🔧 DEBUG: Processing candidate {i+1}: {c.get('name')}")
        
        job_id = c.get("job_id")
        job_title = None
        if job_id:
            job = db.jobs.find_one({"_id": job_id}, {"job_title": 1})
            job_title = job["job_title"] if job else None
            print(f"   Job lookup: job_id={job_id}, job_title={job_title}")

        call_rec = c.get("call_record") or {}
        print(f"   Call record: {call_rec}")
        
        candidate_data = {
            "id": str(c["_id"]),
            "candidate_name": c.get("name"),
            "email": c.get("email"),
            "candidate_status": c.get("candidate_status"),
            "phone_number": c.get("phone_number"),
            "job_id": str(job_id) if job_id else None,
            "job_title": job_title,
            "interest_level": call_rec.get("interest_level"),
            "years_experience": call_rec.get("years_experience"),
            "current_ctc": call_rec.get("current_ctc"),
            "avg_communication_score": call_rec.get("avg_communication_score"),
        }
        candidates.append(candidate_data)
        print(f"   Final candidate data: {candidate_data}")

    final_response = {
        "page": page,
        "page_limit": limit,
        "total_candidates": total_candidates,
        "candidates": candidates
    }
    
    print(f"🎉 DEBUG: Final response: page={page}, limit={limit}, total={total_candidates}, candidates_count={len(candidates)}")
    print(f"🎉 DEBUG: Returning response...")
    
    return final_response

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
