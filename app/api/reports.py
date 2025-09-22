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
from fastapi.responses import StreamingResponse
import csv,io
from bson import ObjectId
 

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
                "ai_call_id": 1,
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
                           if k not in ["call_id", "ai_call_id", "created_at"]}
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
        existing_report = db.call_reports.find_one({"ai_call_id": call_id})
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


# @router.post("/projects/{project_id}/export-reports")
# async def export_reports_by_project(project_id: str, db=Depends(get_db)):
#     """
#     Export all call reports for a given project_id into CSV.
#     Steps:
#       1. Find all candidates for the project.
#       2. Find all call_reports for those candidates.
#       3. Export into CSV with candidate + emma details.
#     """
#     try:
#         # Step 1: Find candidates under this project
#         candidates = list(db.candidates.find({"project_id": ObjectId(project_id)}, {"_id": 1}))
#         candidate_ids = [str(c["_id"]) for c in candidates]

#         if not candidate_ids:
#             return {
#                 "status": "failed",
#                 "message": f"No candidates found for project_id {project_id}"
#             }

#         # Step 2: Find call reports for these candidates
#         call_reports = list(db.call_reports.find({"candidate_id": {"$in": candidate_ids}}))
#         if not call_reports:
#             return {
#                 "status": "failed",
#                 "message": f"No call reports found for candidates under project_id {project_id}"
#             }

#         # Step 3: Prepare rows
#         rows = []
#         for report in call_reports:
#             doc = convert_objectid_to_str(report)

#             candidate_id = doc.get("candidate_id")
#             candidate_doc = None
#             if candidate_id:
#                 candidate_doc = db.candidates.find_one({"_id": ObjectId(candidate_id)})

#             emma = doc.get("emma_suggestion", {})
#             fit_decision = emma.get("fit_decision")
#             reasoning_list = emma.get("reasoning", [])

#             row = {
#                 "candidate_name": None,
#                 "candidate_phone_number": None,
#                 "candidate_email": None,
#                 "candidate_status": None,
#                 "emma_suggestion": "Fit for Role" if fit_decision == "Fit for Role" else "Not Fit for Role",
#                 "emma_reasoning": " | ".join(reasoning_list) if reasoning_list else None,
#                 "interest_level": doc.get("interest_level"),
#                 "education_background": doc.get("education_background"),
#                 "professional_experience": doc.get("professional_experience"),
#                 "years_experience": doc.get("years_experience"),
#                 "expected_ctc": doc.get("expected_ctc"),
#                 "current_ctc": doc.get("current_ctc"),
#                 "shift_willingness": doc.get("shift_willingness"),
#                 "work_preference": doc.get("work_preference"),
#                 "avg_communication_score": doc.get("avg_communication_score"),
#                 "score_justification": doc.get("score_justification"),
#                 "generated_at": doc.get("created_at"),
#                 "call_summary": doc.get("call_summary"),
#             }

#             if candidate_doc:
#                 candidate_doc = convert_objectid_to_str(candidate_doc)
#                 row.update({
#                     "candidate_name": candidate_doc.get("name"),
#                     "candidate_phone_number": candidate_doc.get("phone_number"),
#                     "candidate_email": candidate_doc.get("email"),
#                     "candidate_status": candidate_doc.get("candidate_status"),
#                 })

#             rows.append(row)

#         # Step 4: Generate CSV
#         fieldnames = [
#             "candidate_name",
#             "candidate_phone_number",
#             "candidate_email",
#             "candidate_status",
#             "emma_suggestion",
#             "emma_reasoning",
#             "interest_level",
#             "education_background",
#             "professional_experience",
#             "years_experience",
#             "expected_ctc",
#             "current_ctc",
#             "shift_willingness",
#             "work_preference",
#             "avg_communication_score",
#             "score_justification",
#             "generated_at",
#             "call_summary",
#         ]

#         output = io.StringIO()
#         writer = csv.DictWriter(output, fieldnames=fieldnames)
#         writer.writeheader()
#         writer.writerows(rows)
#         output.seek(0)

#         return StreamingResponse(
#             output,
#             media_type="text/csv",
#             headers={
#                 "Content-Disposition": f"attachment; filename=project_{project_id}_reports.csv"
#             }
#         )

#     except Exception as e:
#         raise HTTPException(status_code=500, detail=str(e))



def clean_value(val):
    return "--" if val == "Not Disclosed" else val

@router.post("/projects/{project_id}/export-reports")
async def export_reports_by_project(project_id: str, db=Depends(get_db)):
    """
    Export candidate reports for a given project_id into CSV.
    Includes:
      - All candidates (even without reports)
      - Candidate details + call_log status
      - Emma fields only if pre-screening is complete
    """
    try:
        # Step 1: Get all candidates
        candidates = list(db.candidates.find({"project_id": ObjectId(project_id)}))
        if not candidates:
            return {"status": "failed", "message": f"No candidates found for project_id {project_id}"}

        rows = []
        for candidate in candidates:
            candidate_id = str(candidate["_id"])
            candidate_doc = convert_objectid_to_str(candidate)

            # Step 2: Get latest call_log for candidate
            call_log = db.call_logs.find_one(
                {"candidate_id": candidate_id, "project_id": project_id},
                sort=[("created_at", -1)]
            )
            print("call_log",call_log)
            # Step 3: Get call_report if exists
            report = db.call_reports.find_one({"candidate_id": candidate_id})
            report_doc = convert_objectid_to_str(report) if report else {}

            # Step 4: Build row
            row = {
                "name": candidate_doc.get("name"),
                "phone_number": candidate_doc.get("phone_number"),
                "email": candidate_doc.get("email"),
                "candidate_status": candidate_doc.get("candidate_status"),
                "call_log_status": call_log.get("status") if call_log else None,
                "reason_for_pending": call_log.get("exe_status") if (call_log and call_log.get("status") != "completed") else None

            }

            # Add report fields only if available and pre-screening done
            if (
                report_doc 
                and candidate_doc.get("candidate_status") == "Pre-Screening Completed"
            ):
                emma = report_doc.get("emma_suggestion", {})
                fit_decision = emma.get("fit_decision")
                reasoning_list = emma.get("reasoning", [])

                row.update({
                    "emma_suggestion": "Fit for Role" if fit_decision == "Fit for Role" else "Not Fit for Role",
                    "emma_reasoning": " | ".join(reasoning_list) if reasoning_list else None,
                    "interest_level": clean_value(report_doc.get("interest_level")),
                    "education_background": clean_value(report_doc.get("education_background")),
                    "professional_experience": clean_value(report_doc.get("professional_experience")),
                    "years_experience": clean_value(report_doc.get("years_experience")),
                    "expected_ctc": clean_value(report_doc.get("expected_ctc")),
                    "current_ctc": clean_value(report_doc.get("current_ctc")),
                    "shift_willingness": clean_value(report_doc.get("shift_willingness")),
                    "work_preference": clean_value(report_doc.get("work_preference")),
                    "avg_communication_score": clean_value(report_doc.get("avg_communication_score")),
                    "score_justification": clean_value(report_doc.get("score_justification")),
                    "generated_at": clean_value(report_doc.get("created_at")),
                    "call_summary": clean_value(report_doc.get("call_summary")),
                })
            else:
                # leave Emma/report fields empty if no report or pre-screening pending
                row.update({
                    "emma_suggestion": None,
                    "emma_reasoning": None,
                    "interest_level": None,
                    "education_background": None,
                    "professional_experience": None,
                    "years_experience": None,
                    "expected_ctc": None,
                    "current_ctc": None,
                    "shift_willingness": None,
                    "work_preference": None,
                    "avg_communication_score": None,
                    "score_justification": None,
                    "generated_at": None,
                    "call_summary": None,
                })

            rows.append(row)

        # Step 5: CSV export
        fieldnames = [
            "name",
            "phone_number",
            "email",
            "candidate_status",
            "call_log_status",       # <-- added
            "reason_for_pending",
            "emma_suggestion",
            "emma_reasoning",
            "interest_level",
            "education_background",
            "professional_experience",
            "years_experience",
            "expected_ctc",
            "current_ctc",
            "shift_willingness",
            "work_preference",
            "avg_communication_score",
            "score_justification",
            "generated_at",
            "call_summary",
        ]

        # output = io.StringIO()
        # writer = csv.DictWriter(output, fieldnames=fieldnames)
        # writer.writeheader()
        # writer.writerows(rows)
        # output.seek(0)

        # return StreamingResponse(
        #     output,
        #     media_type="text/csv",
        #     headers={"Content-Disposition": f"attachment; filename=project_{project_id}_reports.csv"}
        # )

        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

        csv_data = output.getvalue().encode("utf-8-sig")  # <-- add BOM
        output = io.BytesIO(csv_data)  # switch to BytesIO

        return StreamingResponse(
            output,
            media_type="text/csv; charset=utf-8",
            # headers={"Content-Disposition": f"attachment; filename=project_{project_id}_reports.csv"}
            headers={"Content-Disposition": f"attachment; filename=project_{project_id}_reports.csv",
         "Content-Type": "text/csv; charset=utf-8"}
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
