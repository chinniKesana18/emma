from fastapi import APIRouter, Depends, Query
from datetime import datetime, date, time
from typing import List

from app.constants import ALLOWED_OUTCOMES
from app.db.client import get_db
from app.core.security import get_current_user
from app.models.analytics import APIResponse, DailyBreakdownItem, CallSummary, CallSummaryResponseData, DateRange
from app.models.callduration_model import Daterange, CallDurationBreakdownItem, APIResponseCallDuration,CallDurationSummary, CallDurationSummaryResponseData
from app.models.schemas import DailyCallSummary, CallOutcomeDistribution

router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"]
)

@router.get("/dashboard",
            summary="Complete Dashboard Analytics",
            description="Provides all dashboard metrics and graph data based on date range in a single API call."
            )
def complete_dashboard(
        from_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
        to_date: date = Query(..., description="End date (YYYY-MM-DD)"),
        current_user: dict = Depends(get_current_user)
):
    db = get_db()

    from_datetime = datetime.combine(from_date, time.min)
    to_datetime = datetime.combine(to_date, time.max)

    # ========================================
    # 1. TOTAL CALLS (Date Range Based)
    # ========================================
    total_calls = db.call_logs.count_documents({
        "created_at": {"$gte": from_datetime, "$lte": to_datetime}
    })

    # ========================================
    # 2. TOTAL CAMPAIGNS/PROJECTS (Date Range Based)
    # ========================================
    total_campaigns = db.projects.count_documents({
        "created_at": {"$gte": from_datetime, "$lte": to_datetime}
    })

    # ========================================
    # 3. TOTAL CANDIDATES (Date Range Based)
    # ========================================
    total_candidates = db.candidates.count_documents({
        "uploaded_at": {"$gte": from_datetime, "$lte": to_datetime}
    })

    # ========================================
    # 4. TOTAL CALL MINUTES (Date Range Based) - UPDATED
    # ========================================
    call_duration_pipeline = [
        {"$match": {
            "created_at": {"$gte": from_datetime, "$lte": to_datetime},
            "duration": {"$exists": True, "$gt": 0}  # ✅ Changed from call_duration to duration
        }},
        {"$group": {
            "_id": None,
            "total_seconds": {"$sum": "$duration"},  # ✅ Changed from call_duration to duration
            "total_calls_with_duration": {"$sum": 1}
        }}
    ]

    duration_result = list(db.call_logs.aggregate(call_duration_pipeline))
    total_seconds = duration_result[0]["total_seconds"] if duration_result else 0
    total_minutes = round(total_seconds / 60, 2)
    calls_with_duration = duration_result[0]["total_calls_with_duration"] if duration_result else 0

    # ========================================
    # 5. CALL STATUS GRAPH DATA (Date Range Based)
    # ========================================
    call_status_pipeline = [
        {"$match": {
            "created_at": {"$gte": from_datetime, "$lte": to_datetime}
        }},
        {"$group": {
            "_id": None,
            "total_calls": {"$sum": 1},
            "completed_calls": {
                "$sum": {"$cond": [{"$eq": ["$status", "completed"]}, 1, 0]}
            },
            "failed_calls": {
                "$sum": {"$cond": [{"$eq": ["$status", "failed"]}, 1, 0]}
            },
            "in_progress_calls": {
                "$sum": {"$cond": [{"$in": ["$status", ["in_progress", "initiated", "ringing", "queued"]]}, 1, 0]}
            }
        }}
    ]

    call_status_result = list(db.call_logs.aggregate(call_status_pipeline))
    if call_status_result:
        call_stats = call_status_result[0]
        total_calls_made = call_stats["total_calls"]
        received_calls = call_stats["completed_calls"]
        not_received_calls = total_calls_made - received_calls
        in_progress_calls = call_stats["in_progress_calls"]
    else:
        total_calls_made = received_calls = not_received_calls = in_progress_calls = 0

    # Calculate percentages
    received_percentage = round((received_calls / total_calls_made) * 100, 1) if total_calls_made > 0 else 0
    not_received_percentage = round((not_received_calls / total_calls_made) * 100, 1) if total_calls_made > 0 else 0

    call_status_graph = {
        "labels": ["Received", "Not Received", "In Progress"],
        "data": [received_calls, not_received_calls, in_progress_calls],
        "percentages": [received_percentage, not_received_percentage,
                        round((in_progress_calls / total_calls_made) * 100, 1) if total_calls_made > 0 else 0],
        "colors": ["#10B981", "#EF4444", "#F59E0B"]  # Green, Red, Yellow
    }

    # ========================================
    # 6. CANDIDATE STATUS GRAPH DATA (Date Range Based) - UPDATED
    # ========================================
    candidate_status_pipeline = [
        {"$match": {
            "uploaded_at": {"$gte": from_datetime, "$lte": to_datetime},  # ✅ Added date filter
            "candidate_status": {"$in": [
                "Pre-Screening Pending",
                "Pre-Screening Completed",
                "Shortlisted",
                "Rejected"
            ]}
        }},
        {"$group": {
            "_id": "$candidate_status",
            "count": {"$sum": 1}
        }},
        {"$sort": {"count": -1}}
    ]

    candidate_status_result = list(db.candidates.aggregate(candidate_status_pipeline))

    # Prepare candidate status data
    status_mapping = {
        "Pre-Screening Pending": {"color": "#F59E0B", "order": 1},
        "Pre-Screening Completed": {"color": "#10B981", "order": 2},
        "Shortlisted": {"color": "#3B82F6", "order": 3},
        "Rejected": {"color": "#EF4444", "order": 4}
    }

    candidate_status_counts = {item["_id"]: item["count"] for item in candidate_status_result}
    total_candidates_in_period = sum(candidate_status_counts.values())  # ✅ Updated variable name

    candidate_status_graph = {
        "labels": [],
        "data": [],
        "percentages": [],
        "colors": []
    }

    # Sort by predefined order
    for status in sorted(status_mapping.keys(), key=lambda x: status_mapping[x]["order"]):
        count = candidate_status_counts.get(status, 0)
        percentage = round((count / total_candidates_in_period) * 100, 1) if total_candidates_in_period > 0 else 0

        candidate_status_graph["labels"].append(status)
        candidate_status_graph["data"].append(count)
        candidate_status_graph["percentages"].append(percentage)
        candidate_status_graph["colors"].append(status_mapping[status]["color"])

    # ========================================
    # 7. ADDITIONAL INSIGHTS
    # ========================================
    # Average call duration
    avg_call_duration = round(total_seconds / calls_with_duration, 2) if calls_with_duration > 0 else 0

    # Success rate
    success_rate = round((received_calls / total_calls_made) * 100, 1) if total_calls_made > 0 else 0

    # ========================================
    # FINAL RESPONSE
    # ========================================
    return {
        "success": True,
        "dateRange": {
            "startDate": str(from_date),
            "endDate": str(to_date)
        },
        "metrics": {
            "totalCalls": total_calls,
            "totalCampaigns": total_campaigns,
            "totalCandidates": total_candidates,
            "totalCallMinutes": total_minutes,
            "averageCallDuration": avg_call_duration,  # in seconds
            "successRate": success_rate
        },
        "graphs": {
            "callStatus": {
                "title": "Call Status Distribution",
                "type": "pie",  # or "doughnut"
                "data": call_status_graph
            },
            "candidateStatus": {
                "title": "Candidate Status Distribution (Date Range)",  # ✅ Updated title
                "type": "pie",  # or "bar"
                "data": candidate_status_graph
            }
        },
        "insights": {
            "totalCallsWithDuration": calls_with_duration,
            "callsWithoutDuration": total_calls - calls_with_duration,
            "totalCandidatesInPeriod": total_candidates_in_period,  # ✅ Updated to be date-filtered
            "activeProjectsInPeriod": db.projects.count_documents({  # ✅ Made date-filtered
                "created_at": {"$gte": from_datetime, "$lte": to_datetime},
                "status": "in_progress"
            })
        }
    }
