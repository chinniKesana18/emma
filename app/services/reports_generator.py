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


async def extract_info_from_conversation(conversation_text):
    prompt = f"""
    You are given a transcript of a conversation between a candidate and a recruiter.

    Your task: Extract a structured JSON object (no Python dict, no code block, no extra quotes) in the EXACT format below:

    {{
        "interest_level": "interested" or "not interested" or "Not Disclosed",
        "education_background": "string or Not Disclosed",
        "professional_experience": "Fresher" or "string" or "Not Disclosed",
        "years_experience": "Fresher" or number or "yes" or 0,
        "expected_ctc": "number LPA or Not Disclosed",
        "current_ctc": "– or number LPA or Not Disclosed",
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

    Example output for Fresher:
    {{
        "interest_level": "interested",
        "education_background": "B.Tech in Computer Science 2023 passout",
        "professional_experience": "Fresher",
        "years_experience": "Fresher",
        "expected_ctc": "4 LPA",
        "current_ctc": "–",
        "shift_willingness": "Yes, willing to work in night shifts",
        "work_preference": "willing to work from office",
        "avg_communication_score": 4.5,
        "score_justification": "The candidate communicated clearly, showed enthusiasm, and maintained professional dialogue throughout.",
        "emma_suggestion": {{
            "fit_decision": "Fit for Role",
            "reasoning": [
                "Strong educational background with relevant degree",
                "Excellent communication skills and positive attitude",
                "Flexible with shift timings and work location"
            ]
        }},
        "summary": "The candidate is a fresh B.Tech graduate in Computer Science from the 2023 batch. They are enthusiastic about starting their career and are looking for their first job opportunity. The candidate expressed strong interest in the role and willingness to work in night shifts. They prefer working from office and have an expected CTC of 4 LPA. Their communication was clear and professional throughout the conversation. They demonstrated good technical knowledge from their academic background. The candidate asked relevant questions about the role and company culture. The conversation concluded positively with the recruiter noting their potential fit for the role."
    }}

    Example output for Experienced:
    {{
        "interest_level": "interested",
        "education_background": "B.Tech in Computer Science",
        "professional_experience": "Software Developer at XYZ Corp",
        "years_experience": 3,
        "expected_ctc": "10 LPA",
        "current_ctc": "7 LPA",
        "shift_willingness": "Yes, open to night shifts",
        "work_preference": "work-from-home",
        "avg_communication_score": 4.3,
        "score_justification": "The candidate spoke fluently, answered clearly, and maintained a professional tone.",
        "emma_suggestion": {{
            "fit_decision": "Fit for Role",
            "reasoning": [
                "Relevant technical experience of 3 years",
                "Strong communication abilities and professional demeanor",
                "Flexible with shift timings and work mode"
            ]
        }},
        "summary": "The candidate is a B.Tech graduate in Computer Science with 3 years of experience at XYZ Corp as a Software Developer. They currently earn 7 LPA and expect 10 LPA. They are open to working night shifts and prefer remote work. The candidate demonstrated strong technical knowledge and good communication skills. They shared specific examples from their work experience that align with the role requirements. The candidate expressed genuine interest in the position and showed flexibility regarding job requirements. The recruiter provided detailed role information, and the candidate confirmed meeting all technical criteria. The conversation ended positively with clear next steps discussed."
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
         * Set `professional_experience` to "Fresher"
         * Set `years_experience` to "Fresher"
         * Set `current_ctc` to "–"
       - If experienced candidate:
         * If they don't specify years but have experience, set to "yes"
         * If they give a number, use that exact number
    6. `avg_communication_score` must be based ONLY on language and clarity in the conversation (0.0–5.0 range).
    7. `score_justification` must explain why the score was given.
    8. Fit Decision Rules:
       For Freshers:
       - ONLY check these mandatory fields: interest_level, education_background, shift_willingness, work_preference
       - If all these fields are provided and the candidate is interested, mark as "Fit for Role"
       - Ignore experience, CTC, and other factors for freshers
       For Experienced Candidates:
       - Consider all fields including professional_experience, years_experience, and CTCs
       - Evaluate based on complete profile
    9. The "summary" must be a clear, concise, minimum 8-sentence overview of the conversation.
    10. Return ONLY valid JSON — no extra text, explanations, or formatting.
    11. Mandatory fields check:
        - For ALL candidates: interest_level, education_background, shift_willingness, work_preference
        - If any mandatory field is "Not Disclosed", mark as "Not Fit for Role"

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
    print("formatted conversation",formatted)
    return "\n".join(formatted)

async def generate_report_from_transcript(call_id: str,db):
    """Generate and store report for a call"""
    transcript = db.call_transcripts.find_one({"ai_call_id": call_id})
    if not transcript:
        raise ValueError(f"No transcript found for callId: {call_id}")
    candidate_id = transcript.get("candidate_id")
    if not candidate_id:
        raise ValueError(f"No candidate_id in transcript for callId: {call_id}")
    conversation = await format_conversation(transcript["messages"])
    print("conversation",conversation)
    report=await extract_info_from_conversation(conversation)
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
        "summary":report_dict.get("summary")
    })
    result = db.call_logs.update_one(
        {"ai_call_id": call_id},
        {"$set": {"summary":report_dict.get("summary")}}
    )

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

    return report_dict

