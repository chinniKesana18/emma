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

ULTRAVOX_API_KEY = os.getenv("ULTRAVOX_API_KEY")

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
            "failed_at": datetime.datetime.now(timezone.utc)
        }}
    )

    logger.error(f"Call {call_id} marked as failed: {reason}")


#processing the transcriptions of calls and calling the call_details function to fetch call details from exotel
async def process_transcript_and_fetch_exotel(call_id: str, db):
    """Process transcript data and fetch Exotel details if needed"""
    try:
        # Check for duplicates first
        existing_call = db.call_transcripts.find_one({"ultravox_call_id": call_id})
        if existing_call:
            print(f"Duplicate Webhook: Call ID {call_id} exists")
            return

        # Get call log (which should contain the Exotel call_sid)
        call_log = db.call_logs.find_one({"ultravox_call_id": call_id})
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
            "ultravox_call_id": call_id,
            "candidate_id": candidate_id,
            "messages": messages,
            "created_at": datetime.now(timezone.utc)
        }
        
        db.call_transcripts.insert_one(call_record)
        
        # Only generate report if not a rescheduled call
        if not db.schedule_callbacks.find_one({"call_id": call_id}):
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
    
