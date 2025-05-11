from datetime import datetime, timezone
from typing import List, Optional, Literal
from bson import ObjectId
from pydantic import BaseModel, Field



class PyObjectId(ObjectId):
    """Custom type for handling MongoDB ObjectIds in Pydantic."""

    @classmethod
    def __get_validators__(cls):
        yield cls.validate

    @classmethod
    def validate(cls, v):
        if not ObjectId.is_valid(v):
            raise ValueError("Invalid ObjectId")
        return ObjectId(v)

    @classmethod
    def __modify_schema__(cls, field_schema):
        field_schema.update(type="string")


class CandidateReport(BaseModel):
    """Structured report for a prescreened candidate."""
    generated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    # core fields
    interest_level: Literal[
        "Interested",
        "Not Interested",
        "Partially Interested",
        "Need More Info",
    ]
    education_background: Optional[str] = None
    professional_experience: Literal["Fresher", "Experienced"]
    years_experience: Optional[float] = None
    current_ctc_lpa: Optional[float] = None
    expected_ctc_lpa: Optional[float] = None
    shift_willingness: Optional[str] = None  # Rotational / Day / Night
    work_preference: Optional[str] = None  # Remote / On‑site / Hybrid
    avg_communication_score: float = Field(ge=0, le=5)
    score_justification: str

    class Config:
        json_encoders = {
            ObjectId: str
        }

class CandidateReport(BaseModel):
    """Structured report for a prescreened candidate."""

    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    interest_level: Literal[
        "Interested",
        "Not Interested",
        "Partially Interested",
        "Need More Info",
    ]
    education_background: Optional[str] = None
    professional_experience: Literal["Fresher", "Experienced"]
    years_experience: Optional[float] = None
    current_ctc_lpa: Optional[float] = None
    expected_ctc_lpa: Optional[float] = None
    shift_willingness: Optional[str] = None  # e.g. "Rotational", "Day", "Night"
    work_preference: Optional[str] = None  # e.g. "Remote", "On-site", "Hybrid"
    avg_communication_score: float = Field(ge=0, le=5)
    score_justification: str