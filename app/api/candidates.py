# app/api/candidates.py

from fastapi import APIRouter, UploadFile, File, Depends, HTTPException

from app.constants import STATUS_SHORTLISTED
from app.core.security import get_current_user
from app.db.client import get_db
from app.utils.activity_logger import log_candidate_activity
from bson import ObjectId
import csv
from datetime import datetime, timezone
from io import StringIO

router = APIRouter()

@router.post("/projects/{job_id}/upload-candidates")
def upload_candidates(job_id: str, file: UploadFile = File(...), current_user: dict = Depends(get_current_user)):
    db = get_db()
    contents = file.file.read().decode("utf-8")
    reader = csv.DictReader(StringIO(contents))

    # Fetch job title
    job = db["jobs"].find_one({"_id": ObjectId(job_id)})
    job_title = job.get("job_title", "Unknown Role") if job else "Unknown Role"

    inserted = []
    for row in reader:
        if not row.get("name") or not row.get("email") or not row.get("phone_number"):
            continue

        doc = {
            "name": row["name"],
            "email": row["email"],
            "phone_number": row["phone_number"],
            "candidate_status":STATUS_SHORTLISTED,
            "job_id": job_id,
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
    return {"message": f"{len(inserted)} candidates uploaded", "candidate_ids": inserted}


@router.get("/candidates/{candidate_id}/history")
def get_candidate_history(candidate_id: str, db=Depends(get_db)):
    try:
        logs = db.candidate_activity_logs.find(
            {"candidate_id": candidate_id},
            {"_id": 0, "message": 1, "timestamp": 1}
        ).sort("timestamp", 1)

        history = [
            {
                "message": log["message"],
                "date": log["timestamp"].strftime("%Y-%m-%d %H:%M:%S")
            }
            for log in logs
        ]

        return {"candidate_id": candidate_id, "history": history}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/projects/{job_id}/candidates")
def get_candidates_by_job(job_id: str, db=Depends(get_db)):
    candidates = list(db["candidates"].find(
        {"job_id": job_id},
        {"_id": 1, "name": 1, "email": 1, "phone_number": 1, "candidate_status": 1, "uploaded_by": 1, "uploaded_at": 1}
    ))

    result = []
    for candidate in candidates:
        result.append({
            "candidate_id": str(candidate["_id"]),
            "name": candidate["name"],
            "email": candidate["email"],
            "phone_number": candidate["phone_number"],
            "candidate_status": candidate.get("candidate_status"),
            "uploaded_by": candidate.get("uploaded_by"),
            "uploaded_at": candidate.get("uploaded_at").strftime("%Y-%m-%d %H:%M:%S") if candidate.get("uploaded_at") else None
        })

    return {"job_id": job_id, "candidates": result}


@router.get("candidates/{candidate_id}")
def get_candidate(candidate_id: str, db=Depends(get_db)):
    candidate = db["candidates"].find_one({"_id": ObjectId(candidate_id)})

    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    return {
        "candidate_id": str(candidate["_id"]),
        "name": candidate.get("name"),
        "email": candidate.get("email"),
        "phone_number": candidate.get("phone_number"),
        "candidate_status": candidate.get("candidate_status"),
        "job_id": candidate.get("job_id"),
        "uploaded_by": candidate.get("uploaded_by"),
        "uploaded_at": candidate.get("uploaded_at").strftime("%Y-%m-%d %H:%M:%S") if candidate.get("uploaded_at") else None
    }
