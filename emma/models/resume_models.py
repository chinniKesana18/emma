from pydantic import BaseModel, Field, field_validator, ConfigDict
from typing import List, Optional, Union, Dict, Any
from datetime import datetime
from bson import ObjectId

# --- Models that match your parser's output ---

class HardSkill(BaseModel):
    """
    Matches the exact structure in your cached data
    """
    skill_name: str
    proficiency: Optional[str] = ""
    last_used_year: Optional[str] = ""
    frequency: Optional[str] = ""

class Education(BaseModel):
    degree: str
    specialization: Optional[str] = ""
    institution: Optional[str] = ""
    year: Optional[str] = None
    gpa: Optional[str] = None

class WorkExperience(BaseModel):
    # Use 'title' to match your cached data, not 'position'
    title: str  # This matches your cached data
    company: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration: Optional[str] = ""
    responsibilities: Optional[List[str]] = []
    technologies: Optional[List[str]] = []

class Project(BaseModel):
    name: str
    description: Optional[str] = None
    technologies: Optional[List[str]] = []
    duration: Optional[str] = None

class Certification(BaseModel):
    name: str
    issuing_organization: Optional[str] = None
    issue_date: Optional[str] = None
    expiry_date: Optional[str] = None

class ResumeResult(BaseModel):
    # Fields exactly matching your parser's output
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    linkedin: Optional[str] = None
    location: Optional[str] = None
    current_job_title: Optional[str] = None
    summary: Optional[str] = None
    hard_skills: List[HardSkill] = []  # Use HardSkill objects only
    soft_skills: List[str] = []
    tools: List[str] = []  # Changed from Optional[List[str]] to List[str] to match cached data
    experience: List[WorkExperience] = []  # No alias needed, matches cached data
    total_years_experience: Optional[str] = None
    gap_years: Optional[str] = ""
    education: List[Education] = []
    certifications: List[Certification] = []
    tools_and_technologies_certified: Optional[List[str]] = []  # Added to match cached data
    relocation_preference: Optional[str] = ""  # Added to match cached data
    remote_preference: Optional[str] = ""  # Added to match cached data
    city: Optional[str] = ""  # Added to match cached data
    availability_status: Optional[str] = ""  # Added to match cached data
    notice_period: Optional[str] = ""  # Added to match cached data
    personal_values: Optional[List[str]] = []  # Added to match cached data
    communication_style: Optional[str] = ""  # Added to match cached data
    embeddings: Optional[List[float]] = []  # Added to match cached data
    status: Optional[str] = "COMPLETE"
    timestamp: Optional[datetime] = None
    user_id: Optional[str] = None
    cache_key: Optional[str] = None

    @field_validator('user_id', mode='before')
    def convert_objectid_to_str(cls, v):
        if isinstance(v, ObjectId):
            return str(v)
        return v

    # Handle the case where hard_skills might have different structure
    @field_validator('hard_skills', mode='before')
    def validate_hard_skills(cls, v):
        if isinstance(v, list):
            result = []
            for skill in v:
                if isinstance(skill, str):
                    result.append(HardSkill(skill_name=skill))
                elif isinstance(skill, dict):
                    # Handle both 'name' and 'skill_name' keys
                    if 'name' in skill:
                        skill_data = skill.copy()
                        skill_data['skill_name'] = skill_data.pop('name')
                        result.append(HardSkill(**skill_data))
                    else:
                        result.append(HardSkill(**skill))
                else:
                    result.append(skill)
            return result
        return v

    # Handle tools that might be objects instead of strings
    @field_validator('tools', mode='before')
    def validate_tools(cls, v):
        if isinstance(v, list):
            result = []
            for tool in v:
                if isinstance(tool, str):
                    result.append(tool)
                elif isinstance(tool, dict) and 'tool_name' in tool:
                    result.append(tool['tool_name'])
                else:
                    result.append(str(tool))
            return result
        return v if v is not None else []

    model_config = ConfigDict(
        extra='ignore',
        arbitrary_types_allowed=True
    )

# --- Response Models (unchanged) ---
class ResumeParsingResponse(BaseModel):
    message: str
    data: ResumeResult
    cache_key: Optional[str] = None

class FilteredResume(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    current_job_title: Optional[str] = None
    education: Optional[str] = None  # String format for filtered view
    skills: List[str] = []
    years_of_experience: Optional[str] = None
    cache_key: Optional[str] = None

class BatchResumeParsingResponse(BaseModel):
    count: int
    resumes: List[FilteredResume]  # Use the simplified model here
    message: str
    cache_stats: Dict[str, int] = Field(default_factory=dict)

class CacheStats(BaseModel):
    cached_count: int
    processed_count: int
    total_count: int