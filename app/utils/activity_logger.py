# app/utils/activity_logger.py

from datetime import datetime
from typing import Optional


def log_candidate_activity(
    db,
    candidate_id: str,
    job_id: Optional[str],
    action_type: str,
    message: str,
    triggered_by: str,
    timestamp: Optional[datetime] = None,
    call_summary: Optional[str] = None,
    recording_url: Optional[str] = None
):
    log_entry = {
        "candidate_id": candidate_id,
        "job_id": job_id,
        "action_type": action_type,
        "message": message,
        "triggered_by": triggered_by,
        "timestamp": timestamp or datetime.now()
    }

    if call_summary:
        log_entry["call_summary"] = call_summary
    if recording_url:
        log_entry["recording_url"] = recording_url

    db.candidate_activity_logs.insert_one(log_entry)