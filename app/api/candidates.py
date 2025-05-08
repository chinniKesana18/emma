# app/api/candidates.py
from bson.errors import InvalidId
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, Query
from app.constants import STATUS_SHORTLISTED
from app.core.security import get_current_user
from app.db.client import get_db
from app.utils.activity_logger import log_candidate_activity
import csv
from datetime import datetime, timezone
from io import StringIO
from bson import ObjectId

router = APIRouter()



## To Upload candidate
@router.post("/projects/{job_id}/upload-candidates")
def upload_candidates(job_id: str, file: UploadFile = File(...), current_user: dict = Depends(get_current_user)):
    db = get_db()
    contents = file.file.read().decode("utf-8")
    reader = csv.DictReader(StringIO(contents))
    file.file.close()  # Close the file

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
    for row in reader:
        if not row.get("name") or not row.get("email") or not row.get("phone_number"):
            continue

        doc = {
            "name": row["name"],
            "email": row["email"],
            "phone_number": row["phone_number"],
            "candidate_status": STATUS_SHORTLISTED,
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
    return {"message": f"{len(inserted)} candidates uploaded", "candidate_ids": inserted}




##
@router.get("/candidates/{candidate_id}")
async def get_candidate(candidate_id: str, db=Depends(get_db)):
    pass


## Write your code here
@router.get("/projects/{project_id}/candidates")
async def get_candidates_by_project(project_id: str, db=Depends(get_db)):
    pass
