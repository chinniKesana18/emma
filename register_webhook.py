import requests,os
from dotenv import load_dotenv
load_dotenv()

ULTRAVOX_API_KEY = os.getenv('ULTRAVOX_API_KEY')
WEBHOOK_URL = "https://adapted-especially-liger.ngrok-free.app/calls/transcriptions"  # Update with your ngrok/public URL

def register_webhook():
    url = "https://api.ultravox.ai/api/webhooks"
    payload = {
        "url": WEBHOOK_URL,
        "secrets": ["123456"],  # Set your secret key for verification
        "events": ["call.ended"]
    }
    headers = {
        "X-API-Key": ULTRAVOX_API_KEY,
        "Content-Type": "application/json"
    }

    response = requests.post(url, json=payload, headers=headers)
    
    if response.status_code == 201:
        print("Webhook registered successfully:", response.json())
    else:
        print(f"Failed to register webhook: {response.status_code}", response.text)

if __name__ == "__main__":
    register_webhook()
