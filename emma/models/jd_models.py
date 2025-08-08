from pydantic import BaseModel, Field
from typing import Optional, Any, List, Dict
from datetime import datetime
from bson import ObjectId

# Base model with MongoDB-specific configurations
class MongoDBModel(BaseModel):
    class Config:
        json_encoders = {
            ObjectId: lambda v: str(v),  # Handle ObjectId
            datetime: lambda v: v.isoformat()  # Handle datetime
        }
        arbitrary_types_allowed = True  # Allows custom types like ObjectId

# Model for the location sub-document
class Location(MongoDBModel):
    work_mode: Optional[str] = ""
    client_travel: Optional[str] = ""
    city: Optional[str] = ""
    relocation: Optional[str] = ""

# Model for the AI matching parameters
class AIMatchingParams(MongoDBModel):
    skill_matching: Dict[str, Any] = Field(default_factory=dict)
    experience_matching: Dict[str, Any] = Field(default_factory=dict)
    education_matching: Dict[str, Any] = Field(default_factory=dict)
    certification_matching: Dict[str, Any] = Field(default_factory=dict)
    location_preference: Dict[str, Any] = Field(default_factory=dict)
    availability: Dict[str, Any] = Field(default_factory=dict)
    cultural_fit: Dict[str, Any] = Field(default_factory=dict)
    diversity: Optional[str] = ""

# Main JD result model
class JDResult(MongoDBModel):
    job_title: Optional[str] = ""
    company: Optional[str] = ""
    employment_type: Optional[str] = ""
    location: Location = Field(default_factory=Location)
    job_summary: Optional[str] = ""
    responsibilities: List[str] = Field(default_factory=list)
    required_skills: Dict[str, Any] = Field(default_factory=dict)
    required_experience: Dict[str, Any] = Field(default_factory=dict)
    education: Dict[str, Any] = Field(default_factory=dict)
    jd_context: Optional[str] = ""
    jd_summary: Optional[str] = ""
    ai_matching_parameters: AIMatchingParams = Field(default_factory=AIMatchingParams)
    status: Optional[str] = ""

# Response model
class JDParsingResponse(MongoDBModel):
    message: str
    data: JDResult
    cache_key: Optional[str] = None