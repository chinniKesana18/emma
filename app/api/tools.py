# app/api/tools.py
from fastapi import APIRouter, HTTPException, Depends
from app.db.client import get_db
from app.core.logger import logger
from datetime import datetime, timezone
from app.utils.call_outcome import get_call_outcome, CallOutcomeEnum


router = APIRouter()

@router.post("/calls/schedule_interview")
async def schedule_interview(payload: dict):
    call_sid = payload.get("call_sid")
    if not call_sid:
        return {"error": "Missing call_sid"}

    db = get_db()
    db.call_logs.update_one(
        {"call_sid": call_sid},
        {"$set": {
            "call_outcome": get_call_outcome(CallOutcomeEnum.interview_scheduled),
            "updated_at": datetime.now(timezone.utc)
        }}
    )

    logger.info(f"Interview Scheduled for call_sid: {call_sid}")
    return {"message": "Interview scheduled successfully."}


@router.post("/calls/reschedule_call")
async def reschedule_call(payload: dict):
    ultravox_call_id = payload.get("call_sid")  # LLM will send this
    logger.info(f"Payload received: {payload}")

    if not ultravox_call_id:
        raise HTTPException(status_code=400, detail="Missing call_id")

    db = get_db()
    call_doc = db.call_logs.find_one({"ultravox_call_id": ultravox_call_id})

    if not call_doc:
        raise HTTPException(status_code=404, detail="Call document not found")

    db.call_logs.update_one(
        {"_id": call_doc["_id"]},
        {"$set": {
            "call_outcome": get_call_outcome(CallOutcomeEnum.call_rescheduled),
            "updated_at": datetime.now(timezone.utc)
        }}
    )

    logger.info(f"Call Rescheduled for Ultravox Call ID: {ultravox_call_id}")
    return {"message": "Call rescheduled successfully", "ultravox_call_id": ultravox_call_id}


@router.post("/calls/save_summary")
async def save_summary(payload: dict):
    logger.info(f"Save Summary Function called with Payload of: {payload}")
    ultravox_call_id = payload.get("callId")
    logger.info(f"Save Summary Called on ultravox id: {ultravox_call_id}")
    summary_text = payload.get("summary")


    if not ultravox_call_id or not summary_text:
        raise HTTPException(status_code=400, detail="Missing callId or conversationSummary")

    db = get_db()
    result = db.call_logs.update_one(
        {"ultravox_call_id": ultravox_call_id},
        {"$set": {
            "call_summary": summary_text,
            "updated_at": datetime.now(timezone.utc)
        }}
    )

    if result.modified_count == 0:
        logger.warning(f"No matching call log found for Ultravox Call ID: {ultravox_call_id}")

    logger.info(f"Summary saved for Ultravox Call ID: {ultravox_call_id}")
    return {"message": "Summary saved", "ultravox_call_id": ultravox_call_id}

# app/api/calls.py  (same file as /schedule_interview & friends)

@router.post("/calls/save_transcript")
async def save_transcript(payload: dict, db = Depends(get_db)):
    call_id  = payload.get("callId")
    text     = payload.get("text")
    role     = payload.get("role")
    medium   = payload.get("medium")
    is_final = payload.get("final", True)
    ordinal  = payload.get("ordinal")

    if not all([call_id, text, role, medium, ordinal is not None]):
        raise HTTPException(status_code=400, detail="Missing transcript fields")

    # store only final utterances to avoid dupes
    if is_final:
        db.call_logs.update_one(
            {"call_sid": call_id},
            {
              "$push": { "transcripts": {
                  "text": text,
                  "role": role,
                  "medium": medium,
                  "ordinal": ordinal,
                  "ts": datetime.now(timezone.utc)
              }},
              "$set": { "last_updated": datetime.now(timezone.utc) }
            },
            upsert=True
        )

    return {"status": "ok"}


