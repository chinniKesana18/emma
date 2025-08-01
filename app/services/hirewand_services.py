from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from datetime import datetime, timezone
from bson import ObjectId
import re
from typing import List, Optional

from app.db.client import get_db
from app.models.hirewand_model import HirewandPayload
from app.core.logger import logger
from app.constants import STATUS_DRAFT, STATUS_READY, STATUS_PS_PENDING
import bson
from app.tasks.call_tasks import start_campaign

class HirewandIntegrationService:
    """Service class to handle Hirewand integration logic"""

    def __init__(self, db):
        self.db = db

    def get_default_template_id(self) -> Optional[ObjectId]:
        """Get the default template for Hirewand integrations"""
        # You can create a specific template for Hirewand or use existing default
        template = self.db.templates.find_one({"name": "Hirewand Default Template"})
        if template:
            return template["_id"]

        # Fallback to any available template
        fallback = self.db.templates.find_one({})
        return fallback["_id"] if fallback else None

    def normalize_phone_number(self, phone: str) -> str:
        """Normalize phone number format"""
        # Remove all non-digit characters except +
        clean_phone = re.sub(r"[^\d+]", "", phone)

        # Add +91 for Indian numbers if needed
        if clean_phone.startswith('+91') and len(clean_phone) == 13:
            return clean_phone
        elif len(clean_phone) == 10 and clean_phone.isdigit():
            return '+91' + clean_phone
        elif clean_phone.startswith('91') and len(clean_phone) == 12:
            return '+' + clean_phone

        return clean_phone

    def validate_email(self, email: str) -> bool:
        """Basic email validation"""
        email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return re.match(email_pattern, email) is not None

    def get_or_create_project(self, payload: HirewandPayload) -> tuple[ObjectId, bool]:
        """Get existing project or create new one for Hirewand pipeline"""
        # Check if project already exists for this pipeline
        existing_project = self.db.projects.find_one(
            {"ats_jobid": payload.jobid}
        )

        if existing_project:
            logger.info(f"Found existing project {existing_project['_id']} for ats_jobid {payload.jobid}")
            return existing_project["_id"], False

        # Create new project
        template_id = self.get_default_template_id()

        project_doc = {
            "project_name": f"Hirewand Job {payload.jobid}",
            "recruiter_name": "Hirewand ATS",
            "notes": f"Auto-created from Hirewand pipeline {payload.pipelineid}",
            "template_id": template_id,
            "created_by": "hirewand",
            "status": STATUS_DRAFT,
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
            "integration_source": "hirewand",
            "voice":  "Mark",
            "temperature":"0.2",
            "ats_pipeline_id": payload.pipelineid,
            "account_id":payload.accountid,
            "ats_jobid":payload.jobid

        }

        result = self.db.projects.insert_one(project_doc)
        logger.info(f"Created new project {result.inserted_id} for Hirewand pipeline {payload.pipelineid}")
        return result.inserted_id, True  # (project_id, is_new)

    def get_or_create_job(self, project_id: ObjectId, payload: HirewandPayload) -> tuple[ObjectId, bool]:
        """Get existing job or create new one for Hirewand pipeline"""
        # Check if job already exists for this pipeline
        existing_job = self.db.jobs.find_one(
            {"ats_jobid": payload.jobid}
        )

        if existing_job:
            logger.info(f"Found existing job {existing_job['_id']} for ats_jobid {payload.jobid}")
            return existing_job["_id"], False

    def check_duplicate_candidate(self, payload: HirewandPayload) -> Optional[ObjectId]:
        """Check if candidate already exists using pipelineid (unique per candidate)"""
        existing_candidate = self.db.candidates.find_one({
            "hirewand_pipeline_id": payload.pipelineid
        })

        if existing_candidate:
            logger.info(f"Duplicate candidate found with pipelineid {payload.pipelineid} → {existing_candidate['_id']}")
            return existing_candidate["_id"]

        return None

    def create_candidate(self, job_id: ObjectId, project_id: ObjectId, payload: HirewandPayload) -> tuple[
        ObjectId, bool]:
        """Create candidate from Hirewand payload if not exists (using unique pipelineid)"""

        # Check for duplicate candidate by pipelineid (now globally unique)
        existing_candidate_id = self.check_duplicate_candidate(payload)
        if existing_candidate_id:
            return existing_candidate_id, False

        # Extract primary email and phone
        primary_email = payload.email[0] if payload.email else "no-email@hirewand.integration"
        primary_phone = payload.phone[0] if payload.phone else None
        if primary_phone:
            primary_phone = self.normalize_phone_number(primary_phone)

        # Validate email format
        if not self.validate_email(primary_email):
            raise ValueError(f"Invalid email format: {primary_email}")

        candidate_doc = {
            "name": payload.name,
            "email": primary_email,
            "phone_number": primary_phone,
            "skills": ", ".join(payload.skills) if payload.skills else "As per resume",
            "experience": f"{payload.experience} months" if payload.experience else "Not specified",
            "candidate_status": STATUS_PS_PENDING,
            "job_id": job_id,
            "project_id": project_id,
            "uploaded_by": "hirewand@integration.system",
            "uploaded_at": datetime.now(timezone.utc),
            "integration_source": "hirewand",
            "hirewand_pipeline_id": payload.pipelineid,
            "ats_jobid": payload.jobid,
            "alternate_emails": payload.email[1:] if len(payload.email) > 1 else [],
            "alternate_phones": [self.normalize_phone_number(p) for p in payload.phone[1:]] if len(
                payload.phone) > 1 else []
        }

        result = self.db.candidates.insert_one(candidate_doc)
        logger.info(f"Created new candidate {result.inserted_id} for ats_jobid {payload.jobid}")
        return result.inserted_id, True

    def update_project_status(self, project_id: ObjectId, job_id: ObjectId, is_new_project: bool,
                              candidate_id: Optional[ObjectId] = None):
        """Update project status to 'ready' for new projects and optionally add candidate to campaign for existing ones."""

        update_data = {
            "job_id": job_id,
            "updated_at": datetime.now(timezone.utc)
        }

        if is_new_project:
            update_data["status"] = STATUS_READY

        self.db.projects.update_one(
            {"_id": project_id},
            {"$set": update_data}
        )

        logger.info(f"Updated project {project_id} with job_id {job_id} | new_project={is_new_project}")

        if not is_new_project and candidate_id:
            self.handle_new_candidate_in_active_campaign(project_id, candidate_id)

    # def handle_new_candidate_in_active_campaign(self, project_id: ObjectId, candidate_id: ObjectId) -> str:
    #     """Add new candidate to active campaign"""
    #     # Get current campaign info
    #     project = self.db.projects.find_one({"_id": ObjectId(project_id)})
    #     print("Database name:", self.db.name)
    #     print("Collection name:", self.db.call_logs.name)
    #     print(project)
    #     if project.get("status") == "in_progress":
    #         campaign_id = project.get("campaign_id")
    #         candidate = self.db.candidates.find_one({"_id": candidate_id})
            
    #         if not candidate:
    #             logger.warning(f"Candidate {candidate_id} not found for active campaign")
    #             return "candidate_not_found"

    #         # Create call log for new candidate
    #         call_doc = {
    #             "_id": str(bson.ObjectId()),
    #             "candidate_id":str(candidate_id),
    #             "job_id": str(project["job_id"]),
    #             "project_id": str(project_id),
    #             "campaign_id": campaign_id,
    #             "status": "scheduled",  # Will be picked up by campaign
    #             "created_by": "hirewand@integration.system",
    #             "scheduled_at": datetime.now(timezone.utc),
    #             "created_at": datetime.now(timezone.utc),
    #             "phone_number": candidate["phone_number"],
    #             "candidate_name": candidate["name"],
    #             "attempt_count": 0,
    #             "added_during_campaign": True  # Flag for tracking
    #         }
            
    #         res=self.db.call_logs.insert_one(call_doc)
    #         print(res)
    #         # Update project statistics
    #         self.db.projects.update_one(
    #             {"_id": ObjectId(project_id)},
    #             {
    #                 "$inc": {"total_candidates": 1},
    #                 "$set": {"updated_at": datetime.now(timezone.utc)}
    #             }
    #         )
    #         logger.info(f"Added new candidate {candidate_id} to active campaign {campaign_id}")
    #         return "added_to_active_campaign"
        
    #     return "project_not_active"

    # def handle_new_candidate_in_active_campaign(self, project_id: ObjectId, candidate_id: ObjectId) -> str:
    #     """Add new candidate to in_progress or completed project"""
    #     project = self.db.projects.find_one({"_id": ObjectId(project_id)})
    #
    #     if not project:
    #         return "project_not_found"
    #
    #     status = project.get("status")
    #     if status not in ["in_progress", "completed"]:
    #         return "project_not_eligible"
    #
    #     candidate = self.db.candidates.find_one({"_id": candidate_id})
    #     if not candidate:
    #         logger.warning(f"Candidate {candidate_id} not found for campaign")
    #         return "candidate_not_found"
    #
    #     # Create call log
    #     call_doc = {
    #         "_id": str(bson.ObjectId()),
    #         "candidate_id": str(candidate_id),
    #         "job_id": str(project["job_id"]),
    #         "project_id": str(project_id),
    #         "campaign_id": project.get("campaign_id"),
    #         "status": "scheduled",
    #         "created_by": "hirewand@integration.system",
    #         "scheduled_at": datetime.now(timezone.utc),
    #         "created_at": datetime.now(timezone.utc),
    #         "phone_number": candidate["phone_number"],
    #         "candidate_name": candidate["name"],
    #         "attempt_count": 0,
    #         "added_during_campaign": True
    #     }
    #
    #     self.db.call_logs.insert_one(call_doc)
    #
    #     # Update stats
    #     self.db.projects.update_one(
    #         {"_id": ObjectId(project_id)},
    #         {
    #             "$inc": {"total_candidates": 1},
    #             "$set": {"updated_at": datetime.now(timezone.utc)}
    #         }
    #     )
    #
    #     logger.info(f"Added candidate {candidate_id} to project {project_id} ({status})")
    #
    #     if status == "completed":
    #         start_campaign(str(project_id))  # Trigger function only for completed
    #
    #     return "added_to_" + status

    def handle_new_candidate_in_active_campaign(self, project_id: ObjectId, candidate_id: ObjectId) -> str:
        """Add new candidate to in_progress or completed project and log scheduled call."""

        # Fetch project
        project = self.db.projects.find_one({"_id": ObjectId(project_id)})
        if not project:
            logger.warning(f"Project {project_id} not found")
            return "project_not_found"

        status = project.get("status")
        if status not in ["in_progress", "completed"]:
            logger.info(f"Project {project_id} not eligible for campaign update (status: {status})")
            return "project_not_eligible"

        # Fetch candidate
        candidate = self.db.candidates.find_one({"_id": candidate_id})
        if not candidate:
            logger.warning(f"Candidate {candidate_id} not found for active campaign")
            return "candidate_not_found"

        campaign_id = project.get("campaign_id")
        if not campaign_id:
            logger.warning(f"No campaign_id found for project {project_id}")
            return "campaign_id_missing"

        # Create call log
        call_doc = {
            "_id": str(bson.ObjectId()),
            "candidate_id": str(candidate_id),
            "job_id": str(project["job_id"]),
            "project_id": str(project_id),
            "campaign_id": campaign_id,
            "status": "scheduled",
            "created_by": "hirewand@integration.system",
            "scheduled_at": datetime.now(timezone.utc),
            "created_at": datetime.now(timezone.utc),
            "phone_number": candidate["phone_number"],
            "candidate_name": candidate["name"],
            "attempt_count": 0,
            "added_during_campaign": True
        }

        self.db.call_logs.insert_one(call_doc)

        # Update project stats
        self.db.projects.update_one(
            {"_id": ObjectId(project_id)},
            {
                "$inc": {"total_candidates": 1},
                "$set": {"updated_at": datetime.now(timezone.utc)}
            }
        )

        logger.info(
            f"Candidate {candidate_id} added to campaign {campaign_id} under project {project_id} (status: {status})")

        # Trigger campaign only if project is completed
        if status == "completed":
            logger.info(f"Triggering campaign restart for project {project_id}")
            start_campaign(str(project_id))

        return f"added_to_{status}"
