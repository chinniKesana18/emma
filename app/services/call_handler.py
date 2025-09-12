# app/call_handler.py

from app.db.client import get_db
from app.core.logger import logger
from bson import ObjectId
from app.utils.exotel_helper import *
from datetime import timezone,datetime


def mark_call_failed(call_id, reason="Unknown error"):
    """Mark a call as failed in the database"""
    db = get_db()

    db.call_logs.update_one(
        {"_id": call_id},
        {"$set": {
            "status": "failed",
            "failure_reason": reason,
            "failed_at": datetime.now(timezone.utc)
 
        }}
    )

    logger.error(f"Call {call_id} marked as failed: {reason}")


def trigger_call(call_doc: dict):
    """
    Trigger a call based on the provided call document.

    This function:
    1. Fetches related data (candidate, job, project)
    2. Generates the script
    3. Creates an voice agent call
    4. Initiates a Twilio call
    5. Updates the call log
    """
    db = get_db()
    print("trigger calldocs",call_doc)
    try:
        # If call_doc is just an ID string, fetch the full document
        if isinstance(call_doc, str):
            call_doc = db.call_logs.find_one({"_id": call_doc})
            if not call_doc:
                logger.error(f"Call document with ID {call_doc} not found")
                return False

        # Step 1: Fetch candidate, job, and project
        candidate = db.candidates.find_one({"_id": ObjectId(call_doc["candidate_id"])})
        job = db.jobs.find_one({"_id": ObjectId(call_doc["job_id"])})
        project = db.projects.find_one({"_id": ObjectId(call_doc["project_id"])})
        if not candidate or not job or not project:
            logger.error("Invalid candidate, job, or project ID")
            mark_call_failed(call_doc["_id"], "Missing required data")
            return False
        call_sid=None
        try:
            call_response=initiate_exotel_call(call_doc["phone_number"],call_doc["candidate_id"],call_doc["_id"],call_doc["project_id"])
            call_sid=call_response['call_sid']
            print("call_sid123333",call_sid)
        except Exception as e:
            print(f"error is {e}")

        if not call_sid:
            logger.error("exotel failed to initiate call")
            db.candidates.update_one(
                {"_id": ObjectId(call_doc["candidate_id"])},
                {"$set": {"candidate_call_status": "Call Failed"}}
            )
            db.call_logs.update_one(
                {"_id": call_doc["_id"]},
                {"$set": {
                    "status": "failed",
                    "failure_reason": "Exotel call initiation failed",
                    "failed_at": datetime.now(timezone.utc)
                }}
            )
            # process_next_candidate_call(call_doc["candidate_id"], call_doc["project_id"])
            mark_call_failed(call_doc["_id"], "Twilio API failure")
            return False

        logger.info(f"Call initiated to {candidate['name']} | Twilio SID: {call_sid}")
        return True
    except Exception as e:
        logger.error(f"Error triggering call: {str(e)}")
        mark_call_failed(call_doc["_id"], f"Error: {str(e)}")
        return False

