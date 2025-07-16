# app/api/reports.py

from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import Optional
from app.core.logger import logger
from app.core.security import get_current_user
from app.db.client import get_db
from app.models.report_model import CandidateReport, ReportRequest, ReportResponse
from app.services.report_service import ReportService
from app.services.exceptions import (
    CallNotFoundException,
    TranscriptNotFoundException,
    ReportGenerationException
)
from app.utils.helpers import convert_objectid_to_str
from app.services.reports_generator import *

router = APIRouter(prefix="/reports", tags=["Reports"])



@router.get("/", response_model=list[ReportResponse])
def list_reports(
        limit: int = Query(10, ge=1, le=100, description="Number of reports to return"),
        offset: int = Query(0, ge=0, description="Number of reports to skip"),
        current_user: dict = Depends(get_current_user),
        db=Depends(get_db)
):
    """
    List recent reports with pagination.

    Args:
        limit: Maximum number of reports to return (1-100)
        offset: Number of reports to skip for pagination
        current_user: Current authenticated user (dependency injection)
        db: Database dependency injection

    Returns:
        List[ReportResponse]: List of recent reports
    """
    logger.info(f"Report list request from user: {current_user.get('email', 'unknown')}")
    logger.info(f"Listing reports with limit={limit}, offset={offset}")

    try:
        # Find reports with pagination
        cursor = db.call_reports.find(
            {},
            {
                "_id": 0,
                "call_id": 1,
                "ultravox_call_id": 1,
                "interest_level": 1,
                "professional_experience": 1,
                "avg_communication_score": 1,
                "score_justification": 1,
                "created_at": 1,
                "metadata": 1
            }
        ).sort("created_at", -1).skip(offset).limit(limit)

        reports = []
        for report_doc in cursor:
            # Convert to response format
            report_dict = {k: v for k, v in report_doc.items()
                           if k not in ["call_id", "ultravox_call_id", "created_at"]}
            metadata = report_dict.pop("metadata", {})

            try:
                report = CandidateReport(**report_dict)
                reports.append(ReportResponse(report=report, metadata=metadata))
            except Exception as e:
                logger.warning(f"Failed to parse report: {e}")
                continue

        logger.info(f"Retrieved {len(reports)} reports")

        return reports

    except Exception as e:
        logger.error(f"Error listing reports: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list reports: {str(e)}"
        )


@router.get("/stats/summary")
def get_report_statistics(
        current_user: dict = Depends(get_current_user),
        db=Depends(get_db)
):
    """
    Get summary statistics about reports.

    Args:
        current_user: Current authenticated user (dependency injection)
        db: Database dependency injection

    Returns:
        dict: Report statistics
    """
    logger.info(f"Report statistics request from user: {current_user.get('email', 'unknown')}")

    try:
        # Get basic counts
        total_reports = db.call_reports.count_documents({})

        # Get interest level distribution
        interest_pipeline = [
            {"$group": {"_id": "$interest_level", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}}
        ]
        interest_distribution = list(db.call_reports.aggregate(interest_pipeline))

        # Get average communication score
        avg_score_pipeline = [
            {"$group": {"_id": None, "avg_score": {"$avg": "$avg_communication_score"}}}
        ]
        avg_score_result = list(db.call_reports.aggregate(avg_score_pipeline))
        avg_communication_score = round(avg_score_result[0]["avg_score"], 2) if avg_score_result else 0

        # Get experience distribution
        experience_pipeline = [
            {"$group": {"_id": "$professional_experience", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}}
        ]
        experience_distribution = list(db.call_reports.aggregate(experience_pipeline))

        statistics = {
            "total_reports": total_reports,
            "average_communication_score": avg_communication_score,
            "interest_level_distribution": interest_distribution,
            "experience_distribution": experience_distribution,
            "generated_at": f"{logger.info('Statistics generated')}"
        }

        logger.info(f"Generated report statistics: {total_reports} total reports")

        return statistics

    except Exception as e:
        logger.error(f"Error generating report statistics: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate statistics: {str(e)}"
        )
    


#srinivas return endpoints

#create the reports by user using call ids
@router.post("/calls/generate-report")
async def generate_report_endpoint(call_id: str,db=Depends(get_db)):
    """Endpoint to manually trigger report generation."""
    try:
        existing_report = db.call_reports.find_one({"ultravox_id": call_id})
        print("existing_report",existing_report)
        doc = convert_objectid_to_str(existing_report)
        if doc:
            return {
                "status": "success",
                "report": doc
            }
        # Step 2: Generate report if it does not exist
        report = await generate_report_from_transcript(call_id, db)
        if report:
            return {"status": "success", "report": report}
        else:
            return {"status": "failed", "message": "Could not generate report"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

#Get reports by users candidate id
@router.get("/calls/{candidate_id}")
def get_reports_by_candidate(candidate_id:str,db=Depends(get_db)):
    reports = list(db.call_reports.find({"candidate_id": candidate_id}, {"_id": 0}))
    return reports