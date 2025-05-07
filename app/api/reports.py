# app/api/reports.py

from fastapi import APIRouter, HTTPException
from app.services.report_generator import generate_screening_report

router = APIRouter()

@router.post("/calls/{call_sid}/generate_report")
async def generate_report(call_sid: str):
    try:
        report = generate_screening_report(call_sid)
        return {"status": "success", "report": report.get("report_markdown")}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
