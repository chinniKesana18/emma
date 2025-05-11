
from fastapi import APIRouter, Depends, HTTPException, status

from app.db.client import get_db
from app.models.report_model import CandidateReport
from app.services.reports_generator import _find_call_id_by_uuid, _fetch_user_segments, _generate_report

# ---------------------------------------------------------------------------
# FastAPI router
# ---------------------------------------------------------------------------
router = APIRouter(prefix="/reports", tags=["Reports"])


@router.post("/{ultravox_call_id}", response_model=CandidateReport)

def create_report(ultravox_call_id: str, db=Depends(get_db)):
    """Generate & persist a candidate report for the specified call.

    Fallback logic:
    1. Try call_logs → fastest.
    2. If missing (legacy data), search call_transcripts for the same UUID.
    """
    call_log = db.call_logs.find_one({"ultravox_call_id": ultravox_call_id}, {"_id": 1})

    if call_log:
        call_id = call_log["_id"]
    else:
        # Legacy edge‑case: transcripts exist but stub document not created
        call_id = _find_call_id_by_uuid(ultravox_call_id, db)
        if not call_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Call log not found")

    segments = _fetch_user_segments(call_id, db)
    if not segments:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No user transcript found")

    report = _generate_report(segments)

    db.call_reports.update_one(
        {"call_id": call_id},
        {"$set": report.model_dump(), "$setOnInsert": {"call_id": call_id}},
        upsert=True,
    )

    return report

# Migration note:
# db.call_reports.createIndex({"call_id": 1}, {"unique": true})
