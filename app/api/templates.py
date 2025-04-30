# app/api/templates.py

from fastapi import APIRouter, HTTPException, Depends
from bson import ObjectId
from datetime import datetime, timezone
from jinja2 import Template

from app.core.logger import logger
from app.db.client import get_db
from app.core.security import get_current_user
from app.models.schemas import TemplatePreviewRequest

router = APIRouter()


@router.post("/templates/create")
def create_template(data: dict, current_user: dict = Depends(get_current_user)):
    db = get_db()
    data["created_by"] = current_user["email"]
    data["created_at"] = datetime.now(timezone.utc)
    template_id = db.templates.insert_one(data).inserted_id
    return {"message": "Template created", "template_id": str(template_id)}


@router.get("/templates")
def list_templates():
    db = get_db()
    templates = list(db.templates.find({}, {"template": 0}))
    for t in templates:
        t["_id"] = str(t["_id"])
    return {"templates": templates}


@router.get("/templates/{template_id}")
def get_template(template_id: str):
    db = get_db()
    template = db.templates.find_one({"_id": ObjectId(template_id)})
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    template["_id"] = str(template["_id"])
    return template


@router.put("/templates/{template_id}")
def update_template(template_id: str, update_data: dict):
    db = get_db()
    result = db.templates.update_one(
        {"_id": ObjectId(template_id)},
        {"$set": {**update_data, "updated_at": datetime.now(timezone.utc)}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Template not updated")
    return {"message": "Template updated"}


@router.delete("/templates/{template_id}")
def delete_template(template_id: str):
    db = get_db()
    result = db.templates.delete_one({"_id": ObjectId(template_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Template not found or already deleted")
    return {"message": "Template deleted"}


@router.get("/templates/placeholders")
def get_template_placeholders():
    return {
        "placeholders": {
            "candidate_name": "Full name of the candidate",
            "candidate_email": "Email of the candidate",
            "candidate_qualification": "Highest qualification (optional)",
            "job_title": "Title of the job role",
            "job_description": "Main job summary or overview",
            "salary_range": "Expected salary range",
            "skills_required": "Comma-separated required skills",
            "qualification_required": "Required educational background",
            "certifications": "Optional certifications",
            "job_location": "Job location (city, country)",
            "job_shift": "Shift details",
            "company_name": "Name of the company",
            "company_description": "Overview of the company",
            "company_website": "Official company website",
            "why_join_us": "Reasons to join the company"
        }
    }

@router.post("/templates/preview")
def preview_template(data: TemplatePreviewRequest):
    fake_candidate = {
        "name": "Mohit Sharma",
        "email": "mohit@example.com",
        "qualification": "B.Tech in Computer Science"
    }
    fake_job = {
        "job_title": "Senior Backend Engineer",
        "job_description": "Responsible for building scalable backend APIs.",
        "salary_range": "12-18 LPA",
        "skills_required": "Python, FastAPI, PostgreSQL",
        "qualification_required": "Bachelor’s Degree in CS",
        "certifications": "AWS Certified Solutions Architect",
        "job_location": "Bangalore",
        "job_shift": "Day Shift",
        "company_name": "TechNova Solutions",
        "company_description": "A fast-growing SaaS company.",
        "company_website": "https://technova.ai",
        "why_join_us": "Work on impactful AI-driven projects"
    }

    try:
        template = Template(data.template)
        preview = template.render(
            candidate_name=fake_candidate["name"],
            candidate_first_name=fake_candidate["name"].split()[0],
            candidate_email=fake_candidate["email"],
            candidate_qualification=fake_candidate.get("qualification", "Not provided"),

            job_title=fake_job["job_title"],
            job_description=fake_job["job_description"],
            salary_range=fake_job.get("salary_range", "To be discussed"),
            skills_required=fake_job["skills_required"],
            qualification_required=fake_job["qualification_required"],
            certifications=fake_job.get("certifications", "N/A"),
            job_location=fake_job["job_location"],
            job_shift=fake_job["job_shift"],
            company_name=fake_job["company_name"],
            company_description=fake_job["company_description"],
            company_website=fake_job["company_website"],
            why_join_us=fake_job["why_join_us"]
        )
        return {"preview": preview}
    except Exception as e:
        logger.exception("Template rendering failed.")
        raise HTTPException(status_code=400, detail=str(e))