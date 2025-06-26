#app/models/analytics.py
from datetime import date

from pydantic import BaseModel
from typing import List, Optional


class DailyBreakdownItem(BaseModel):
    date: str
    totalCalls: int
    receivedCalls: int
    missedCalls: int
    receivedPercentage: float
    missedPercentage: float


class CallSummary(BaseModel):
    totalCalls: int
    receivedCalls: int
    missedCalls: int
    receivedPercentage: float
    missedPercentage: float


class DateRange(BaseModel):
    startDate: str
    endDate: str


class CallSummaryResponseData(BaseModel):
    summary: CallSummary
    dateRange: DateRange
    dailyBreakdown: List[DailyBreakdownItem]


class APIResponse(BaseModel):
    success: bool
    data: Optional[CallSummaryResponseData]



################Call Duration###################3






