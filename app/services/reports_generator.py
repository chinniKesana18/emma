
from datetime import datetime,timezone
import openai
import ast 
import os
from dotenv import load_dotenv

from app.core.logger import logger

load_dotenv()
from pytz import timezone as tz
from bson import ObjectId
import requests

openai.api_key =os.getenv("OPENAI_API_KEY")

ist = tz("Asia/Kolkata")
now_ist = datetime.now(ist)

async def extract_info_from_conversation(conversation_text):
    prompt = f"""
        Given the following candidate-recruiter conversation, extract a structured JSON object in the following dictionary format (no strings surrounding the dictionary):

        {{
            "interest_level": "string", 
            "education_background": "string",
            "professional_experience": "string",
            "years_experience": number,
            "expected_ctc": "number LPA",   # e.g., "8 LPA"
            "current_ctc": "number LPA",    # e.g., "7 LPA"
            "shift_willingness": "string",
            "work_preference": "string",
            "avg_communication_score": float,  # Score between 0.0 to 5.0
            "score_justification": "string",
            "emma_suggestion": {{
                "fit_decision": "Fit for Role" or "Not Fit for Role",
                "reasoning": [
                    "bullet point 1",
                    "bullet point 2",
                    "bullet point 3"
                ],
            ],
            "summary": "string or null"
            }}
        }}

        Requirements:
        - Return **only** a valid Python dictionary (no string-wrapped JSON).
        - Make sure that interest field will be interested or not interested.
        - Ensure all keys are unique and values are deduplicated.
        - `expected_ctc` and `current_ctc` must include the unit "LPA" with the number (e.g., "8 LPA").
        - `avg_communication_score` must be a float value between 0.0 and 5.0.
        - Evaluate `avg_communication_score` based on the language and clarity in the provided conversation.
        - Provide a proper justification in `score_justification`.
        - In `emma_suggestion.fit_decision`, choose **only one** between "Fit for Role ✅" and "Not Fit for Role ❌" and give reasons for the choosen one in the reasoning field.
        - In `emma_suggestion.key_decision_metrics`, include **only** the metrics that are explicitly discussed in the conversation.
        - The "summary" field should be a concise but complete overview of the conversation between the candidate and the recruiter with minimum 8 sentences.
        Conversation:
        {conversation_text}
        """


    response = openai.ChatCompletion.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2
    )
    return response['choices'][0]['message']['content']

async def format_conversation(messages: list) -> str:
    """Format the conversation with speaker labels"""
    formatted = []
    for msg in messages:
        if "MESSAGE_ROLE_USER" in msg:
            text = msg.split("Text: ")[1].split("\nCall Stage Index:")[0].strip()
            formatted.append(f"Candidate: {text}")
        elif "MESSAGE_ROLE_AGENT" in msg:
            text = msg.split("Text: ")[1].split("\nCall Stage Index:")[0].strip()
            formatted.append(f"Recruiter: {text}")
    return "\n".join(formatted)

async def generate_report_from_transcript(call_id: str,db):
    """Generate and store report for a call"""
    transcript = db.call_transcripts.find_one({"ultravox_call_id": call_id})
    if not transcript:
        raise ValueError(f"No transcript found for callId: {call_id}")
    candidate_id = transcript.get("candidate_id")
    if not candidate_id:
        raise ValueError(f"No candidate_id in transcript for callId: {call_id}")
    conversation = await format_conversation(transcript["messages"])
    print("conversation",conversation)
    report=await extract_info_from_conversation(conversation)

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
    
     # Get current IST time and format it as a string
    created_at_str = now_ist.strftime("%Y-%m-%d %H:%M:%S %Z%z") 
  
    data = db.call_reports.insert_one({
        "ultravox_id": call_id,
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
        "summary":report_dict.get("summary")
    })
    result = db.call_logs.update_one(
        {"ultravox_call_id": call_id},
        {"$set": {"summary":report_dict.get("summary")}}
    )

    # 4. Determine candidate status
    emma_suggestion = report_dict.get("emma_suggestion", {})
    fit_decision = emma_suggestion.get("fit_decision", "")
    candidate_status_str = "Shortlisted" if "Fit for Role ✅" in fit_decision else "Rejected"
    print("emma suggestion,can_status", emma_suggestion, candidate_status_str)

    # 5. Send status to Hirewand
    # try:
    #     candidate_object_id = ObjectId(candidate_id)
    # except Exception as e:
    #     raise ValueError(f"Invalid candidate_id format: {candidate_id}. Error: {e}")
    #
    # candidate = db.candidates.find_one({"_id": candidate_object_id})
    # pipeline_id = candidate.get("hirewand_pipeline_id") if candidate else None
    # campaign_id_1 = candidate.get("project_id") if candidate else None
    # campaign_id=str(campaign_id_1)
    # print(pipeline_id,campaign_id_1,campaign_id)
    # if pipeline_id and candidate_status_str in ["Shortlisted", "Rejected"]:
    #     profile_url = f"https://emmahire.quiky.io/campaigns/{campaign_id}/candidates/{candidate_id}/info"
    #     hirewand_url = "https://www.hirewand.com/public/emmastatus"
    #     hirewand_payload = {
    #         "emma_suggestion":candidate_status_str,
    #         "url": profile_url,
    #         "pipelineid": pipeline_id,
    #         "accountid": 1105
    #     }
    #     print("payload",hirewand_payload)
    #     try:
    #         response = requests.post(hirewand_url, json=hirewand_payload, timeout=10)
    #         response.raise_for_status()
    #         print("Hirewand response:", response.json())
    #         print("succesfully sended the response to the hirewand")
    #     except requests.RequestException as e:
    #         print(f"Error sending to hirewand: {str(e)}")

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
            "emma_suggestion": candidate_status_str,
            "url": profile_url,
            "pipelineid": pipeline_id,
            "accountid": accountid
        }
        print("payload", hirewand_payload)
        logger.info(f"Payload for Hirewand is:{hirewand_payload}")

    #     try:
    #         response = requests.post(hirewand_url, json=hirewand_payload, timeout=10)
    #         response.raise_for_status()
    #         print("Hirewand response:", response.json())
    #         print("Successfully sent the response to Hirewand")
    #     except requests.RequestException as e:
    #         print(f"Error sending to Hirewand: {str(e)}")
    # else:
    #     print(f"Skipping status push. pipeline_id={pipeline_id}, accountid={accountid}, status={candidate_status_str}")

    return report_dict

