# app/utils/twilio_helper.py

import os

from app.core.logger import logger
from twilio.rest import Client
from dotenv import load_dotenv

load_dotenv()

def initiate_twilio_call(join_url: str, phone_number: str) -> str:
    client = Client(os.getenv("TWILIO_ACCOUNT_SID"), os.getenv("TWILIO_AUTH_TOKEN"))
    domain_url = os.getenv("NGROK_URL")
    logger.info(f"Join URL is: {join_url}")
    twiml = f"""<Response><Connect><Stream url="{join_url}"/></Connect></Response>"""
    logger.info(f"TwiML used: {twiml}")

    call = client.calls.create(
        twiml=twiml,
        to=phone_number,
        from_=os.getenv("TWILIO_PHONE_NUMBER"),
        status_callback=f"{domain_url}/webhooks/status",
        recording_status_callback=f"{domain_url}/webhooks/recording",
        status_callback_event=["initiated", "ringing", "answered", "completed"],
        status_callback_method="POST",
        record=False
    )
    return call.sid

