import re
import urllib.parse
from twilio.rest import Client
from twilio.twiml.voice_response import VoiceResponse

class Caller:

    # Replace these with your Twilio account SID and Auth Token
    TWILIO_ACCOUNT_SID = "ACc132c40e4df3175762a69b39800a7691"
    TWILIO_AUTH_TOKEN = "0998ecf1613d2e2cbd584438ef06f5ea"
    TWILIO_PHONE_NUMBER = "+14788456753"
    # INDIAN_PHONE_NUMBER = '+919989347528'  # Replace with your Indian phone number (the one receiving the call)


    client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)

    @staticmethod
    def validate_and_refine_number(phone_number):
        """
        Validates and refines the phone number.
        Adds '+91' if the number is a valid 10-digit Indian number.
        """
        refined_number = re.sub(r"[^\d+]", "", phone_number)  # Remove non-numeric characters

        if refined_number.startswith('+91') and len(refined_number) == 13:
            return refined_number
        elif len(refined_number) == 10 and refined_number.isdigit():
            return '+91' + refined_number
        else:
            raise ValueError("Invalid phone number. Please provide a valid 10-digit number or one starting with '+91'.")

    
    @staticmethod
    def create_client(contact, name=None, email=None):
        callbackurl = "https://chat.nimbleio.ai/rag/twilio-voice"
        params = urllib.parse.urlencode({"name":name,"email":email})
        callbackurl = callbackurl + f"?{params}"
        print(contact, callbackurl)
        
        try:
            # Validate 
            contact = Caller.validate_and_refine_number(contact)
            print(contact)
            # Initiate the call
            call = Caller.client.calls.create(
                to=contact,
                from_=Caller.TWILIO_PHONE_NUMBER,
                #url="https://handler.twilio.com/twiml/EHd8dd2887ca06be90e7a7041e1057fb4d"  # Publicly accessible URL for Voice message
                url = callbackurl
            )
            return {'message': 'Call initiated', 'call_sid': call.sid}
        except Exception as e:
            return {'error': str(e)}