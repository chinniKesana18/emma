from typing import List,Optional

from pydantic import BaseModel, EmailStr


class HirewandPayload(BaseModel):
    pipelineid: int
    jobtitle: List[str]   # <-- NEW FIELD
    company_name: Optional[str] = None
    jobid:int
    accountid:int
    jd: str  # Job description in plain text
    name: str  # Candidate full name
    email: List[str]  # List of email IDs
    phone: List[str]  # List of phone numbers
    skills: List[str]  # List of skills
    experience: int  # Experience in m