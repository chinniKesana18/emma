# app/models/report_model.py

from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel, Field, validator


class CandidateReport(BaseModel):
    """
    Pydantic model for candidate prescreening report.

    This model represents the structured output from transcript analysis,
    containing key information extracted from the candidate interview.
    """

    interest_level: Literal["Interested", "Not Interested", "Partially Interested", "Need More Info"] = Field(
        ...,
        description="Candidate's overall interest level in the position"
    )

    education_background: Optional[str] = Field(
        None,
        description="Candidate's educational background",
        max_length=500
    )

    professional_experience: Literal["Fresher", "Experienced"] = Field(
        ...,
        description="Candidate's professional experience level"
    )

    years_experience: Optional[float] = Field(
        None,
        description="Years of relevant work experience",
        ge=0,
        le=50
    )

    current_ctc_lpa: Optional[float] = Field(
        None,
        description="Current Cost to Company in Lakhs Per Annum",
        ge=0,
        le=1000
    )

    expected_ctc_lpa: Optional[float] = Field(
        None,
        description="Expected Cost to Company in Lakhs Per Annum",
        ge=0,
        le=1000
    )

    shift_willingness: Optional[str] = Field(
        None,
        description="Candidate's willingness for specific shifts",
        max_length=200
    )

    work_preference: Optional[str] = Field(
        None,
        description="Candidate's work preference (remote, onsite, hybrid)",
        max_length=200
    )

    avg_communication_score: float = Field(
        ...,
        description="Average communication score (0-5 scale)",
        ge=0,
        le=5
    )

    score_justification: str = Field(
        ...,
        description="Justification for the communication score",
        min_length=10,
        max_length=1000
    )

    generated_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="Timestamp when the report was generated"
    )

    @validator('avg_communication_score')
    def validate_communication_score(cls, v):
        """Ensure communication score is within valid range."""
        if not 0 <= v <= 5:
            raise ValueError('Communication score must be between 0 and 5')
        return round(v, 2)  # Round to 2 decimal places

    @validator('current_ctc_lpa', 'expected_ctc_lpa')
    def validate_ctc(cls, v):
        """Validate CTC values."""
        if v is not None and v < 0:
            raise ValueError('CTC must be non-negative')
        return v

    class Config:
        schema_extra = {
            "example": {
                "interest_level": "Interested",
                "education_background": "B.Tech in Computer Science",
                "professional_experience": "Experienced",
                "years_experience": 3.5,
                "current_ctc_lpa": 8.0,
                "expected_ctc_lpa": 12.0,
                "shift_willingness": "Flexible with all shifts",
                "work_preference": "Remote or Hybrid",
                "avg_communication_score": 4.2,
                "score_justification": "Candidate demonstrates clear articulation, good vocabulary, and professional communication style throughout the conversation.",
                "generated_at": "2025-01-13T10:30:00Z"
            }
        }


class TranscriptSegment(BaseModel):
    """
    Model representing a single transcript segment.
    """
    text: str = Field(..., description="The transcript text")
    ordinal: int = Field(..., description="Order of the segment in the conversation")
    role: Literal["user", "agent", "candidate"] = Field(..., description="Role of the speaker")
    timestamp: Optional[datetime] = Field(None, description="When this segment was recorded")

    class Config:
        schema_extra = {
            "example": {
                "text": "Hello, can you tell me about your experience?",
                "ordinal": 1,
                "role": "agent",
                "timestamp": "2025-01-13T10:30:00Z"
            }
        }


class ReportRequest(BaseModel):
    """
    Request model for report generation.
    """
    ultravox_call_id: str = Field(..., description="Ultravox call identifier")
    force_regenerate: bool = Field(
        False,
        description="Force regeneration even if report already exists"
    )

    class Config:
        schema_extra = {
            "example": {
                "ultravox_call_id": "550e8400-e29b-41d4-a716-446655440000",
                "force_regenerate": False
            }
        }


class ReportResponse(BaseModel):
    """
    Response model for report endpoints.
    """
    report: CandidateReport
    metadata: dict = Field(
        default_factory=dict,
        description="Additional metadata about the report"
    )

    class Config:
        schema_extra = {
            "example": {
                "report": {
                    "interest_level": "Interested",
                    "professional_experience": "Experienced",
                    "avg_communication_score": 4.2,
                    "score_justification": "Good communication skills..."
                },
                "metadata": {
                    "transcript_segments_count": 45,
                    "generation_time_ms": 1250,
                    "model_used": "gpt-4o-mini"
                }
            }
        }