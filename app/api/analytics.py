from fastapi import APIRouter, Depends, Query
from datetime import datetime, date, time
from typing import List

from app.constants import ALLOWED_OUTCOMES
from app.db.client import get_db
from app.core.security import get_current_user
from app.models.analytics import APIResponse, DailyBreakdownItem, CallSummary, CallSummaryResponseData, DateRange
from app.models.callduration_model import CallDurationBreakdownItem, APIResponseCallDuration, \
    CallDurationSummaryResponseData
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
# def daily_call_summary(
#     from_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
#     to_date: date = Query(..., description="End date (YYYY-MM-DD)"),
#     current_user: dict = Depends(get_current_user)
# ):
#     db = get_db()
#
#     from_datetime = datetime.combine(from_date, time.min)
#     to_datetime = datetime.combine(to_date, time.max)
#
#     # -------------------- TOTAL INITIATED --------------------
#     initiated = list(db.call_logs.aggregate([
#         {"$match": {
#             "events.event_type": "initiated",
#             "created_at": {"$gte": from_datetime, "$lte": to_datetime}
#         }},
#         {"$group": {
#             "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}},
#             "total_calls": {"$sum": 1}
#         }}
#     ]))
#
#     # -------------------- TOTAL RECEIVED (IN-PROGRESS) --------------------
#     received = list(db.call_logs.aggregate([
#         {"$match": {
#             "events.event_type": "in-progress",
#             "created_at": {"$gte": from_datetime, "$lte": to_datetime}
#         }},
#         {"$group": {
#             "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}},
#             "received_calls": {"$sum": 1}
#         }}
#     ]))
#
#     # -------------------- Merge Results --------------------
#     result = {}
#
#     for i in initiated:
#         result[i["_id"]] = {
#             "date": i["_id"],
#             "total_calls": i["total_calls"],
#             "received": 0,
#             "not_received": i["total_calls"]
#         }
#
#     for r in received:
#         if r["_id"] in result:
#             result[r["_id"]]["received"] = r["received_calls"]
#             result[r["_id"]]["not_received"] = result[r["_id"]]["total_calls"] - r["received_calls"]
#         else:
#             result[r["_id"]] = {
#                 "date": r["_id"],
#                 "total_calls": 0,
#                 "received": r["received_calls"],
#                 "not_received": 0
#             }
#
#     return list(result.values())

# def daily_call_summary(
#         from_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
#         to_date: date = Query(..., description="End date (YYYY-MM-DD)"),
#         current_user: dict = Depends(get_current_user)
# ):
#     db = get_db()
#
#     from_datetime = datetime.combine(from_date, time.min)
#     to_datetime = datetime.combine(to_date, time.max)
#
#     # -------------------- TOTAL INITIATED --------------------
#     initiated = list(db.call_logs.aggregate([
#         {"$match": {
#             "events.event_type": "initiated",
#             "created_at": {"$gte": from_datetime, "$lte": to_datetime}
#         }},
#         {"$group": {
#             "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}},
#             "total_calls": {"$sum": 1}
#         }}
#     ]))
#
#     # -------------------- TOTAL RECEIVED (IN-PROGRESS) --------------------
#     received = list(db.call_logs.aggregate([
#         {"$match": {
#             "events.event_type": "in-progress",
#             "created_at": {"$gte": from_datetime, "$lte": to_datetime}
#         }},
#         {"$group": {
#             "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}},
#             "received_calls": {"$sum": 1}
#         }}
#     ]))
#
#     # -------------------- Merge Results --------------------
#     daily_data = {}
#
#     for i in initiated:
#         daily_data[i["_id"]] = {
#             "date": i["_id"],
#             "totalCalls": i["total_calls"],
#             "receivedCalls": 0,
#             "missedCalls": i["total_calls"]
#         }
#
#     for r in received:
#         if r["_id"] in daily_data:
#             daily_data[r["_id"]]["receivedCalls"] = r["received_calls"]
#             daily_data[r["_id"]]["missedCalls"] = daily_data[r["_id"]]["totalCalls"] - r["received_calls"]
#         else:
#             daily_data[r["_id"]] = {
#                 "date": r["_id"],
#                 "totalCalls": 0,
#                 "receivedCalls": r["received_calls"],
#                 "missedCalls": 0
#             }
#
#     # Add percentages to each day
#     daily_breakdown = []
#     for date, data in sorted(daily_data.items()):
#         if data["totalCalls"] > 0:
#             received_percentage = round((data["receivedCalls"] / data["totalCalls"]) * 100, 1)
#             missed_percentage = round((data["missedCalls"] / data["totalCalls"]) * 100, 1)
#         else:
#             received_percentage = 0.0
#             missed_percentage = 0.0
#
#         daily_breakdown.append({
#             "date": data["date"],
#             "totalCalls": data["totalCalls"],
#             "receivedCalls": data["receivedCalls"],
#             "missedCalls": data["missedCalls"],
#             "receivedPercentage": received_percentage,
#             "missedPercentage": missed_percentage
#         })
#
#     # Calculate summary totals
#     total_calls = sum(day["totalCalls"] for day in daily_breakdown)
#     total_received = sum(day["receivedCalls"] for day in daily_breakdown)
#     total_missed = sum(day["missedCalls"] for day in daily_breakdown)
#
#     if total_calls > 0:
#         received_percentage = round((total_received / total_calls) * 100, 1)
#         missed_percentage = round((total_missed / total_calls) * 100, 1)
#     else:
#         received_percentage = 0.0
#         missed_percentage = 0.0
#
#     # Build the complete response
#     response = {
#         "success": True,
#         "data": {
#             "summary": {
#                 "totalCalls": total_calls,
#                 "receivedCalls": total_received,
#                 "missedCalls": total_missed,
#                 "receivedPercentage": received_percentage,
#                 "missedPercentage": missed_percentage
#             },
#             "dateRange": {
#                 "startDate": from_date.isoformat(),
#                 "endDate": to_date.isoformat()
#             },
#             "dailyBreakdown": daily_breakdown
#         }
#     }
#
#     return response


@router.get("/daily-call-summary",
            response_model=APIResponse,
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

    # Fetch initiated and received calls
    initiated = list(db.call_logs.aggregate([
        {"$match": {"events.event_type": "initiated", "created_at": {"$gte": from_datetime, "$lte": to_datetime}}},
        {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}}, "total": {"$sum": 1}}}
    ]))

    received = list(db.call_logs.aggregate([
        {"$match": {"events.event_type": "in-progress", "created_at": {"$gte": from_datetime, "$lte": to_datetime}}},
        {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}}, "received": {"$sum": 1}}}
    ]))

    # Prepare daily breakdown
    daily_data = {}
    for i in initiated:
        daily_data[i["_id"]] = {"total": i["total"], "received": 0}

    for r in received:
        if r["_id"] in daily_data:
            daily_data[r["_id"]]["received"] = r["received"]

    daily_breakdown_list = []
    total_calls = received_calls = missed_calls = 0

    for date_key, values in sorted(daily_data.items()):
        total = values["total"]
        received_c = values["received"]
        missed_c = total - received_c
        received_pct = round((received_c / total) * 100, 1) if total else 0
        missed_pct = round((missed_c / total) * 100, 1) if total else 0

        daily_breakdown_list.append(DailyBreakdownItem(
            date=date_key,
            totalCalls=total,
            receivedCalls=received_c,
            missedCalls=missed_c,
            receivedPercentage=received_pct,
            missedPercentage=missed_pct
        ))

        total_calls += total
        received_calls += received_c
        missed_calls += missed_c

    # Prepare summary
    received_percentage = round((received_calls / total_calls) * 100, 1) if total_calls else 0
    missed_percentage = round((missed_calls / total_calls) * 100, 1) if total_calls else 0

    summary = CallSummary(
        totalCalls=total_calls,
        receivedCalls=received_calls,
        missedCalls=missed_calls,
        receivedPercentage=received_percentage,
        missedPercentage=missed_percentage
    )

    # Final response
    return APIResponse(
        success=True,
        data=CallSummaryResponseData(
            summary=summary,
            dateRange=DateRange(startDate=str(from_date), endDate=str(to_date)),
            dailyBreakdown=daily_breakdown_list
        )
    )



@router.get("/call-duration-summary",
            response_model=APIResponseCallDuration,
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

    daily_breakdown = []
    for item in result:
        daily_breakdown.append(CallDurationBreakdownItem(
            date=item["_id"],
            totalDuration=item["total_duration"],
            averageDuration=round(item["avg_duration"], 2)
        ))

    total_duration = sum(item.totalDuration for item in daily_breakdown)
    average_duration = round(total_duration / len(daily_breakdown), 2) if daily_breakdown else 0

    return APIResponseCallDuration(
        success=True,
        data=CallDurationSummaryResponseData(
            summary=CallDurationSummary(
                totalDuration=total_duration,
                averageDuration=average_duration
            ),
            dateRange=DateRange(
                startDate=from_date,
                endDate=to_date
            ),
            dailyBreakdown=[item.model_dump() for item in daily_breakdown]
        )
    )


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
