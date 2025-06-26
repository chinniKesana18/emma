from datetime import date

from pydantic import BaseModel
from typing import List, Optional


class Daterange(BaseModel):
    startDate: date
    endDate: date


class CallDurationBreakdownItem(BaseModel):
    date: str
    totalDuration: int
    averageDuration: float


class CallDurationSummary(BaseModel):
    totalDuration: int
    averageDuration: float


class CallDurationSummaryResponseData(BaseModel):
    summary: CallDurationSummary
    dateRange: Daterange
    dailyBreakdown: List[CallDurationBreakdownItem]


class APIResponseCallDuration(BaseModel):
    success: bool
    data: Optional[CallDurationSummaryResponseData]
