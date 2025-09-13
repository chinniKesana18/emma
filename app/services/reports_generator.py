import ast 
import os

import json
from app.core.logger import logger
from openai import AsyncOpenAI
from io import BytesIO
import httpx

from dotenv import load_dotenv
load_dotenv()

OPENAI_KEY = os.getenv("OPENAI_API_KEY")
EXOTEL_TOKEN= os.getenv("EXOTEL_API_TOKEN")
EXOTEL_KEY= os.getenv("EXOTEL_API_KEY")


client = AsyncOpenAI(api_key=OPENAI_KEY)


async def extract_info_from_conversation(conversation_text):
    prompt = f"""

    You are given a transcript of a conversation between a candidate and a recruiter.

    Your task is to decide if the transcript contains enough data to determine whether the candidate is "Fit" or "Not Fit" for the role. 
    Special note:
    - All fields are mandatory except current_ctc when you make the transcription_text as "complete" or Not.
    - In such cases, you must mark "transcription_text" properly. 
    - If the transcript does not contain enough information to evaluate fit (mandatory+ additional fields(if user is fresher then dont consider current ctc but if user is experienced then check that also) missing), then you must set "transcription_text": "Incomplete" and give the reason in "reason_for_incomplete".
    - If required fields are missing but no negatives, then it must be conversation_finished is "false", even if the call got cutoff or ended.

    Conversation:

    Your task: Extract a structured JSON object (no Python dict, no code block, no extra quotes) in the EXACT format below:

    {{
        "interest_level": "interested" or "not interested" or "Not Disclosed",
        "education_background": "Highest qualification mentioned (e.g., 'B.Tech in Computer Science', 'MBA', 'B.Sc Physics') or 'Not Disclosed'",
        "professional_experience": "Fresher" or "string" or "Not Disclosed",
        "years_experience": "Fresher" or number or "yes" or 0,
        "expected_ctc": "number LPA or Not Disclosed",
        "current_ctc": "– or number LPA or Not Disclosed",
        "shift_willingness": "Yes" or "No" or "Not Disclosed" or "comfortable with" or "Not comfortable" or "Not Disclosed",
        "work_preference": "Work from office" or "Hybrid" or "Remote" or "Not Disclosed",
        "location": "Bangalore" or "Chennai" or "Other city name" or "Not Disclosed",
        "relocation_willingness": "Yes" or "No" or "Not Disclosed",
        "f2f_weekday_availability": "Yes" or "No" or "Not Disclosed",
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
        "summary": "string or Not Discussed",
        "transcription_text": "complete or Incomplete",
        "reason_for_incomplete": "string or Not Applicable",
        "conversation_finished": true or false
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
            1. Mandatory fields: interest_level, education_background, shift_willingness, work_preference, location, f2f_weekday_availability
            2. Evaluation logic:
                - interest_level must be "interested"; otherwise → "Not Fit for Role".
                - shift_willingness:
                    * If negative (e.g., "not comfortable", "no") → "Not Fit for Role".
                - work_preference:
                    * "Work from office" or "Hybrid" → acceptable.
                    * Else → "Not Fit for Role".
                - education_background must not be "Not Disclosed"; otherwise → "Not Fit for Role".
                - location:
                    * If "Bangalore" or "Chennai" → acceptable.
                    - If relocation_willingness = "Yes" → acceptable.
                    - Else → "Not Fit for Role".
                    - if users is not from bangalore or chennai then check relocation_willingness if it is yes then only consider it as acceptable otherwise "Not Fit for Role".
                - f2f_weekday_availability must be "Yes", otherwise "Not Fit for Role".
                - Only if all mandatory fields are positive → "Fit for Role".

            Experienced Candidates:
            1. Mandatory fields: interest_level, education_background, shift_willingness, work_preference, location, f2f_weekday_availability
            2. Additional fields: professional_experience, years_experience, current_ctc, expected_ctc
            3. Evaluation logic:
                - If any mandatory field is "Not Disclosed" or negative → "Not Fit for Role".
                - Experience:
                    * If number given → use it.
                    * If unspecified but experienced → set as "yes".
                - CTC fields:
                    * If not disclosed → do not disqualify automatically, evaluate skills & experience.
                - interest_level = "not interested" → "Not Fit for Role".
                - shift_willingness & work_preference same rules as freshers.
                - location:
                    - If "Bangalore" or "Chennai" → acceptable.
                    - If relocation_willingness = "Yes" → acceptable.
                    - Else → "Not Fit for Role".
                    - if users is not from bangalore or chennai then check relocation_willingness if it is yes then only consider it as acceptable otherwise "Not Fit for Role".
                - f2f_weekday_availability must be "Yes", otherwise "Not Fit for Role".
            4. Final decision:
                - All mandatory fields positive/acceptable, plus skills/experience reasonable → "Fit for Role".
                - Any negative field → "Not Fit for Role".
        11. Interest Level Rule (very important):
            - "interest_level" must capture the candidate's INITIAL or stated interest in the role.
            - If the candidate shows interest at any point, set "interest_level": "interested" 
            (even if they later reject due to shift/work preference or other conditions).
            - Do NOT change "interest_level" to "not interested" based on shift or work preference responses.
            - Rejections due to shifts, work preference, or conditions must be reflected only in:
                - "shift_willingness"
                - "work_preference"
                - "location"
                - "relocation_willingness"
                - "f2f_weekday_availability"
                - "emma_suggestion.fit_decision" = "Not Fit for Role"

    ### Conversation Finished Rule (important):
        "conversation_finished" does NOT mean the call ended. It is a logical decision flag. 
        - `"conversation_finished" = true` if:  
        1. All required fields are filled (not `"Not Disclosed"`), OR  
        2. Any required field has a **negative response** (e.g., `"not interested"`, `"not willing"`, `"cannot"`, `"no"`).  

        - `"conversation_finished" = false` only if:  
        - Some required fields are missing/`"Not Disclosed"`, **AND**  
        - None of the required fields are negative.It means
            -The candidate did not reject/deny anything.
            -They either gave positive answers or left some fields blank i.e "Not Disclosed".  
        - Even if the call ends, drops, or is cutoff midway → it must still be `"false"` if required fields are missing and no negatives were given.
        Examples:  
        - All fields filled positively → true  
        - One field negative (e.g., `"not interested"`) → true  
        - Missing fields but no negatives → false  

    IMPORTANT INSTRUCTION (STRICTLY FOLLOW):
    - Return ONLY the JSON object. No explanations, no apologies, no additional text.
    - Do NOT return a Python dictionary or code block. Just the raw JSON.
    - Ensure the JSON is valid and parsable.
     
    {conversation_text}
    """

    # response = openai.ChatCompletion.create(
    #     model="gpt-4o-mini",
    #     messages=[{"role": "user", "content": prompt}],
    #     temperature=0.2
    # )
    # return response['choices'][0]['message']['content']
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

    # cleaned = clean_candidate_report(data)
    return data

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
    return report

#from exotel audio url we have to generate the report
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
            "education_background": "Highest qualification mentioned (e.g., 'B.Tech in Computer Science', 'MBA', 'B.Sc Physics') or 'Not Disclosed'",
            "professional_experience": "Fresher" or "string" or "Not Disclosed",
            "years_experience": "Fresher" or number or "yes" or 0,
            "expected_ctc": "number LPA or Not Disclosed",
            "current_ctc": "– or number LPA or Not Disclosed or -",
            "shift_willingness": "Yes" or "No" or "Not Disclosed" or "comfortable with" or "Not comfortable" or "Not Disclosed",
            "work_preference": "Work from office" or "Hybrid" or "Remote" or "Not Disclosed",
            "location": "Bangalore" or "Chennai" or "Other city name" or "Not Disclosed",
            "relocation_willingness": "Yes" or "No" or "Not Disclosed",
            "f2f_weekday_availability": "Yes" or "No" or "Not Disclosed",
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
            "summary": "string or Not Discussed",
            "conversation_finished": true or false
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
                1. Mandatory fields: interest_level, education_background, shift_willingness, work_preference, location, f2f_weekday_availability
                2. Evaluation logic:
                    - interest_level must be "interested"; otherwise → "Not Fit for Role".
                    - shift_willingness:
                        * If negative (e.g., "not comfortable", "no") → "Not Fit for Role".
                    - work_preference:
                        * "Work from office" or "Hybrid" → acceptable.
                        * Else → "Not Fit for Role".
                    - education_background must not be "Not Disclosed"; otherwise → "Not Fit for Role".
                     location:
                        - If "Bangalore" or "Chennai" → acceptable.
                        - If relocation_willingness = "Yes" → acceptable.
                        - Else → "Not Fit for Role".
                        - if users is not from bangalore or chennai then check relocation_willingness if it is yes then only consider it as acceptable otherwise "Not Fit for Role".
                    - f2f_weekday_availability must be "Yes", otherwise "Not Fit for Role".
                    - Only if all mandatory fields are positive → "Fit for Role".

                Experienced Candidates:
                1. Mandatory fields: interest_level, education_background, shift_willingness, work_preference, location, f2f_weekday_availability
                2. Additional fields: professional_experience, years_experience, current_ctc, expected_ctc
                3. Evaluation logic:
                    - If any mandatory field is "Not Disclosed" or negative → "Not Fit for Role".
                    - Experience:
                        * If number given → use it.
                        * If unspecified but experienced → set as "yes".
                    - CTC fields:
                        * If not disclosed → do not disqualify automatically, evaluate skills & experience.
                    - interest_level = "not interested" → "Not Fit for Role".
                    - shift_willingness & work_preference same rules as freshers.
                     location:
                        - If "Bangalore" or "Chennai" → acceptable.
                        - If relocation_willingness = "Yes" → acceptable.
                        - Else → "Not Fit for Role".
                        - if users is not from bangalore or chennai then check relocation_willingness if it is yes then only consider it as acceptable otherwise "Not Fit for Role".
                    - f2f_weekday_availability must be "Yes", otherwise "Not Fit for Role".
                4. Final decision:
                    - All mandatory fields positive/acceptable, plus skills/experience reasonable → "Fit for Role".
                    - Any negative field → "Not Fit for Role".
            11. Interest Level Rule (very important):
                - "interest_level" must capture the candidate's INITIAL or stated interest in the role.
                - If the candidate shows interest at any point, set "interest_level": "interested" 
                (even if they later reject due to shift/work preference or other conditions).
                - Do NOT change "interest_level" to "not interested" based on shift or work preference responses.
                - Rejections due to shifts, work preference, or conditions must be reflected only in:
                    - "shift_willingness"
                    - "work_preference"
                    - "location"
                    - "relocation_willingness"
                    - "f2f_weekday_availability"
                    - "emma_suggestion.fit_decision" = "Not Fit for Role"
            
        ### Conversation Finished Rule (important):
            "conversation_finished" does NOT mean the call ended. It is a logical decision flag. 
            - `"conversation_finished" = true` if:  
            1. All required fields are filled (not `"Not Disclosed"`), OR  
            2. Any required field has a **negative response** (e.g., `"not interested"`, `"not willing"`, `"cannot"`, `"no"`).  

            - `"conversation_finished" = false` only if:  
            - Some required fields are missing/`"Not Disclosed"`, **AND**  
            - None of the required fields are negative.It means
                -The candidate did not reject/deny anything.
                -They either gave positive answers or left some fields blank i.e "Not Disclosed".  
            - Even if the call ends, drops, or is cutoff midway → it must still be `"false"` if required fields are missing and no negatives were given.
            Examples:  
            - All fields filled positively → true  
            - One field negative (e.g., `"not interested"`) → true  
            - Missing fields but no negatives → false  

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

        # cleaned = clean_candidate_report(data)
        return data
    except Exception as e:
        return {"error": str(e)}
