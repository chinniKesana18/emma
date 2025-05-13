from fastapi import APIRouter, Depends, HTTPException
from bson import ObjectId
from datetime import datetime, timezone
import bson

from app.constants import STATUS_READY, STATUS_IN_PROGRESS, STATUS_DRAFT
from app.models.schemas import ProjectCreate, JobDescription, ProjectDetailResponse, JobSummary, TemplateFull, \
    ProjectUpdate, ProjectListResponse, ProjectSummary

from app.core.security import get_current_user, require_role
from app.db.client import get_db
from app.services.call_handler import trigger_call

#from worker.tasks.call_tasks import make_call_task

router = APIRouter(
    prefix="/projects",
    tags=["Projects"]
)

# Admin-only: Create Project

@router.post("/create")
def create_project(data: ProjectCreate, current_user: dict = Depends(require_role(["Admin"]))):
    db = get_db()

    # Validate template_id if provided
    template_id = None
    if data.template_id:
        try:
            template_id = ObjectId(data.template_id)
            template = db["templates"].find_one({"_id": template_id})
            if not template:
                raise HTTPException(status_code=404, detail="Template not found")
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid template ID format")

    project = {
        "project_name": data.project_name,
        "recruiter_name": data.recruiter_name,
        "notes": data.notes,
        "template_id": template_id,
        "created_by": current_user["email"],
        "status": STATUS_DRAFT,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc)
    }

    project_id = db["projects"].insert_one(project).inserted_id
    return {"project_id": str(project_id)}


# -------------------------
# Add Job to Project
# -------------------------
@router.post("/{project_id}/jobs")
def add_job(project_id: str, job: JobDescription, current_user: dict = Depends(get_current_user)):
    db = get_db()

    # Convert project_id to ObjectId once
    project_object_id = ObjectId(project_id)

    project = db["projects"].find_one({"_id": project_object_id, "created_by": current_user["email"]})
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.get("status") in [STATUS_READY, STATUS_IN_PROGRESS]:
        raise HTTPException(status_code=400, detail="Job already added or campaign already launched")

    job_payload = job.model_dump()
    # Store project_id as ObjectId in jobs collection
    job_payload["project_id"] = project_object_id
    job_payload["created_at"] = datetime.now(timezone.utc)

    job_id = db["jobs"].insert_one(job_payload).inserted_id

    db["projects"].update_one(
        {"_id": project_object_id},
        {"$set": {
            # Store job_id as ObjectId in projects collection
            "job_id": job_id,
            "status": STATUS_READY,
            "updated_at": datetime.now(timezone.utc)
        }}
    )

    # Only convert to string when returning to client
    return {"message": "Job added to project successfully", "job_id": str(job_id)}


# -------------------------
# List All Projects of Current User
# -------------------------
@router.get("/list", response_model=ProjectListResponse)
def list_projects(current_user: dict = Depends(get_current_user)):
    db = get_db()
    projects = list(
        db["projects"].find(
            {"created_by": current_user["email"]},
            {"_id": 1, "project_name": 1, "status": 1, "created_at": 1}
        )
    )

    response_projects = []
    for project in projects:
        response_projects.append(ProjectSummary(
            project_id=str(project["_id"]),
            project_name=project["project_name"],
            status=project.get("status", STATUS_DRAFT),
            created_at=project["created_at"]
        ))

    return ProjectListResponse(projects=response_projects)




@router.get("/{project_id}", response_model=ProjectDetailResponse)
def get_project_by_id(project_id: str, current_user: dict = Depends(get_current_user)):
    db = get_db()

    project = db["projects"].find_one({"_id": ObjectId(project_id)})
    if not project:
        raise HTTPException(status_code=404, detail="Project not found or access denied")

    # Job summary
    job_summary = None
    if project.get("job_id"):
        job = db["jobs"].find_one({"_id": ObjectId(project["job_id"])})
        if job:
            job_summary = JobSummary(
                job_id=str(job["_id"]),
                job_title=job["job_title"]
            )

    # Template summary
    template_full = None
    if project.get("template_id"):
        template = db["templates"].find_one({"_id": ObjectId(project["template_id"])})
        if template:
            template_full = TemplateFull(
                template_id=str(template["_id"]),
                name=template["name"],
                description=template.get("description"),
                template=template["template"]
            )


    return ProjectDetailResponse(
        project_id=str(project["_id"]),
        project_name=project["project_name"],
        recruiter_email=project.get("recruiter_email"),
        recruiter_name=project.get("recruiter_name"),
        notes=project.get("notes"),
        status=project["status"],
        created_at=project["created_at"],
        job=job_summary,
        template=template_full
    )



@router.put("/{project_id}/edit")
def update_project(project_id: str, update_data: ProjectUpdate, current_user: dict = Depends(require_role(["Admin"]))):
    db = get_db()

    update_payload = {k: v for k, v in update_data.model_dump().items() if v is not None}
    update_payload["updated_at"] = datetime.now(timezone.utc)

    result = db["projects"].update_one(
        {"_id": ObjectId(project_id)},
        {"$set": update_payload}
    )

    if result.modified_count == 0:
        raise HTTPException(status_code=400, detail="Project not updated")

    return {"message": "Project updated successfully"}




@router.delete("/{project_id}")
def delete_project(project_id: str, current_user: dict = Depends(require_role(["Admin"]))):
    db = get_db()

    result = db["projects"].delete_one({"_id": ObjectId(project_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Project not found or already deleted")

    return {"message": "Project deleted successfully"}



# @router.post("/{project_id}/start-campaign")
# def start_campaign(project_id: str, current_user: dict = Depends(get_current_user)):
#     db = get_db()
#
#     project = db["projects"].find_one({"_id": ObjectId(project_id)})
#     if not project:
#         raise HTTPException(status_code=404, detail="Project not found")
#
#     if project.get("status") == STATUS_IN_PROGRESS:
#         raise HTTPException(status_code=400, detail="Campaign already launched")
#
#     if not project.get("job_id"):
#         raise HTTPException(status_code=400, detail="No job added to this project yet")
#
#     candidates = list(db["candidates"].find({"job_id": project["job_id"]}))
#     if not candidates:
#         raise HTTPException(status_code=400, detail="No candidates found for this job")
#
#     for candidate in candidates:
#         call_doc = {
#             "_id": str(bson.ObjectId()),
#             "candidate_id": str(candidate["_id"]),
#             "job_id": str(project["job_id"]),
#             "project_id": str(project["_id"]),
#             "status": "scheduled",
#             "created_by": current_user["email"],
#             "scheduled_at": datetime.now(timezone.utc),
#             "created_at": datetime.now(timezone.utc),
#             "phone_number": candidate["phone_number"],
#             "candidate_name": candidate["name"]
#         }
#         trigger_call(call_doc)
#
#     db["projects"].update_one(
#         {"_id": ObjectId(project_id)},
#         {"$set": {
#             "status": STATUS_IN_PROGRESS,
#             "updated_at": datetime.now(timezone.utc)
#         }}
#     )
#
#     return {
#         "message": f"Campaign launched. {len(candidates)} candidates will be contacted.",
#         "job_id": str(project["job_id"]),
#         "project_status": STATUS_IN_PROGRESS
#     }
