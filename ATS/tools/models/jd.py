from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, ConfigDict, field_validator

class JDDocument(BaseModel):
    job_title: str = Field(..., min_length=2)
    company: Optional[str] = None
    employment_type: Optional[str] = None
    location: Optional[Dict[str, Any]] = None
    job_summary: Optional[str] = None
    responsibilities: Optional[List[str]] = None
    required_skills: Optional[List[str]] = None
    required_experience: Optional[List[str]] = None
    education: Optional[Dict[str, Any]] = None
    jd_summary: Optional[str] = None
    ai_matching_parameters: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(extra="forbid")

    @field_validator('required_skills', mode='before')
    def validate_skills(cls, v):
        if isinstance(v, str): return [x.strip() for x in v.split(',')]
        return v

    @field_validator('required_experience', mode='before')
    def validate_experience(cls, v):
        if isinstance(v, str): return [x.strip() for x in v.split('\n')]
        return v
