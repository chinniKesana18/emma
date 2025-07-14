from typing import List

from pydantic import BaseModel, EmailStr


class HireWandPayload(BaseModel):
    pipelineid: int
    jd: str
    name: str
    email: List[EmailStr]
    phone: List[str]
    skills: List[str]
    experience: int