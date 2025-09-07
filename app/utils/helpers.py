from bson import ObjectId
import datetime
from datetime import timezone,datetime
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
from openai import AsyncOpenAI
from io import BytesIO

ULTRAVOX_API_KEY = os.getenv("ULTRAVOX_API_KEY")
OPENAI_KEY = os.getenv("OPENAI_API_KEY")
EXOTEL_TOKEN= os.getenv("EXOTEL_API_TOKEN")
EXOTEL_KEY= os.getenv("EXOTEL_API_KEY")

MAX_RETRIES = 2  
IST = pytz.timezone("Asia/Kolkata") 
client = AsyncOpenAI(api_key=OPENAI_KEY)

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


def calculate_uvx_duration(joined: str, ended: str) -> float | None:
    """
    Calculate call duration (in seconds) from Ultravox timestamps.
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

        # ✅ Calculate duration (if timestamps exist, minus 5s)
        duration = calculate_uvx_duration(joined, ended)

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


#webhook background which changes status of calls from ultravox and initiate a call to the next candidate in the campaign 
async def verify_with_ultravox_and_update(db, call_doc, exotel_status):
    """Runs in background: check Ultravox, update call + candidate status, handle retries."""
    exotel_call_sid = call_doc["call_sid"]
    candidate_id = call_doc.get("candidate_id")
    project_id = call_doc.get("project_id")
    ai_call_id = call_doc.get("ai_call_id")

    existing_log = db.call_logs.find_one({"ai_call_id": ai_call_id})
    if existing_log and existing_log.get("status") == "not_interested":
        logger.info(
            f"[WEBHOOK] Candidate {candidate_id} marked not_interested "
            f"(ai_call_id={ai_call_id}) → skipping UVX but continuing campaign"
        )

        # Mark call as ended
        db.call_logs.update_one(
            {"call_sid": exotel_call_sid},
            {"$set": {"ended_at": datetime.now(timezone.utc)}}
        )

        # 🔄 Trigger next candidate right away
        if project_id:
            process_next_candidate_call.delay(candidate_id, project_id)
        return  # 🚪 exit here → no UVX

    final_status = None
    duration = None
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
                final_status, candidate_status,duration = await get_final_ultravox_status(ai_call_id)
                print("final status is",final_status)
                print("candidate status is",candidate_status,duration)
            except Exception as e:
                logger.error(f"[WEBHOOK] Ultravox check failed for call {ai_call_id}: {e}")
    else:
        # Exotel itself says failed
        final_status = "failed"
        candidate_status = "Pre-Screening Pending"
        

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
    status_final=None
     # ✅ Only proceed if Ultravox confirms completion
    if final_status == "completed" and candidate_status == "Pre-Screening Completed":
        # fetch call details (Exotel duration + recording url)
        exe_duration,recording_url = await fetch_call_details(exotel_call_sid)
        if duration and duration > 30 and recording_url:
            # await process_transcript_and_fetch_exotel(ai_call_id, db)
            final_status,candidate_status,status_final=await generate_report_from_transcript_ai(recording_url,candidate_id,ai_call_id,db)
        else:
            logger.info(f"Call {exotel_call_sid} skipped — duration too short ({duration}s)")
            # Exotel itself says failed
            final_status = "call_incomplete"
            candidate_status = "Pre-Screening Pending"

    update_data = {"status": final_status,"exe_duration":exe_duration,"ended_at": datetime.now(timezone.utc)}
    if status_final:
        update_data["status_final"] = status_final

     # Update call log
    
    db.call_logs.update_one(
        {"call_sid": exotel_call_sid},
        {"$set": update_data},
    )
    print("final status is fromm uvx",final_status)
    print("candidate status is from uvx",candidate_status)

    # Update candidate
    if candidate_id:
        db.candidates.update_one(
            {"_id": ObjectId(candidate_id)},
            {"$set": {"candidate_status": candidate_status}},
        )

    # Kick off next candidate if project exists
    if project_id:
        process_next_candidate_call.delay(candidate_id, project_id)



#processing the transcriptions of calls and calling the call_details function to fetch call details from exotel
# async def process_transcript_and_fetch_exotel(call_id: str, db):
#     """Process transcript data and fetch Exotel details if needed"""
#     try:
#         # Check for duplicates first
#         existing_call = db.call_transcripts.find_one({"ai_call_id": call_id})
#         if existing_call:
#             print(f"Duplicate Webhook: Call ID {call_id} exists")
#             return

#         # Get call log (which should contain the Exotel call_sid)
#         call_log = db.calsl_logs.find_one({"ai_call_id": call_id})
#         if not call_log:
#             print(f"No call log for {call_id}")
#             return
            
#         candidate_id = call_log.get("candidate_id")
#         if not candidate_id:
#             print(f"No candidate_id for {call_id}")
#             return
        
#           # ⛔ Ensure duration > 30 seconds before processing
#         duration = call_log.get("duration")
#         if not duration or duration <= 30:
#             print(f"Skipping transcript for {call_id}: duration too short ({duration})")
#             return

#         # Check if we need to fetch Exotel recording URL
#         if not call_log.get("recording_url"):
#             call_sid = call_log.get("call_sid")
#             if call_sid:
#                 # Fetch Exotel details synchronously since it has its own retry logic
#                 # In process_transcript_and_fetch_exotel function, change this line:
#                 success = await fetch_call_details(call_sid)
#                 if not success:
#                     print(f"Failed to fetch Exotel details for call_sid {call_sid}")

#         # Get Ultravox transcript
#         async with httpx.AsyncClient() as client:
#             url = f"https://api.ultravox.ai/api/calls/{call_id}/messages"
#             headers = {"X-API-Key": ULTRAVOX_API_KEY}
#             response = await client.get(url, headers=headers)
#             response.raise_for_status()
#             messages_data = response.json()

#         messages = [
#             f"Role: {msg['role']}\nText: {msg.get('text', '')}\nCall Stage Index: {msg['callStageMessageIndex']}\n\n"
#             for msg in messages_data.get("results", [])
#         ]

#         call_record = {
#             "ai_call_id": call_id,
#             "candidate_id": candidate_id,
#             "messages": messages,
#             "created_at": datetime.now(timezone.utc)
#         }
        
#         db.call_transcripts.insert_one(call_record)
        
#         # Only generate report if not a rescheduled call
#         # if not db.schedule_callbacks.find_one({"call_id": call_id}):
#         await generate_report_from_transcript(call_id, db)
            
#     except Exception as e:
#         print(f"Error processing transcript {call_id}: {str(e)}")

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
                            "duration": int(duration) if duration else None,
                            "call_details_fetched_at": datetime.now(timezone.utc)
                        }
                    }
                )
 
                logger.info(f"Successfully fetched details for call {call_sid}, duration={duration}")
                return int(duration),recording_url
 
            except Exception as e:
                logger.error(f"Attempt {attempt+1}: Error fetching call details for {call_sid}: {str(e)}")
                await asyncio.sleep(5)
 
        logger.error(f"Failed to fetch call details after 5 attempts for {call_sid}")
        return False
 

async def generate_report_from_transcript_ai(recording_url,candidate_id,call_id: str,db):
    """Generate and store report for a call"""
    report=await extract_info_from_transcribe(recording_url)
    print("report",report)
    # 1. First check if report is a string if string it converts to dictionary
    if isinstance(report, str):
        try:
            report_dict = ast.literal_eval(report)
        except (ValueError, SyntaxError) as e:
            print(f"Error converting report string to dictionary: {e}")
            report_dict = {} 
    else:
        report_dict = report
    print("Converted report dictionary:", report_dict,type(report_dict))
    
    ist = tz("Asia/Kolkata")
    now_ist = datetime.now(ist)
     # Get current IST time and format it as a string
    created_at_str = now_ist.strftime("%Y-%m-%d %H:%M:%S %Z%z") 
  
    data = db.call_reports.insert_one({
        "ai_call_id": call_id,
        "candidate_id": candidate_id,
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
        "emma_suggestion":report_dict.get("emma_suggestion"),
        "generated_at": created_at_str,
        "summary":report_dict.get("summary"),
        "conversation_finished": report_dict.get("conversation_finished")
    })
    result = db.call_logs.update_one(
        {"ai_call_id": call_id},
        {"$set": {"summary":report_dict.get("summary")}}
    )
    conversation_finished = report_dict.get("conversation_finished")
    status_final = None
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
    print("conversation_finished",conversation_finished)
    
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


def clean_candidate_report(data: dict) -> dict:
    # Ensure CTC fields are strings with LPA
    for field in ["expected_ctc", "current_ctc"]:
        if isinstance(data.get(field), (int, float)):
            data[field] = f"{data[field]} LPA"

    # Normalize values for fresher check
    prof_exp = str(data.get("professional_experience", "")).lower()
    yrs_exp = str(data.get("years_experience", "")).lower()

    fresher_keywords = ["fresher", "intern", "internship", "0", "0 years"]
    is_fresher = any(
        kw in prof_exp or kw in yrs_exp
        for kw in fresher_keywords
    )

    # Decide required fields
    if is_fresher:
        required = ["interest_level", "shift_willingness", "work_preference", "education_background"]
    else:
        required = [
            "interest_level", "education_background", "professional_experience",
            "years_experience", "current_ctc",
            "shift_willingness", "work_preference"
        ]

    finished = all(data.get(f) and data[f] != "Not Disclosed" for f in required)
    data["conversation_finished"] = finished
    return data

async def extract_info_from_transcribe(recording_url: str) -> dict:
    """Transcribe the audio from Exotel and extract candidate info as structured JSON."""
    try:
        # Async fetch from Exotel
        async with httpx.AsyncClient() as http_client:
            response = await http_client.get(
                recording_url,
                auth=(EXOTEL_KEY, EXOTEL_TOKEN)
            )

        if response.status_code != 200:
            return {"error": f"Failed to fetch recording: {response.status_code}"}

        audio_bytes = BytesIO(response.content)

        # Async transcription
        transcript = await client.audio.transcriptions.create(
            model="whisper-1",
            file=("audio.mp3", audio_bytes, "audio/mpeg")
        )
        text = transcript.text

        # Prompt for structured JSON
        prompt = f"""
        Extract the following structured JSON strictly (valid JSON only, no comments):

        {{
            "interest_level": "interested" or "not interested" or "Not Disclosed",
            "education_background": "string or Not Disclosed",
            "professional_experience": "Fresher" or "string" or "Not Disclosed",
            "years_experience": "Fresher" or number or "yes" or 0,
            "expected_ctc": "number LPA or Not Disclosed",
            "current_ctc": "– or number LPA or Not Disclosed or -",
            "shift_willingness": "string or Not Disclosed",
            "work_preference": "string or Not Disclosed",
            "avg_communication_score": float (0.0 to 5.0),
            "score_justification": "string",
            "emma_suggestion": {{
                "fit_decision": "Fit for Role" or "Not Fit for Role" or "Not Disclosed",
                "reasoning": [
                    "bullet point 1",
                    "bullet point 2",
                    "bullet point 3"
                ]
            }},
            "summary": "string or Not Discussed"
        }}
        Rules:
            1. If information is missing in the conversation:
            - For factual fields, use "Not Disclosed".
            - For summaries, use "Not Discussed".
            2. The "interest_level" must be either "interested" or "not interested" (or "Not Disclosed" if unknown).
            3. Do not infer or guess. Only use information explicitly mentioned.
            4. All currency values must include "LPA" (e.g., "8 LPA"), otherwise set as "Not Disclosed".
            5. For handling experience:
            - If candidate is a fresher:
                * Set `professional_experience` to "Fresher" OR equivalent terms like "Intern"(add the information regarding the internship if user provide otherwise just "Intern") or "0 years".
                * Set `years_experience` to "Fresher"
                * Set `current_ctc` to "–"
            - If experienced candidate:
                * If they don't specify years but have experience, set to "yes"
                * If they give a number, use that exact number
                * If they dont say current ctc and expected ctc then dont make them as not fit for role but analyze the candidate skills and project experience and then make the decision for experienced candidates.
            6. `avg_communication_score` must be based ONLY on language and clarity in the conversation (0.0–5.0 range).
            7. `score_justification` must explain why the score was given.
            8. The "summary" must be a clear, concise, minimum 8-sentence overview of the conversation.
            9. Return ONLY valid JSON — no extra text, explanations, or formatting.
            10.`Fit Decision Rules`:
                Freshers:
                1. Mandatory fields: interest_level, education_background, shift_willingness, work_preference
                2. Evaluation logic:
                - interest_level must be "interested"; otherwise mark as "Not Fit for Role"
                - shift_willingness:
                    * If it contains negative words like "not comfortable", "no", "cannot", "not willing" → "Not Fit for Role"
                    * Otherwise → acceptable
                - work_preference:
                    * "work from office" or "hybrid" → acceptable
                    * Anything else conflicting with role → "Not Fit for Role"
                - education_background must not be "Not Disclosed"; otherwise → "Not Fit for Role"
                3. Only if all four mandatory fields are positive/acceptable → "Fit for Role"

                Experienced Candidates:
                1. Mandatory fields: interest_level, education_background, shift_willingness, work_preference
                2. Additional fields to evaluate: professional_experience, years_experience, current_ctc, expected_ctc
                3. Evaluation logic:
                - If any mandatory field is "Not Disclosed" or negative → "Not Fit for Role"
                - professional_experience / years_experience:
                    * If candidate gives numbers → use exact value
                    * If not specified but experienced → set as "yes"
                - CTC fields:
                    * If not disclosed → do not disqualify automatically
                    * Evaluate skills and project experience to decide fit
                - interest_level = "not interested" → "Not Fit for Role"
                - shift_willingness & work_preference follow same negative/acceptable rules as Freshers
                4. Final decision:
                - All mandatory fields positive/acceptable, experience evaluated, and CTC considered → "Fit for Role"
                - Any negative field → "Not Fit for Role"

        Candidate conversation:
        {text}
        """

        # Async completion
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a strict JSON generator."},
                {"role": "user", "content": prompt}
            ],
            temperature=0
        )

        raw = response.choices[0].message.content.strip()

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return {"error": "Invalid JSON returned from AI", "raw": raw}

        cleaned = clean_candidate_report(data)
        return cleaned
    except Exception as e:
        return {"error": str(e)}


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
    

