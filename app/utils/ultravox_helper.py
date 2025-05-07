# app/utils/ultravox_helper.py

import os
import requests
from app.core.logger import logger
from dotenv import load_dotenv

load_dotenv()

ULTRAVOX_API_URL = os.getenv("ULTRAVOX_API_URL")
ULTRAVOX_API_KEY = os.getenv("ULTRAVOX_API_KEY")
NGROK_URL = os.getenv("NGROK_URL")

SYSTEM_PROMPT = (
    "You are Emma, an AI recruiter. Your job is to talk to candidates in a polite and friendly manner. "
    "Your goal is to find out if the candidate is interested in the job opportunity. Based on the conversation, "
    "you must decide the outcome of the call and take the appropriate action. "
    "If they are interested, schedule the interview. If not interested, mark as not interested and end the call politely. "
    "If they want to talk later, mark the call as rescheduled."
)
# Validation
if not ULTRAVOX_API_URL or not ULTRAVOX_API_KEY:
    logger.error("ULTRAVOX_API_URL or ULTRAVOX_API_KEY not set in environment!")

if not NGROK_URL:
    logger.error("NGROK_URL is not set in environment!")


def get_ultravox_config(prompt: str) -> dict:
    """
    Builds the Ultravox call configuration payload with tool function calling (schedule/reschedule).
    """
    return {
        "systemPrompt": SYSTEM_PROMPT,
        "model": "fixie-ai/ultravox-70B",
        "voice": "Monika-English-Indian",
        "temperature": 0.2,
        "firstSpeaker": "FIRST_SPEAKER_USER",
        "languageHint": "en-IN",
        "medium": {"twilio": {}},
        "selectedTools": [
            {
                "temporaryTool": {
                    "modelToolName": "scheduleInterview",
                    "description": "Schedule interview when candidate agrees.",
                    "automaticParameters": [
                        {
                            "name": "call_sid",
                            "location": "PARAMETER_LOCATION_BODY",
                            "knownValue": "KNOWN_PARAM_CALL_ID"
                        }
                    ],
                    "http": {
                        "baseUrlPattern": f"{NGROK_URL}/calls/schedule_interview",
                        "httpMethod": "POST"
                    }
                }
            },
            {
                "temporaryTool": {
                    "modelToolName": "rescheduleCall",
                    "description": "Reschedule call when candidate asks for later.",
                    "automaticParameters": [
                        {
                            "name": "call_sid",
                            "location": "PARAMETER_LOCATION_BODY",
                            "knownValue": "KNOWN_PARAM_CALL_ID"
                        }
                    ],
                    "http": {
                        "baseUrlPattern": f"{NGROK_URL}/calls/reschedule_call",
                        "httpMethod": "POST"
                    }
                }
            },
            {
                "temporaryTool": {
                    "modelToolName": "sendConversationSummary",
                    "description": "Use this tool at the end of a conversation to send the caller a summary of the conversation.",
                    "automaticParameters": [
                        {
                            "name": "callId",
                            "location": "PARAMETER_LOCATION_BODY",
                            "knownValue": "KNOWN_PARAM_CALL_ID"
                        }
                        ],
                    "dynamicParameters": [
                        {
                            "name": "summary",
                            "location": "PARAMETER_LOCATION_BODY",
                            "schema": {
                                "type": "string",
                                "description": "A 2-3 sentence summary of the conversation."
                            },
                            "required": True
                        }
                    ],
                    "http": {
                        "baseUrlPattern": f"{NGROK_URL}/calls/save_summary",
                        "httpMethod": "POST"
                    }
                }
            },
            {
                "temporaryTool": {
                    "modelToolName": "saveTranscript",
                    "description": (
                        "Call this tool every time you finish an utterance (agent) or "
                        "receive one (user) so the backend can persist the transcript."
                    ),
                    "automaticParameters": [
                        {"name": "callId",
                         "location": "PARAMETER_LOCATION_BODY",
                         "knownValue": "KNOWN_PARAM_CALL_ID"}
                    ],
                    "dynamicParameters": [
                        {"name": "text", "location": "PARAMETER_LOCATION_BODY",
                         "schema": {"type": "string"}, "required": True},
                        {"name": "role", "location": "PARAMETER_LOCATION_BODY",
                         "schema": {"type": "string",
                                    "enum": ["user", "agent"]}, "required": True},
                        {"name": "medium", "location": "PARAMETER_LOCATION_BODY",
                         "schema": {"type": "string",
                                    "enum": ["voice", "text"]}, "required": True},
                        {"name": "final", "location": "PARAMETER_LOCATION_BODY",
                         "schema": {"type": "boolean"}, "required": True},
                        {"name": "ordinal", "location": "PARAMETER_LOCATION_BODY",
                         "schema": {"type": "integer"}, "required": True}
                    ],
                    "http": {
                        "baseUrlPattern": f"{NGROK_URL}/calls/save_transcript",
                        "httpMethod": "POST"
                    }
                }
            }

        ]
    }


def create_ultravox_call(payload: dict) -> dict:

    try:
        logger.info(f"Creating Ultravox call with payload: {payload}")

        response = requests.post(
            ULTRAVOX_API_URL,
            json=payload,
            headers={
                "Content-Type": "application/json",
                "X-API-Key": ULTRAVOX_API_KEY
            },
            timeout=10
        )
        response.raise_for_status()

        data = response.json()
        logger.info(f"Ultravox call created successfully. Response: {data}")
        return data

    except requests.RequestException as e:
        print(f"issue while creating call: {e}")
        logger.error(f" Error creating Ultravox call: {e}")
        return None
