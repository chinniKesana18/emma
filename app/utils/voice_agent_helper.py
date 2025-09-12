# app/utils/ultravox_helper.py

import os
import requests
from app.core.logger import logger
from dotenv import load_dotenv

load_dotenv()

ULTRAVOX_API_URL = os.getenv("ULTRAVOX_API_URL")
ULTRAVOX_API_KEY = os.getenv("ULTRAVOX_API_KEY")
NGROK_URL = os.getenv("NGROK_URL")


# Validation
if not ULTRAVOX_API_URL or not ULTRAVOX_API_KEY:
    logger.error("ULTRAVOX_API_URL or ULTRAVOX_API_KEY not set in environment!")

if not NGROK_URL:
    logger.error("NGROK_URL is not set in environment!")


def get_voice_agent_config(prompt: str) -> dict:
    """
    Builds the Ultravox call configuration payload with tool function calling (schedule/reschedule).
    """
    return {
        "systemPrompt": prompt,
        "model": "fixie-ai/ultravox-70B",
        "voice": "Saavi-English-Indian",
        "temperature": 0.3,
        "firstSpeaker": "FIRST_SPEAKER_AGENT",
        "languageHint": "en-IN",
        "medium": {
            "exotel": {}
        },
        "inactivityMessages": [
            {
                "duration": "10s",
                "message": "Are you still there?"
            },
            {
                "duration": "5s",
                "message": "If there's nothing else, may I end the call?"
            },
            {
                "duration": "1s",
                "message": "Thank you for calling. Have a great day. Goodbye.",
                "endBehavior": "END_BEHAVIOR_HANG_UP_SOFT"
            }
        ],
        "experimentalSettings": {
            "backgroundNoiseFilter": True,
            "dynamicEndpointing": True
        },
        "vadSettings": {
            "turnEndpointDelay": "0.512s",  #0.384
            "minimumTurnDuration": "0s",#0s
            "minimumInterruptionDuration": "0.09s", #0.09s (90ms)
            "frameActivationThreshold": 0.1 # 0.1
        },
        "selectedTools": [
            {
                "temporaryTool": {
                    "modelToolName": "store_uninterested_candidates",
                    "description": "Use this tool **only when the candidate explicitly states they are not interested**. It will:"
                    "1. Mark the candidate as 'Not Interested'."
                    "2. Update the candidate status in the system."
                    "3. Ensure no further follow-ups are scheduled for this candidate.",
                    "automaticParameters": [
                        {
                            "name": "callId",
                            "location": "PARAMETER_LOCATION_BODY",
                            "knownValue": "KNOWN_PARAM_CALL_ID"
                        }
                    ],
                    "dynamicParameters": [
                        {
                            "name": "candidate_id",
                            "location": "PARAMETER_LOCATION_BODY",
                            "schema": {
                                "type": "string",
                                "description": "The unique ID of the candidate to mark as not interested."
                            },
                            "required": True
                        }
                    ],
                    "http": {
                        "baseUrlPattern": f"{NGROK_URL}/calls/store_uninterested_candidates",
                        "httpMethod": "POST"
                    }
                }
            },
            {
                "temporaryTool": {
                    "modelToolName": "scheduleCallback",
                    "description": "Schedule a callback when the candidate is not available right now. Ask them when they would be available and schedule accordingly.",
                    "automaticParameters": [
                        {
                            "name": "call_id",
                            "location": "PARAMETER_LOCATION_BODY",
                            "knownValue": "KNOWN_PARAM_CALL_ID"
                        }
                    ],
                    "dynamicParameters": [
                        {
                            "name": "candidate_id",
                            "location": "PARAMETER_LOCATION_BODY",
                            "schema": {
                                "type": "string",
                                "description": "candidates's id for the getting candidate data"
                            },
                            "required": True
                        },
                        {
                            "name": "schedule_time",
                            "location": "PARAMETER_LOCATION_BODY",
                            "schema": {
                                "type": "string",
                                "description": "The time to schedule the callback in any of the following formats:\n\n" +
                                    "- If the candidate says 'today at 5 PM', send 'today 17:00'\n" +
                                    "- If they say 'tomorrow at 3 PM', send 'tomorrow 15:00'\n" +
                                    "- If they say a specific date and time, send in 'YYYY-MM-DD HH:MM' format, e.g., '2025-08-10 14:30'\n" +
                                    "- If they say things like:\n" +
                                    "   - 'Schedule 2 hours later' → send '2 hours later'\n" +
                                    "   - 'Call me after 1 and a half hour' → send '1.5 hour'\n" +
                                    "   - 'After 45 minutes' → send '45 minutes'\n" +
                                    "   - 'In 2 hours 15 minutes' → send '2 hours 15 minutes'\n" +
                                    "   - '1 hour 30 minutes from now' → send '1.5 hour'\n" +
                                    "   - 'next day 9am' → send 'tomorrow 09:00'\n\n" +
                                    "The backend will automatically convert these phrases into a proper schedule time format."
                            },
                            "required": True
                        }
                    ],
                    "http": {
                        "baseUrlPattern": f"{NGROK_URL}/calls/schedule-callback",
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
                                "description": "A full summary of the conversation."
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
                "toolName": "hangUp"
            }
        ]
    }


def create_voice_agent_call(payload: dict) -> dict:

    try:
        # logger.info(f"Creating voice agent call with payload: {payload}")
        logger.info(f"Creating voice agent call with payload: in helpers" )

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
        logger.info(f"voice agent call created successfully. Response: data response from ultravox in helpers response")
        return data

    except requests.RequestException as e:
        print(f"issue while creating call: {e}")
        logger.error(f" Error creating Ultravox call: {e}")
        return None

