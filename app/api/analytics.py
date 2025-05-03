from fastapi import APIRouter, Depends, Query
from datetime import datetime, date, time
from typing import List
from pydantic import BaseModel
from app.db.client import get_db
from app.core.security import get_current_user
from app.models.schemas import DailyCallSummary

router = APIRouter()


# ----------------------------
# API Route
# ----------------------------
@router.get("/analytics/daily-call-summary", response_model=List[DailyCallSummary])
def daily_call_summary(
    from_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
    to_date: date = Query(..., description="End date (YYYY-MM-DD)"),
    current_user: dict = Depends(get_current_user)
):
    db = get_db()

    from_datetime = datetime.combine(from_date, time.min)
    to_datetime = datetime.combine(to_date, time.max)

    # -------------------- TOTAL INITIATED --------------------
    initiated = list(db.call_logs.aggregate([
        {"$match": {
            "events.event_type": "initiated",
            "created_at": {"$gte": from_datetime, "$lte": to_datetime}
        }},
        {"$group": {
            "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}},
            "total_calls": {"$sum": 1}
        }}
    ]))

    # -------------------- TOTAL RECEIVED (IN-PROGRESS) --------------------
    received = list(db.call_logs.aggregate([
        {"$match": {
            "events.event_type": "in-progress",
            "created_at": {"$gte": from_datetime, "$lte": to_datetime}
        }},
        {"$group": {
            "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}},
            "received_calls": {"$sum": 1}
        }}
    ]))

    # -------------------- Merge Results --------------------
    result = {}

    for i in initiated:
        result[i["_id"]] = {
            "date": i["_id"],
            "total_calls": i["total_calls"],
            "received": 0,
            "not_received": i["total_calls"]
        }

    for r in received:
        if r["_id"] in result:
            result[r["_id"]]["received"] = r["received_calls"]
            result[r["_id"]]["not_received"] = result[r["_id"]]["total_calls"] - r["received_calls"]
        else:
            result[r["_id"]] = {
                "date": r["_id"],
                "total_calls": 0,
                "received": r["received_calls"],
                "not_received": 0
            }

    return list(result.values())
