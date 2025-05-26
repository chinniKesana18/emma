import requests
from requests.auth import HTTPBasicAuth
from app.db.client import get_db
from dotenv import load_dotenv
from bson import ObjectId
import os
import re
import datetime
from datetime import timezone

load_dotenv()

# Exotel API credentials and details
API_KEY = os.getenv("EXOTEL_API_KEY")
API_TOKEN = os.getenv("EXOTEL_API_TOKEN")
SUBDOMAIN = "api.exotel.com"
ACCOUNT_SID = os.getenv("EXOTEL_ACCOUNT_SID")
FLOW_ID = "967087"
BASE_URL = f"https://{SUBDOMAIN}/v1/Accounts/{ACCOUNT_SID}/Calls/connect"
FLOW_URL = f"http://my.exotel.com/{ACCOUNT_SID}/exoml/start_voice/{FLOW_ID}"
NGROK_URL = os.getenv("NGROK_URL")


# Make the POST request to Exotel
def initiate_exotel_call(phone_number: str,candidate_id:str,call_id:str):
    db=get_db()
    data = {
        "From": phone_number,
        "CallerId": os.getenv("EXOTEL_PHONE_NUMBER"),
        "Url": FLOW_URL,
        "Record": "true",
        "StatusCallback": f"{NGROK_URL}/webhooks/exotel/status",
        "CustomField":candidate_id
}
    # Validate configuration
    if not all([API_KEY, API_TOKEN, SUBDOMAIN, ACCOUNT_SID, data["From"], data["CallerId"], data["Url"]]):
        print("Error: Missing configuration in .env file")
        exit(1)
        print("Request data: %s", data)
    response = requests.post(
        BASE_URL,
        auth=HTTPBasicAuth(API_KEY, API_TOKEN),
        data=data,
        timeout=60
    )
    print(f"Jonyy response {response}")
    response_data = response.text
    print("Exotel call initiated successfully", response_data)
    sid_match = re.search(r'<Sid>(.*?)</Sid>', response_data)
    if sid_match:
        call_sid = sid_match.group(1)
        print(f"Exotel Call Sid: {call_sid}")
    else:
        print("Exotel Call Sid not found")
    status_match = re.search(r'<Status>(.*?)</Status>', response_data)
    if status_match:
        call_status = status_match.group(1)
        print(f"Exotel Call Status: {call_status}")
    else:
        print("Exotel Call Status not found")
    from_match = re.search(r'From>(.*?)</From>', response_data)
    to_match = re.search(r'<To>(.*?)</To>', response_data)
    duration_match = re.search(r'<Duration>(.*?)</Duration>', response_data)
    print("call_id33333",call_id,type(call_id))
    call_from = from_match.group(1)
    if duration_match:
        call_duration = duration_match.group(1)
    else:
        call_duration=0
    call_to = to_match.group(1)
    
    try:
        print("566666",call_sid,call_to,call_from,call_duration,call_id)
        result=db.call_logs.update_one(
            {"_id":str(call_id)},
            {"$set":{
                "To":call_to,
                "From":call_from,
                "Call_Duration":call_duration,
                "call_sid": call_sid,
                "status": call_status,  # Update status to initiated
                "started_at": datetime.datetime.now(timezone.utc)
            }}
        )
        if result.matched_count > 0:
            print("✅ Call log updated successfully.")
        else:
            print("⚠️ No document found with the given _id.")
    except Exception as e:
        print(f"error is {e}")
    
        
    # recording_match = re.search(r'<RecordingUrl>(.*?)</RecordingUrl>', response_data)
   
    return {
        "call_sid":call_sid,
        "call_status": call_status,
        "call_from": call_from,
        "call_to": call_to,
        "call_duration": call_duration,
        
    }

