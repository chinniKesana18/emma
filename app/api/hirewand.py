from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from datetime import datetime, timezone
from bson import ObjectId
from app.db.client import get_db
from app.core.logger import logger
from app.models.hirewand_model import HirewandPayload
from app.services.hirewand_services import HirewandIntegrationService
from app.core.hirewand_auth import validate_hirewand_bearer_token
from app.utils.hirewand_jd_parser import parse_and_create_job

router = APIRouter(
    prefix="/ats",
    tags=["hirewand"]
)




@router.post("/hirewand")
async def receive_hirewand_candidate(
        payload: HirewandPayload,
        background_tasks: BackgroundTasks,
        db=Depends(get_db),
        api_key: str = Depends(validate_hirewand_bearer_token)
):
    """
    Receive candidate data from Hirewand ATS and create complete project workflow
    """
    try:
        logger.info(f"Received Hirewand payload for pipeline {payload.pipelineid}{payload}")
        
        # Normalize and extract single email and phone for checking
        email = payload.email[0] if isinstance(payload.email, list) else payload.email
        phone = payload.phone[0] if isinstance(payload.phone, list) else payload.phone

        # Check for existing candidate in hirewand_data
        existing = db.hirewand_data.find_one({
            "pipelineid": payload.pipelineid,
            "email": email,
            "phone": phone,
            "name": payload.name
        })
        print("dbb",db)
        if not existing:
            db.hirewand_data.insert_one({
                **payload.model_dump(),
                "email": [email],   # Ensure consistent structure
                "phone": [phone],
                "received_at": datetime.now(timezone.utc)
            })
            logger.info("New candidate stored in hirewand_data")
        else:
            logger.info("Duplicate candidate — skipping MongoDB insertion")

        # Validate required fields
        if not payload.name or not payload.email or not payload.phone:
            raise HTTPException(
                status_code=400,
                detail="Missing required fields: name, email, or phone"
            )

        # Initialize service
        service = HirewandIntegrationService(db)

        # Step 1: Get or Create Project
        project_id, is_new_project = service.get_or_create_project(payload)
        
        if is_new_project:
            job_id = parse_and_create_job(payload, db, project_id)
            is_new_job = True
 
        else:
            # Step 2: Get or Create Job
            job_id, is_new_job = service.get_or_create_job(project_id, payload)

        # Step 3: Create Candidate (always create new candidate, but check for duplicates)
        candidate_id, is_new_candidate = service.create_candidate(job_id, project_id, payload)

        # Step 4: Update Project Status (only if new project)
        # service.update_project_status(project_id, job_id, is_new_project)
        service.update_project_status(project_id, job_id, is_new_project, candidate_id)

        # Determine response message based on what was created
        if is_new_project and is_new_job and is_new_candidate:
            message = "New project, job, and candidate created successfully"
        elif is_new_candidate:
            message = "New candidate added to existing pipeline"
        else:
            message = "Candidate already exists in the pipeline"

        # Optional: Schedule background task for immediate pre-screening (only for new candidates)
        if is_new_candidate:
            # background_tasks.add_task(schedule_immediate_prescreening, str(candidate_id))
            pass

        response_data = {
            "success": True,
            "message": message,
            "data": {
                "project_id": str(project_id),
                "job_id": str(job_id),
                "candidate_id": str(candidate_id),
                "hirewand_pipeline_id": payload.pipelineid,
                "candidate_name": payload.name,
                "status": "ready_for_prescreening" if is_new_candidate else "already_exists",
                "created": {
                    "project": is_new_project,
                    "job": is_new_job,
                    "candidate": is_new_candidate
                }
            }
        }

        logger.info(f"Successfully processed Hirewand candidate {payload.name}")
        return response_data

    except ValueError as e:
        logger.error(f"Validation error for Hirewand payload: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

    except Exception as e:
        logger.error(f"Error processing Hirewand candidate: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to process candidate: {str(e)}"
        )


@router.get("/status/{hirewand_pipeline_id}")
async def get_hirewand_pipeline_status(
        hirewand_pipeline_id: int,
        db=Depends(get_db)
):
    """
    Get status of candidates from a specific Hirewand pipeline
    """
    try:
        # Find all candidates from this pipeline
        candidates = list(db.candidates.find(
            {"hirewand_pipeline_id": hirewand_pipeline_id},
            {
                "name": 1, "email": 1, "candidate_status": 1,
                "uploaded_at": 1, "project_id": 1, "job_id": 1
            }
        ))

        if not candidates:
            raise HTTPException(
                status_code=404,
                detail=f"No candidates found for pipeline {hirewand_pipeline_id}"
            )

        # Get project info
        project = db.projects.find_one(
            {"hirewand_pipeline_id": hirewand_pipeline_id},
            {"project_name": 1, "status": 1, "created_at": 1}
        )

        return {
            "hirewand_pipeline_id": hirewand_pipeline_id,
            "project": {
                "id": str(project["_id"]) if project else None,
                "name": project["project_name"] if project else None,
                "status": project["status"] if project else None,
                "created_at": project["created_at"] if project else None
            },
            "candidates_count": len(candidates),
            "candidates": [
                {
                    "id": str(candidate["_id"]),
                    "name": candidate["name"],
                    "email": candidate["email"],
                    "status": candidate["candidate_status"],
                    "uploaded_at": candidate["uploaded_at"]
                }
                for candidate in candidates
            ]
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting Hirewand pipeline status: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


# Optional: Webhook for status updates back to Hirewand
@router.post("/webhook/status-update")
async def send_status_to_hirewand(
        candidate_id: str,
        new_status: str,
        db=Depends(get_db)
):
    """
    Send candidate status updates back to Hirewand
    This can be called when candidate status changes
    """
    try:
        candidate = db.candidates.find_one(
            {"_id": ObjectId(candidate_id)},
            {"name": 1, "hirewand_pipeline_id": 1, "candidate_status": 1}
        )

        if not candidate:
            raise HTTPException(status_code=404, detail="Candidate not found")

        # Here you would implement the actual webhook call to Hirewand
        # For now, just log the status update
        logger.info(
            f"Status update for Hirewand pipeline {candidate['hirewand_pipeline_id']}: "
            f"Candidate {candidate['name']} status changed to {new_status}"
        )

        return {
            "success": True,
            "message": "Status update sent to Hirewand",
            "candidate_id": candidate_id,
            "new_status": new_status
        }

    except Exception as e:
        logger.error(f"Error sending status to Hirewand: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))