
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


# async def extract_info_from_conversation(conversation_text):
#     prompt = f"""
#         Given the following candidate-recruiter conversation, extract a structured JSON object in the following dictionary format (no strings surrounding the dictionary):

#         {{
#             "interest_level": "string", 
#             "education_background": "string",
#             "professional_experience": "string",
#             "years_experience": number,
#             "expected_ctc": "number LPA or Not Disclosed",
#             "current_ctc": "number LPA or Not Disclosed",
#             "shift_willingness": "string",
#             "work_preference": "string",
#             "avg_communication_score": float,
#             "score_justification": "string",
#             "emma_suggestion": {{
#                 "fit_decision": "Fit for Role" or "Not Fit for Role" or "Not Disclosed",
#                 "reasoning": [
#                     "bullet point 1",
#                     "bullet point 2",
#                     "bullet point 3"
#                 ]
#             }},
#             "summary": "string or Not Discussed"
#         }}

#         Requirements:
#         - If a field is not mentioned in the conversation, set factual details to "Not Disclosed" and summaries to "Not Discussed".
#         - Make sure that interest field will be interested or not interested.
#         - Ensure all keys are unique and values are deduplicated.
#         - DO NOT infer or fabricate any information. Only include what is explicitly mentioned in the conversation.
#         - All currency values (`expected_ctc`, `current_ctc`) must include the suffix "LPA" and be based ONLY on the conversation. If not available, use `empty`.
#         - `expected_ctc` and `current_ctc` must include the unit "LPA" with the number (e.g., "8 LPA").
#         - `avg_communication_score` must be a float value between 0.0 and 5.0.
#         - Evaluate `avg_communication_score` based on the language and clarity in the provided conversation.
#         - Provide a proper justification in `score_justification`.
#         - In `emma_suggestion.fit_decision`, choose **only one** between "Fit for Role" and "Not Fit for Role" and give reasons for the choosen one in the reasoning field.
#         - In `emma_suggestion.key_decision_metrics`, include **only** the metrics that are explicitly discussed in the conversation.
#         - The "summary" field should be a concise but complete overview of the conversation between the candidate and the recruiter with minimum 8 sentences.
#         - Return **only** a valid JSON object (no Python dictionary, no code block, no quotes).
#         - If user told that he has no experience, then set `years_experience` to 0 otherwise set it to the number of years mentioned in the conversation and also make sure that you didnot manually add the year of experience if they dont tell but if they said they have experience but dont give number of years then make field as yes.
#         Conversation:
#         {conversation_text}
#         """


#     response = openai.ChatCompletion.create(
#         model="gpt-4o-mini",
#         messages=[{"role": "user", "content": prompt}],
#         temperature=0.2
#     )
#     return response['choices'][0]['message']['content']

async def extract_info_from_conversation(conversation_text):
    prompt = f"""
    You are given a transcript of a conversation between a candidate and a recruiter.

    Your task: Extract a structured JSON object (no Python dict, no code block, no extra quotes) in the EXACT format below:

    {{
        "interest_level": "interested" or "not interested" or "Not Disclosed",
        "education_background": "string or Not Disclosed",
        "professional_experience": "string or Not Disclosed",
        "years_experience": number or "yes" or 0,
        "expected_ctc": "number LPA or Not Disclosed",
        "current_ctc": "number LPA or Not Disclosed",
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

    Example output:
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
        "score_justification": "The candidate spoke fluently, answered clearly, and maintained a positive tone.",
        "emma_suggestion": {{
            "fit_decision": "Fit for Role",
            "reasoning": [
                "Relevant technical skills",
                "Good communication abilities",
                "Willing to work required shifts"
            ]
        }},
        "summary": "The candidate is a B.Tech graduate in Computer Science with 3 years of experience at XYZ Corp. They currently earn 7 LPA and expect 10 LPA. They are open to working night shifts and prefer remote work. The candidate demonstrated strong technical knowledge and good communication skills. They expressed interest in the role and showed flexibility in terms of job requirements. The recruiter provided role details, and the candidate confirmed they meet the technical criteria. No concerns were raised during the discussion. The conversation ended positively with the recruiter noting a potential fit."
    }}

    Rules:
    1. If information is missing in the conversation:
       - For factual fields, use "Not Disclosed".
       - For summaries, use "Not Discussed".
    2. The "interest_level" must be either "interested" or "not interested" (or "Not Disclosed" if unknown).
    3. Do not infer or guess. Only use information explicitly mentioned.
    4. All currency values must include "LPA" (e.g., "8 LPA"), otherwise set as "Not Disclosed".
    5. If candidate says "no experience", set `years_experience` to 0.
       - If they say they have experience but do not specify years, set to "yes".
       - If they give a number, use that exact number.
    6. `avg_communication_score` must be based ONLY on language and clarity in the conversation (0.0–5.0 range).
    7. `score_justification` must explain why the score was given.
    8. `emma_suggestion.fit_decision` — choose exactly one option ("Fit for Role" or "Not Fit for Role").
       Provide exactly 3 reasoning bullet points from the conversation.
    9. The "summary" must be a clear, concise, minimum 8-sentence overview of the conversation.
    10. Return ONLY valid JSON — no extra text, explanations, or formatting.
    11. If the candidate does not mention some fields like `interest_level`,`education_background`,`shift_willingness`, `work_preference`, then set them to "Not Disclosed" and also these are mandotory fields so if candidate does not provide this then make this candidate as not fit for role.Do not consider whether the candidate is a fresher or experienced when deciding fit or not fit. Do not reject a candidate just for being a fresher — if they are interested, provide the mandatory details, and demonstrate good communication, then they can be marked as "Fit for Role".Do NOT consider salary (current or expected) as a deciding factor for Fit/Not Fit. If salary details are not disclosed, simply set them as "Not Disclosed" and continue evaluation mainly based on education_background,shift_willingness,work_preference,interest_level for the freshers.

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
    transcript = db.call_transcripts.find_one({"ultravox_call_id": call_id})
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

