from bson import ObjectId
import datetime
from datetime import timezone,datetime
from app.db.client import get_db
from app.core.logger import logger
import os
import requests
import httpx
from requests.auth import HTTPBasicAuth
from dotenv import load_dotenv
load_dotenv()
import xml.etree.ElementTree as ET
from app.services.reports_generator import *
import pytz
import asyncio

from app.services.reports_generator import extract_info_from_transcribe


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


def calculate_voice_agent_duration(joined: str, ended: str) -> float | None:
    """
    Calculate call duration (in seconds) from agent timestamps.
    Subtracts 5 seconds from the total (never returns <0).
    """
    if not joined or not ended:
        return None

    try:
        joined_dt = datetime.fromisoformat(joined.replace("Z", "+00:00"))
        ended_dt = datetime.fromisoformat(ended.replace("Z", "+00:00"))
        duration = (ended_dt - joined_dt).total_seconds()
        adjusted = max(duration - 5, 0)  # ensure it doesn't go negative
        return round(adjusted, 2)
    except Exception:
        return None

async def get_final_voice_agent_status(ai_call_id: str, retries=5, delay=5):
    """Poll voice_agent until call has a final endReason or retries exhausted."""
    voice_agent_url = f"https://api.ultravox.ai/api/calls/{ai_call_id}"

    for attempt in range(retries):
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                voice_agent_url,
                headers={"X-API-Key": ULTRAVOX_API_KEY},
                timeout=10.0
            )
        resp.raise_for_status()
        data = resp.json()
        print("data from uvx",data)
        end_reason = data.get("endReason")
        joined = data.get("joined")
        ended = data.get("ended")

        # ✅ Calculate duration (if timestamps exist, minus 5s)
        duration = calculate_voice_agent_duration(joined, ended)

        # ✅ Finalized case
        if end_reason is not None and ended is not None:
            if end_reason in ["hangup", "agent_hangup"] and joined is not None:
                return "completed", "Pre-Screening Completed",duration
            else:
                return "Disconnected", "Pre-Screening Pending",duration

        # ⏳ Still in-progress, wait and retry
        await asyncio.sleep(delay)

    # 😕 Timeout - treat as failed
    return "Disconnected", "Pre-Screening Pending",None


# #webhook background which changes status of calls from and initiate a call to the next candidate in the campaign 
# async def verify_with_voice_agent_and_update(db, call_doc, exotel_status):
#     """Runs in background: check Ultravox, update call + candidate status, handle retries."""
#     exotel_call_sid = call_doc["call_sid"]
#     candidate_id = call_doc.get("candidate_id")
#     project_id = call_doc.get("project_id")
#     ai_call_id = call_doc.get("ai_call_id")

#     existing_log = db.call_logs.find_one({"ai_call_id": ai_call_id})
#     if existing_log and existing_log.get("status") == "not_interested":
#         logger.info(
#             f"[WEBHOOK] Candidate {candidate_id} marked not_interested "
#             f"(ai_call_id={ai_call_id}) → skipping UVX but continuing campaign"
#         )

#         # Mark call as ended
#         db.call_logs.update_one(
#             {"call_sid": exotel_call_sid},
#             {"$set": {"ended_at": datetime.now(timezone.utc)}}
#         )

#         # 🔄 Trigger next candidate right away
#         if project_id:
#             process_next_candidate_call.delay(candidate_id, project_id)
#         return  # 🚪 exit here → no UVX

#     final_status = None
#     duration = None
#     candidate_status = "Pre-Screening Pending"
#     print("send reqent to the uvx")
#     # 🔎  verification if Exotel says "completed"
#     if exotel_status == "completed":
#         if not ai_call_id:
#             # no AI call -> automatically fail
#             final_status = "Disconnected"
#             candidate_status = "Pre-Screening Pending"
#             print("no ai call id")
#         else:
#             try:
#                 final_status, candidate_status,duration = await get_final_ultravox_status(ai_call_id)
#                 print("final status is",final_status)
#                 print("candidate status is",candidate_status,duration)
#             except Exception as e:
#                 logger.error(f"[WEBHOOK] Ultravox check failed for call {ai_call_id}: {e}")
#     else:
#         # Exotel itself says failed
#         final_status = "failed"
#         candidate_status = "Pre-Screening Pending"
        

#     # Handle retry/reschedule if failed ----->resheduled logic is on hold for now
#     # if final_status == "failed" and candidate_id:
#     #     last_callback = db.schedule_callbacks.find_one(
#     #         {"call_sid": exotel_call_sid}, sort=[("schedule_time", -1)]
#     #     )
#     #     attempt_count = last_callback.get("attempt_count", 0) if last_callback else 0

#     #     if attempt_count < MAX_RETRIES:
#     #         reschedule_time = datetime.now(IST) + timedelta(minutes=15)
#     #         schedule_time_str = reschedule_time.strftime("%Y-%m-%d %H:%M")

#     #         db.schedule_callbacks.insert_one({
#     #             "candidate_id": candidate_id,
#     #             "schedule_time": schedule_time_str,
#     #             "call_sid": exotel_call_sid,
#     #             "attempt_count": attempt_count + 1
#     #         })

#     #         db.call_logs.update_one(
#     #             {"call_sid": exotel_call_sid},
#     #             {"$push": {
#     #                 "events": {
#     #                     "event_type": "reschedule",
#     #                     "attempt_count": attempt_count + 1,
#     #                     "schedule_time": schedule_time_str,
#     #                     "timestamp": datetime.now(timezone.utc)
#     #                 }
#     #             }}
#     #         )

#     #         logger.info(
#     #             f"[WEBHOOK] Rescheduled call for candidate {candidate_id} "
#     #             f"at {schedule_time_str} IST (attempt {attempt_count + 1})"
#     #         )
#     #     else:
#     #         db.call_logs.update_one(
#     #             {"call_sid": exotel_call_sid},
#     #             {"$push": {
#     #                 "events": {
#     #                     "event_type": "max_retries_reached",
#     #                     "attempt_count": attempt_count,
#     #                     "timestamp": datetime.now(timezone.utc)
#     #                 }
#     #             }}
#     #         )
#     #         logger.info(
#     #             f"[WEBHOOK] Max retries reached for candidate {candidate_id}, marked as Pre-Screening Failed."
#     #         )
#     status_final=None
#      # ✅ Only proceed if Ultravox confirms completion
#     if final_status == "completed" and candidate_status == "Pre-Screening Completed":
#         # fetch call details (Exotel duration + recording url)
#         recording_url = await fetch_call_details(exotel_call_sid)
#         if duration and duration > 30 and recording_url:
#             # await process_transcript_and_fetch_exotel(ai_call_id, db)
#             final_status,candidate_status,status_final=await generate_report_from_transcript_ai(recording_url,candidate_id,ai_call_id,db)
#         else:
#             logger.info(f"Call {exotel_call_sid} skipped — duration too short ({duration}s)")
#             # Exotel itself says failed
#             final_status = "call_incomplete"
#             candidate_status = "Pre-Screening Pending"

#     update_data = {"status": final_status,"duration":duration,"ended_at": datetime.now(timezone.utc)}
#     if status_final:
#         update_data["status_final"] = status_final

#      # Update call log
    
#     db.call_logs.update_one(
#         {"call_sid": exotel_call_sid},
#         {"$set": update_data},
#     )
#     print("final status is fromm uvx",final_status)
#     print("candidate status is from uvx",candidate_status)

#     # Update candidate
#     if candidate_id:
#         db.candidates.update_one(
#             {"_id": ObjectId(candidate_id)},
#             {"$set": {"candidate_status": candidate_status}},
#         )

#     # Kick off next candidate if project exists
#     if project_id:
#         process_next_candidate_call.delay(candidate_id, project_id)




async def fetch_call_details(call_sid):
    print("called from webhook to get recording url")
    account_sid = os.getenv("EXOTEL_ACCOUNT_SID")
    api_key = os.getenv("EXOTEL_API_KEY")
    api_token = os.getenv("EXOTEL_API_TOKEN")
    subdomain = "api.exotel.com"
    url = f"https://{subdomain}/v1/Accounts/{account_sid}/Calls/{call_sid}"
 
    await asyncio.sleep(15)  # Non-blocking sleep
 
    async with httpx.AsyncClient() as client:
        for attempt in range(5):
            try:
                response = await client.get(
                    url, 
                    auth=HTTPBasicAuth(api_key, api_token)
                )
 
                if response.status_code != 200:
                    logger.warning(f"Attempt {attempt+1}: Failed to fetch call details. Retrying in 5s...")
                    await asyncio.sleep(5)
                    continue
                root = ET.fromstring(response.text)
                call_elem = root.find('Call')
 
                if call_elem is None:
                    raise Exception("No <Call> element found in XML response.")
 
                recording_url = call_elem.findtext('RecordingUrl')
                duration = call_elem.findtext('Duration')
 
                if not recording_url:
                    logger.warning(f"Attempt {attempt+1}: Recording URL not available yet. Retrying in 5s...")
                    await asyncio.sleep(5)
                    continue
 
                db = get_db()
                db.call_logs.update_one(
                    {"call_sid": call_sid},
                    {
                        "$set": {
                            "recording_url": recording_url,
                            "exe_duration": int(duration) if duration else None,
                            "call_details_fetched_at": datetime.now(timezone.utc)
                        }
                    }
                )
 
                logger.info(f"Successfully fetched details for call {call_sid}, duration={duration}")
                return recording_url
 
            except Exception as e:
                logger.error(f"Attempt {attempt+1}: Error fetching call details for {call_sid}: {str(e)}")
                await asyncio.sleep(5)
 
        logger.error(f"Failed to fetch call details after 5 attempts for {call_sid}")
        return False
 

async def generate_report_from_transcript_ai(recording_url, candidate_id, call_id: str, db):
    """Generate and store report for a call"""
    # Step 1: Get UVX report
    voice_agent_report = await process_transcript_voice_agent(call_id, db)
    if isinstance(voice_agent_report, str):
        try:
            voice_agent_report = ast.literal_eval(voice_agent_report)
        except Exception:
            voice_agent_report = {}
    voice_agent_report = voice_agent_report or {}
    print("voice_agent_report:", voice_agent_report)
    data_save= db.voice_agent_reports.insert_one({
            "ai_call_id": call_id,
            "candidate_id": candidate_id,
            "report": voice_agent_report
        })
    print("voice_agent_report saved with ID:", data_save.inserted_id)
    # Step 2: Check completeness
    transcription_text = voice_agent_report.get("transcription_text")
    conversation_finished = voice_agent_report.get("conversation_finished")
    print("transcription_text:", transcription_text,conversation_finished)
    if transcription_text and transcription_text.strip() != "" and transcription_text != "Incomplete":
        # Case A: UVX transcript is complete → use UVX report
        report_dict = voice_agent_report
        print("Using voice_agent_report report")
        
    else:
        #  Case B: UVX transcript incomplete → fallback to audio transcription
        print("Transcript incomplete → falling back to audio transcription")
        db.voice_agent_reports.update_one(
            {"ai_call_id": call_id},
            {"$set": {"transcription_type": "audio_url"}}
        )

        # Always try 2 times
        final_report = {}
        for attempt in range(2):
            transcribe_report = await extract_info_from_transcribe(recording_url)
            if isinstance(transcribe_report, str):
                try:
                    final_report = ast.literal_eval(transcribe_report)
                except Exception:
                    final_report = {}
            else:
                final_report = transcribe_report or {}

            print(f"Transcription attempt {attempt+1}:", final_report)

        # Use the second attempt result
        report_dict = final_report
        conversation_finished = report_dict.get("conversation_finished")
        print("Using Transcribe report (final after 2 tries)", report_dict)


    now_ist = datetime.now(IST)
    created_at_str = now_ist.strftime("%Y-%m-%d %H:%M:%S %Z%z")

    # Save report
    db.call_reports.insert_one({
        "ai_call_id": call_id,
        "candidate_id": candidate_id,
        "campaign_id": campaign_id,
        "project_id": project_id,
        "interest_level": report_dict.get("interest_level"),
        "education_background": report_dict.get("education_background"),
        "professional_experience": report_dict.get("professional_experience"),
        "years_experience": report_dict.get("years_experience"),
        "expected_ctc": report_dict.get("expected_ctc"),
        "current_ctc": report_dict.get("current_ctc"),
        "shift_willingness": report_dict.get("shift_willingness"),
        "work_preference": report_dict.get("work_preference"),
        "avg_communication_score": report_dict.get("avg_communication_score"),
        "score_justification": report_dict.get("score_justification"),
        "emma_suggestion": report_dict.get("emma_suggestion"),
        "generated_at": created_at_str,
        "summary": report_dict.get("summary"),
        "conversation_finished": conversation_finished
    })

    db.call_logs.update_one(
        {"ai_call_id": call_id},
        {"$set": {"summary": report_dict.get("summary")}}
    )

    # Step 3: Decide status based on conversation_finished
    if conversation_finished is True:
        final_status = "completed"
        candidate_status = "Pre-Screening Completed"
        status_final = "report_completed"
    elif conversation_finished is False:
        final_status = "call_incomplete"
        candidate_status = "Pre-Screening Pending"
        status_final = "report_incomplete"
    else:
        final_status = "failed"
        candidate_status = "Pre-Screening Failed"
        status_final = "report_missing"

    print("Final conversation_finished:", conversation_finished)
    print("Final status:", final_status, candidate_status, status_final)
    
    # 4. Determine candidate status
    emma_suggestion = report_dict.get("emma_suggestion", {})
    fit_decision = emma_suggestion.get("fit_decision", "")
    candidate_status_str = "Shortlisted" if "Fit for Role" in fit_decision else "Rejected"
    print("emma suggestion,can_status", emma_suggestion, candidate_status_str)

    try:
        candidate_object_id = ObjectId(candidate_id)
    except Exception as e:
        raise ValueError(f"Invalid candidate_id format: {candidate_id}. Error: {e}")

    candidate = db.candidates.find_one({"_id": candidate_object_id})
    pipeline_id = candidate.get("hirewand_pipeline_id") if candidate else None
    project_id = candidate.get("project_id") if candidate else None
    campaign_id = str(project_id)

    #  Fetch accountid from project
    accountid = None
    if project_id:
        project = db.projects.find_one({"_id": project_id})
        accountid = project.get("account_id") if project else None

    print(pipeline_id, project_id, campaign_id, accountid,candidate_id,candidate_status_str)

    if pipeline_id and accountid and candidate_status_str in ["Shortlisted", "Rejected"]:
        profile_url = f"https://emmahire.quiky.io/campaigns/{campaign_id}/candidates/{candidate_id}/info"
        hirewand_url = "https://www.hirewand.com/public/emmastatus"
        hirewand_payload = {
            "candidate_status": candidate_status_str,
            "url": profile_url,
            "pipelineid": pipeline_id,
            "accountid": accountid
        }
        print("payload", hirewand_payload)
        logger.info(f"Payload for Hirewand is:{hirewand_payload}")

        try:
             response = requests.post(hirewand_url, json=hirewand_payload, timeout=10)
             response.raise_for_status()
             print("Hirewand response:", response.json())
             print("Successfully sent the response to Hirewand")
        except requests.RequestException as e:
             print(f"Error sending to Hirewand: {str(e)}")
    else:
         print(f"Skipping status push. pipeline_id={pipeline_id}, accountid={accountid}, status={candidate_status_str}")

    return final_status,candidate_status,status_final


#processing the transcriptions of calls and calling the call_details function to fetch call details from exotel
async def process_transcript_voice_agent(call_id: str, db):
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
        
        # Get voice agent transcript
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
        data=await generate_report_from_transcript(call_id, db)

        return data
            
    except Exception as e:
        print(f"Error processing transcript {call_id}: {str(e)}")


#Fetching call details in exotel using callsid
# def fetch_call_details(call_sid):
#     print("called from webhook to get recording url")
#     account_sid = os.getenv("EXOTEL_ACCOUNT_SID")
#     api_key = os.getenv("EXOTEL_API_KEY")
#     api_token = os.getenv("EXOTEL_API_TOKEN")
#     subdomain = "api.exotel.com"
    
#     url = f"https://{subdomain}/v1/Accounts/{account_sid}/Calls/{call_sid}"

#     time.sleep(15)

#     for attempt in range(5):  
#         try:
#             response = requests.get(url, auth=HTTPBasicAuth(api_key, api_token))

#             if response.status_code != 200:
#                 logger.warning(f"Attempt {attempt+1}: Failed to fetch call details. Retrying in 5s...")
#                 time.sleep(5)
#                 continue
            
#             root = ET.fromstring(response.text)
#             call_elem = root.find('Call')

#             if call_elem is None:
#                 raise Exception("No <Call> element found in XML response.")

#             recording_url = call_elem.findtext('RecordingUrl')
#             duration = call_elem.findtext('Duration')

#             if not recording_url:
#                 logger.warning(f"Attempt {attempt+1}: Recording URL not available yet. Retrying in 5s...")
#                 time.sleep(5)
#                 continue 
#             db = get_db()
#             db.call_logs.update_one(
#                 {"call_sid": call_sid},
#                 {
#                     "$set": {
#                         "recording_url": recording_url,
#                         "duration": int(duration) if duration else None,
#                         "call_details_fetched_at": datetime.now(timezone.utc)
#                     }
#                 }
#             )

#             logger.info(f"Successfully fetched details for call {call_sid}")
#             return True

#         except Exception as e:
#             logger.error(f"Attempt {attempt+1}: Error fetching call details for {call_sid}: {str(e)}")
#             time.sleep(5)

#     logger.error(f"Failed to fetch call details after 5 attempts for {call_sid}")
#     return False
    

