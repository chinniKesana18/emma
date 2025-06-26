from pydantic import BaseModel, EmailStr
from bson import ObjectId

class CandidateUpload(BaseModel):
    name: str
    email: EmailStr
    phone_number: str

class CandidateInDB(CandidateUpload):
    id: ObjectId
