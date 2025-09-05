from bson import ObjectId
import datetime
from datetime import timezone
from app.db.client import get_db
from app.core.logger import logger
import os
import json
import requests
import httpx
import time
from requests.auth import HTTPBasicAuth
from dotenv import load_dotenv
load_dotenv()
import xml.etree.ElementTree as ET
from app.services.reports_generator import *
import pytz
import asyncio
from datetime import datetime, timezone,timedelta
from app.tasks.call_tasks import process_next_candidate_call

ULTRAVOX_API_KEY = os.getenv("ULTRAVOX_API_KEY")

MAX_RETRIES = 2  
IST = pytz.timezone("Asia/Kolkata") 

def convert_objectid_to_str(document):
    if isinstance(document, dict):
        for key, value in document.items():
            if isinstance(value, ObjectId):
                document[key] = str(value)
            elif isinstance(value, dict):
                document[key] = convert_objectid_to_str(value)
    return document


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




async def get_final_ultravox_status(ai_call_id: str, retries=5, delay=5):
    """Poll Ultravox until call has a final endReason or retries exhausted."""
    ultravox_url = f"https://api.ultravox.ai/api/calls/{ai_call_id}"

    for attempt in range(retries):
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                ultravox_url,
                headers={"X-API-Key": ULTRAVOX_API_KEY},
                timeout=10.0
            )
        resp.raise_for_status()
        data = resp.json()
        print("data from uvx",data)
        end_reason = data.get("endReason")
        joined = data.get("joined")
        ended = data.get("ended")

        # ✅ Finalized case
        if end_reason is not None and ended is not None:
            if end_reason in ["hangup", "agent_hangup"] and joined is not None:
                return "completed", "Pre-Screening Completed"
            else:
                return "Disconnected", "Pre-Screening Pending"

        # ⏳ Still in-progress, wait and retry
        await asyncio.sleep(delay)

    # 😕 Timeout - treat as failed
    return "Disconnected", "Pre-Screening Pending"


#webhook background which changes status of calls from ultravox and initiate a call to the next candidate in the campaign 
async def verify_with_ultravox_and_update(db, call_doc, exotel_status):
    """Runs in background: check Ultravox, update call + candidate status, handle retries."""
    exotel_call_sid = call_doc["call_sid"]
    candidate_id = call_doc.get("candidate_id")
    project_id = call_doc.get("project_id")
    ai_call_id = call_doc.get("ai_call_id")

    final_status = None
    candidate_status = "Pre-Screening Pending"
    print("send reqent to the uvx")
    # 🔎 Ultravox verification if Exotel says "completed"
    if exotel_status == "completed":
        if not ai_call_id:
            # no AI call -> automatically fail
            final_status = "Disconnected"
            candidate_status = "Pre-Screening Pending"
            print("no ai call id")
        else:
            try:
                final_status, candidate_status = await get_final_ultravox_status(ai_call_id)
                print("final status is",final_status)
                print("candidate status is",candidate_status)
            except Exception as e:
                logger.error(f"[WEBHOOK] Ultravox check failed for call {ai_call_id}: {e}")
    else:
        # Exotel itself says failed
        final_status = "Disconnected"
        candidate_status = "Pre-Screening Pending"
        
    # Update call log
    db.call_logs.update_one(
        {"call_sid": exotel_call_sid},
        {"$set": {"status": final_status, "ended_at": datetime.now(timezone.utc)}},
    )
    print("final status is fromm uvx",final_status)
    print("candidate status is from uvx",candidate_status)
    # Update candidate
    if candidate_id:
        db.candidates.update_one(
            {"_id": ObjectId(candidate_id)},
            {"$set": {"candidate_status": candidate_status}},
        )

    # Handle retry/reschedule if failed ----->resheduled logic is on hold for now
    # if final_status == "failed" and candidate_id:
    #     last_callback = db.schedule_callbacks.find_one(
    #         {"call_sid": exotel_call_sid}, sort=[("schedule_time", -1)]
    #     )
    #     attempt_count = last_callback.get("attempt_count", 0) if last_callback else 0

    #     if attempt_count < MAX_RETRIES:
    #         reschedule_time = datetime.now(IST) + timedelta(minutes=15)
    #         schedule_time_str = reschedule_time.strftime("%Y-%m-%d %H:%M")

    #         db.schedule_callbacks.insert_one({
    #             "candidate_id": candidate_id,
    #             "schedule_time": schedule_time_str,
    #             "call_sid": exotel_call_sid,
    #             "attempt_count": attempt_count + 1
    #         })

    #         db.call_logs.update_one(
    #             {"call_sid": exotel_call_sid},
    #             {"$push": {
    #                 "events": {
    #                     "event_type": "reschedule",
    #                     "attempt_count": attempt_count + 1,
    #                     "schedule_time": schedule_time_str,
    #                     "timestamp": datetime.now(timezone.utc)
    #                 }
    #             }}
    #         )

    #         logger.info(
    #             f"[WEBHOOK] Rescheduled call for candidate {candidate_id} "
    #             f"at {schedule_time_str} IST (attempt {attempt_count + 1})"
    #         )
    #     else:
    #         db.call_logs.update_one(
    #             {"call_sid": exotel_call_sid},
    #             {"$push": {
    #                 "events": {
    #                     "event_type": "max_retries_reached",
    #                     "attempt_count": attempt_count,
    #                     "timestamp": datetime.now(timezone.utc)
    #                 }
    #             }}
    #         )
    #         logger.info(
    #             f"[WEBHOOK] Max retries reached for candidate {candidate_id}, marked as Pre-Screening Failed."
    #         )

    # Kick off next candidate if project exists
    if project_id:
        await process_transcript_and_fetch_exotel(ai_call_id, db)
        process_next_candidate_call.delay(candidate_id, project_id)
        


#processing the transcriptions of calls and calling the call_details function to fetch call details from exotel
async def process_transcript_and_fetch_exotel(call_id: str, db):
    """Process transcript data and fetch Exotel details if needed"""
    try:
        # Check for duplicates first
        existing_call = db.call_transcripts.find_one({"ai_call_id": call_id})
        if existing_call:
            print(f"Duplicate Webhook: Call ID {call_id} exists")
            return

        # Get call log (which should contain the Exotel call_sid)
        call_log = db.call_logs.find_one({"ai_call_id": call_id})
        if not call_log:
            print(f"No call log for {call_id}")
            return
            
        candidate_id = call_log.get("candidate_id")
        if not candidate_id:
            print(f"No candidate_id for {call_id}")
            return

        # Check if we need to fetch Exotel recording URL
        if not call_log.get("recording_url"):
            call_sid = call_log.get("call_sid")
            if call_sid:
                # Fetch Exotel details synchronously since it has its own retry logic
                success = fetch_call_details(call_sid)
                if not success:
                    print(f"Failed to fetch Exotel details for call_sid {call_sid}")

        # Get Ultravox transcript
        async with httpx.AsyncClient() as client:
            url = f"https://api.ultravox.ai/api/calls/{call_id}/messages"
            headers = {"X-API-Key": ULTRAVOX_API_KEY}
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            messages_data = response.json()

        messages = [
            f"Role: {msg['role']}\nText: {msg.get('text', '')}\nCall Stage Index: {msg['callStageMessageIndex']}\n\n"
            for msg in messages_data.get("results", [])
        ]

        call_record = {
            "ai_call_id": call_id,
            "candidate_id": candidate_id,
            "messages": messages,
            "created_at": datetime.now(timezone.utc)
        }
        
        db.call_transcripts.insert_one(call_record)
        
        # Only generate report if not a rescheduled call
        # if not db.schedule_callbacks.find_one({"call_id": call_id}):
        await generate_report_from_transcript(call_id, db)
            
    except Exception as e:
        print(f"Error processing transcript {call_id}: {str(e)}")

#Fetching call details in exotel using callsid
def fetch_call_details(call_sid):
    print("called from webhook to get recording url")
    account_sid = os.getenv("EXOTEL_ACCOUNT_SID")
    api_key = os.getenv("EXOTEL_API_KEY")
    api_token = os.getenv("EXOTEL_API_TOKEN")
    subdomain = "api.exotel.com"
    
    url = f"https://{subdomain}/v1/Accounts/{account_sid}/Calls/{call_sid}"

    time.sleep(15)

    for attempt in range(5):  
        try:
            response = requests.get(url, auth=HTTPBasicAuth(api_key, api_token))

            if response.status_code != 200:
                logger.warning(f"Attempt {attempt+1}: Failed to fetch call details. Retrying in 5s...")
                time.sleep(5)
                continue
            
            root = ET.fromstring(response.text)
            call_elem = root.find('Call')

            if call_elem is None:
                raise Exception("No <Call> element found in XML response.")

            recording_url = call_elem.findtext('RecordingUrl')
            duration = call_elem.findtext('Duration')

            if not recording_url:
                logger.warning(f"Attempt {attempt+1}: Recording URL not available yet. Retrying in 5s...")
                time.sleep(5)
                continue 
            db = get_db()
            db.call_logs.update_one(
                {"call_sid": call_sid},
                {
                    "$set": {
                        "recording_url": recording_url,
                        "duration": int(duration) if duration else None,
                        "call_details_fetched_at": datetime.now(timezone.utc)
                    }
                }
            )

            logger.info(f"Successfully fetched details for call {call_sid}")
            return True

        except Exception as e:
            logger.error(f"Attempt {attempt+1}: Error fetching call details for {call_sid}: {str(e)}")
            time.sleep(5)

    logger.error(f"Failed to fetch call details after 5 attempts for {call_sid}")
    return False
    
