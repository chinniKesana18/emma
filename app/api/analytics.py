from fastapi import APIRouter, Depends, Query
from datetime import datetime, date, time
from typing import List

from app.constants import ALLOWED_OUTCOMES
from app.db.client import get_db
from app.core.security import get_current_user
from app.models.schemas import DailyCallSummary, CallDurationSummary, CallOutcomeDistribution

router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"]
)

# ----------------------------
# API Route
# ----------------------------
@router.get("/daily-call-summary",
            response_model=List[DailyCallSummary],
            summary="Daily Call Summary",
            description="Provides total calls, received and not received calls on daily basis."
)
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



@router.get("/call-duration-summary",
            response_model=List[CallDurationSummary],
            summary="Call Duration Summary",
            description="Provides total and average call duration on daily basis."
)

def call_duration_summary(
    from_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
    to_date: date = Query(..., description="End date (YYYY-MM-DD)"),
    current_user: dict = Depends(get_current_user)
):
    db = get_db()

    from_datetime = datetime.combine(from_date, time.min)
    to_datetime = datetime.combine(to_date, time.max)

    # Aggregate completed calls with duration
    pipeline = [
        {"$match": {
            "events.event_type": "completed",
            "created_at": {"$gte": from_datetime, "$lte": to_datetime},
            "call_duration": {"$exists": True, "$gt": 0}
        }},
        {"$group": {
            "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}},
            "total_duration": {"$sum": "$call_duration"},
            "avg_duration": {"$avg": "$call_duration"},
            "call_count": {"$sum": 1}
        }},
        {"$sort": {"_id": 1}}
    ]

    result = db.call_logs.aggregate(pipeline)

    summary = []
    for item in result:
        summary.append({
            "date": item["_id"],
            "total_duration": item["total_duration"],
            "average_duration": round(item["avg_duration"], 2)
        })

    return summary

# ----------------------------
# Call Outcome Distribution API
# ----------------------------

@router.get(
    "/call-outcome-distribution",
    response_model=List[CallOutcomeDistribution],
    summary="Call Outcome Distribution",
    description="Provides distribution of valid call outcomes for completed calls."
)
def call_outcome_distribution(
    from_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
    to_date: date = Query(..., description="End date (YYYY-MM-DD)"),
    current_user: dict = Depends(get_current_user)
):
    db = get_db()
    from_datetime = datetime.combine(from_date, time.min)
    to_datetime = datetime.combine(to_date, time.max)

    # Allowed outcomes (business outcomes only)


    pipeline = [
        {"$match": {
            "call_outcome": {"$in": ALLOWED_OUTCOMES},
            "created_at": {"$gte": from_datetime, "$lte": to_datetime}
        }},
        {"$group": {
            "_id": "$call_outcome",
            "count": {"$sum": 1}
        }},
        {"$sort": {"count": -1}}
    ]

    result = db.call_logs.aggregate(pipeline)

    outcomes = []
    for item in result:
        outcomes.append({
            "outcome": item["_id"],
            "count": item["count"]
        })

    return outcomes
