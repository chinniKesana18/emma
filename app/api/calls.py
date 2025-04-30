# app/api/calls.py
from fastapi import APIRouter, Depends, HTTPException
from bson import ObjectId
from app.db.client import get_db
from app.core.security import get_current_user
from app.services.call_handler import trigger_call
from _datetime import datetime, timezone

router = APIRouter()

@router.post("/call/start/{candidate_id}")
def start_call(candidate_id: str, current_user: dict = Depends(get_current_user)):
    db = get_db()
    candidate = db["candidates"].find_one({"_id": ObjectId(candidate_id)})
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    job = db["jobs"].find_one({"_id": ObjectId(candidate["job_id"])})
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    project = db["projects"].find_one({"job_id": str(candidate["job_id"])})

    call_doc = {
        "_id": ObjectId(),
        "candidate_id": str(candidate["_id"]),
        "job_id": str(candidate["job_id"]),
        "project_id": str(project["_id"]) if project else None,
        "status": "scheduled",
        "created_by": current_user["email"],
        "scheduled_at": datetime.now(timezone.utc),
        "created_at": datetime.now(timezone.utc),
        "phone_number": candidate["phone_number"]
    }

    trigger_call(call_doc)
    return {"message": "Call started", "call_id": str(call_doc["_id"])}


@router.get("/call-logs")
def get_call_logs(current_user: dict = Depends(get_current_user)):
    db = get_db()
    logs = list(db["call_logs"].find({"created_by": current_user["email"]}, {"_id": 0}))
    return {"logs": logs}
