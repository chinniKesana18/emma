#app/services/connectorIO.py
import httpx
from fastapi import HTTPException
from typing import List

async def send_connectorio_email(
    subject: str,
    body: str,
    toRecieptents: List[str]
):
    """Send email via ConnectorIO with exact payload structure"""
    payload = {
        "subject": subject,
        "body": body,
        "toRecieptents": toRecieptents
    }

    print(f"Sending email to {toRecieptents} with payload: {payload}")

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                "https://api.connectorapp.io/api/executeAutomaionFlow/recieve-webhook-data/68395ce9d9ce8e58cc0c73bb",
                json=payload,
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()
            return True
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Email sending failed: {str(e)}"
        )