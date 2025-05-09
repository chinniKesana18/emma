from fastapi import APIRouter, Query
from app.models.callduration_model import (
    APIResponse,
    CallAnalyticsResponse,
    DateRange,
    CallSummary,
    DailyBreakdownItem
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/call-duration", response_model=APIResponse)
def get_mock_call_duration(
    startDate: str = Query(..., description="Start date in YYYY-MM-DD"),
    endDate: str = Query(..., description="End date in YYYY-MM-DD")
):
    dummy_response = APIResponse(
        success=True,
        data=CallAnalyticsResponse(
            dateRange=DateRange(
                startDate=startDate,
                endDate=endDate
            ),
            summary=CallSummary(
                totalCalls=45,
                totalDuration=5970,
                averageDuration=132.7
            ),
            dailyBreakdown=[
                DailyBreakdownItem(date="2025-05-01", totalDuration=1020, averageDuration=145.7, totalCalls=7),
                DailyBreakdownItem(date="2025-05-02", totalDuration=840, averageDuration=120, totalCalls=7),
                DailyBreakdownItem(date="2025-05-03", totalDuration=1320, averageDuration=165, totalCalls=8),
                DailyBreakdownItem(date="2025-05-04", totalDuration=900, averageDuration=128.6, totalCalls=7),
                DailyBreakdownItem(date="2025-05-05", totalDuration=600, averageDuration=100.0, totalCalls=6),
                DailyBreakdownItem(date="2025-05-06", totalDuration=690, averageDuration=115.0, totalCalls=6),
                DailyBreakdownItem(date="2025-05-07", totalDuration=600, averageDuration=120.0, totalCalls=4),
            ]
        )
    )
    return dummy_response
