# app/call_handler.py

from app.db.client import get_db
from app.core.logger import logger
from app.utils.twilio_helper import initiate_twilio_call
from app.utils.ultravox_helper import get_ultravox_config, create_ultravox_call
from app.services.script_generator import generate_script_text
from bson import ObjectId
import datetime
from datetime import timezone

from app.utils.exotel_helper import *

def trigger_call(call_doc: dict):
    """
    Trigger a call based on the provided call document.

    This function:
    1. Fetches related data (candidate, job, project)
    2. Generates the script
    3. Creates an Ultravox call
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
        try:
            call_response=initiate_exotel_call(call_doc["phone_number"],call_doc["candidate_id"],call_doc["_id"])
            call_sid=call_response['call_sid']
            print("call_sid123333",call_sid)
        except Exception as e:
            print(f"error is {e}")
        if not call_sid:
            logger.error("Twilio failed to initiate call")
            mark_call_failed(call_doc["_id"], "Twilio API failure")
            return False

        # Step 7: Update call log with call_sid and ultravox_call_id
        # try:
        #     db.call_logs.update_one(
        #         {"_id": call_doc["_id"]},
        #         {"$set": {
        #             "call_sid": call_sid,
        #             "status": "initiated",  # Update status to initiated
        #             "started_at": datetime.datetime.now(timezone.utc)
        #         }}
        #     )
        # except Exception as e:
        #     print(f"Error updating DB: {e}")

        logger.info(f"Call initiated to {candidate['name']} | Twilio SID: {call_sid}")
        return True

        # # Step 2: Fetch the associated script template from the project
        # template_id = project.get("template_id")
        # if not template_id:
        #     logger.error("No template_id found in project")
        #     mark_call_failed(call_doc["_id"], "No template found")
        #     return False

        # template_doc = db.templates.find_one({"_id": ObjectId(template_id)})
        # if not template_doc:
        #     logger.error(f"Template with ID {template_id} not found")
        #     mark_call_failed(call_doc["_id"], "Template not found")
        #     return False

        # # Step 3: Render the prompt from template + data
        # template_str = template_doc["template"]
        # prompt = generate_script_text(candidate, job, template_str)
        # logger.info(f"Generated script prompt for {candidate['name']}")

        # # Step 4: Create config
        # ultravox_config = get_ultravox_config(prompt)
        # logger.info(f"Creating Ultravox call with payload: {ultravox_config}")

        # response = create_ultravox_call(ultravox_config)
        # logger.info(f"Response from Ultravox is: {response}")

        # if response is None:
        #     logger.error("Ultravox failed to create call")
        #     mark_call_failed(call_doc["_id"], "Ultravox API failure")
        #     return False

        # join_url = response.get('joinUrl')
        # ultravox_call_id = response.get('callId')

        # logger.info(f"JoinURL is: {join_url}")
        # logger.info(f"Call_Handler Ultravox ID: {ultravox_call_id}")

        # if not join_url:
        #     logger.error("Error: Failed to create Ultravox call")
        #     mark_call_failed(call_doc["_id"], "No join URL")
        #     return False
        
        # Step 6: Initiate Twilio outbound call
        # call_sid = initiate_twilio_call(join_url, call_doc["phone_number"])
        

    except Exception as e:
        logger.error(f"Error triggering call: {str(e)}")
        mark_call_failed(call_doc["_id"], f"Error: {str(e)}")
        return False


def mark_call_failed(call_id, reason="Unknown error"):
    """Mark a call as failed in the database"""
    db = get_db()

    db.call_logs.update_one(
        {"_id": call_id},
        {"$set": {
            "status": "failed",
            "failure_reason": reason,
            "failed_at": datetime.datetime.now(timezone.utc)
        }}
    )

    logger.error(f"Call {call_id} marked as failed: {reason}")