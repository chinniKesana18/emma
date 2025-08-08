# Libraries
import os
import re
from config import Config
import json
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from typing import List, Dict, Optional, Any
import datetime
from io import BytesIO
from docx import Document
from autogen import AssistantAgent, UserProxyAgent
from dotenv import load_dotenv
from pymongo import MongoClient
from pydantic import BaseModel, Field, ConfigDict, field_validator, ValidationError
import datetime
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from autogen import GroupChat, GroupChatManager
from fastapi import Body
import fitz
import concurrent.futures
import zipfile
import time
from datetime import timedelta

# Load environment variables
load_dotenv()
os.environ["AUTOGEN_USE_DOCKER"] = "False"

# FastAPI Initiation
app = FastAPI(title="Resume Parser", docs_url="/docs")
app.add_middleware(CORSMiddleware, allow_origins=["*"])

# Get configuration from environment variables with defaults
CONFIG = {
    "model": Config.MODEL_NAME,
    "temperature": Config.TEMPERATURE,
    "max_tokens": Config.MAX_TOKENS,
    "enable_openai": bool(Config.OPENAI_API_KEY),
    "max_rounds": Config.MAX_ROUNDS,
    "timeout": Config.TIMEOUT
}

# Initialize MongoDB connection (do this only once)
try:
    if Config.MONGO_URI:
        mongo_client = MongoClient(Config.MONGO_URI)
        mongo_client.admin.command('ping')
        print("Successfully connected to MongoDB")
    else:
        mongo_client = None
except Exception as e:
    print(f"MongoDB connection failed: {str(e)}")
    mongo_client = None

# Database Connections
MONGO_URI = os.getenv("MONGO_URI")
mongo_client = MongoClient(MONGO_URI)
db = mongo_client["ATS"]
resume_collection = db["parsed_resumes"]

# Schemas
Keys = {
    "required": [
        "name",
        "contact_information",
        "professional_summary",
        "work_experience",
        "skills",
        "education",
        "certifications"
    ],
    "optional": [
        "projects",
        "languages",
        "volunteer_experience",
        "publications",
        "awards",
        "references"
    ],
    "field_descriptions": {
        "name": "Full name of the candidate",
        "contact_information": {
            "email": "Primary email address",
            "phone": "Contact phone number",
            "address": "Physical address (optional)",
            "linkedin": "LinkedIn profile URL (optional)",
            "portfolio": "Portfolio website (optional)"
        },
        "professional_summary": "2-3 sentence professional summary",
        "work_experience": [
            {
                "job_title": "Position held",
                "company": "Employer name",
                "location": "Work location",
                "dates": {
                    "start": "Start date",
                    "end": "End date or 'Present'"
                },
                "responsibilities": "Bullet points of key responsibilities and achievements"
            }
        ],
        "skills": {
            "technical": "List of technical/hard skills",
            "soft": "List of soft skills"
        },
        "education": [
            {
                "degree": "Degree obtained",
                "institution": "School/university name",
                "year": "Graduation year",
                "gpa": "GPA if included (optional)"
            }
        ],
        "certifications": [
            {
                "name": "Certification name",
                "issuer": "Certifying organization",
                "year": "Year obtained",
                "expiration": "Expiration date if applicable"
            }
        ]
    }
}

def extract_text_from_file(file: UploadFile) -> str:
    """Extract text from PDF or DOCX files, including ZIPs containing them."""
    extracted_texts = []

    try:
        content = file.file.read()
        content_type = file.content_type or "unknown"
        print("Content type:", content_type)

        # Correct zip file type detection
        if file.content_type in ["application/x-zip-compressed", "application/zip"]:
            print("It's a ZIP file...")
            with zipfile.ZipFile(BytesIO(content)) as zip_ref:
                for file_info in zip_ref.infolist():
                    if file_info.is_dir():
                        continue

                    print(f"Processing file: {file_info.filename}")
                    file_path = file_info.filename
                    file_bytes = zip_ref.read(file_info)

                    try:
                        if file_path.lower().endswith(".pdf"):
                            with fitz.open(stream=file_bytes, filetype="pdf") as doc:
                                extracted_texts.append("\n".join([page.get_text("text") for page in doc]))
                        elif file_path.lower().endswith(".docx"):
                            doc = Document(BytesIO(file_bytes))
                            text1 = [para.text for para in doc.paragraphs]
                            tables = [cell.text for table in doc.tables for row in table.rows for cell in row.cells]
                            extracted_texts.append("\n".join(text1 + tables))
                        else:
                            print(f"Skipping unsupported file: {file_path}")
                    except Exception as e:
                        print(f"Error processing file {file_path}: {str(e)}")

            if not extracted_texts:
                raise HTTPException(status_code=400, detail="No supported files found in the ZIP.")

            return extracted_texts

        elif file.content_type == "application/pdf":
            with fitz.open(stream=content, filetype="pdf") as doc:
                return "\n".join([page.get_text("text") for page in doc])

        elif "wordprocessingml" in content_type or file.filename.lower().endswith(".docx"):
            doc = Document(BytesIO(content))
            text = [para.text for para in doc.paragraphs]
            tables = [cell.text for table in doc.tables for row in table.rows for cell in row.cells]
            return "\n".join(text + tables)

        else:
            raise HTTPException(status_code=400, detail="Unsupported file format")

    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process file: {str(e)}")

def normalize_skills(skills: Any) -> List[Dict]:
    """Convert skills to consistent dictionary format"""
    if not skills:
        return []
        
    normalized = []
    for skill in skills:
        if isinstance(skill, dict):
            normalized.append({
                "skill": skill.get("skill", ""),
                "proficiency": skill.get("proficiency", "Intermediate"),
                "last_used": skill.get("last_used", datetime.datetime.now().strftime("%Y-%m-01")),
                "frequency": skill.get("frequency", 1)
            })
        elif isinstance(skill, str):
            normalized.append({
                "skill": skill,
                "proficiency": "Intermediate",
                "last_used": datetime.datetime.now().strftime("%Y-%m-01"),
                "frequency": 1
            })
    return normalized

def extract_json(content: str) -> Optional[Dict]:
    """Robust JSON extraction from agent responses"""
    try:
        if "```json" in content:
           json_str = content.split("```json")[1].split("```")[0].strip()
        elif content.strip().startswith('{') and content.strip().endswith('}'):
            json_str = content.strip()
        else:
            return None
            
        # Handle potential single quotes
        json_str = json_str.replace("'", '"')
        json_str = re.sub(r",\s*([}\]])", r"\1", json_str)  # remove trailing commas
        return json.loads(json_str)
    except Exception as e:
        print(f"JSON extraction error: {str(e)}")
        return None

def agentic_parse(jd_text: str) -> Dict:
    """Improved agentic parser with proper data passing"""
    if not CONFIG["enable_openai"]:
        return {}

    try:
        # Define agents with clear roles and data formats
        entity_extractor = AssistantAgent(
            name="entity_extractor",
            system_message=f""" you are an ai extractor, Extract these fields from resumes :
        {json.dumps(Keys['required'], indent=2)}

        Respond ONLY with this example format do not use it's data only reference for fields you need to give:
        ```json
        {{
                "personal_info": {{
                "full_name": "string",
                "email": "string",
                "phone": "string",
                "current_location": {{
                    "city": "string",
                    "state": "string",
                    "country": "string"
                }},
                "linkedin_url": "string",
                "portfolio_url": "string"
                }},
                "skills": {{
                "hard_skills": [
                    {{
                    "skill_name": "string",
                    "proficiency_level": "string", // "Expert", "Intermediate", "Beginner"
                    "years_of_experience": "number",
                    "last_used": "string", // ISO date or "Currently using"
                    "frequency_mentioned": "number", // How many times mentioned in resume
                    "context": "string" // Where/how it was used
                    }}
                ],
                "soft_skills": ["string"],
                "tools_technologies": [
                    {{
                    "tool_name": "string",
                    "proficiency_level": "string",
                    "years_of_experience": "number",
                    "last_used": "string"
                    }}
                ]
                }},
                "experience": {{
                "total_years": "number",
                "relevant_years": "number", // Domain-specific experience
                "employment_history": [
                    {{
                    "job_title": "string",
                    "company_name": "string",
                    "industry": "string",
                    "start_date": "string", // ISO date
                    "end_date": "string", // ISO date or "Present"
                    "duration_months": "number",
                    "responsibilities": ["string"],
                    "achievements": ["string"],
                    "technologies_used": ["string"]
                    }}
                ],
                "employment_gaps": [
                    {{
                    "gap_start": "string", // ISO date
                    "gap_end": "string", // ISO date
                    "duration_months": "number",
                    "reason": "string" // If mentioned
                    }}
                ],
                "career_progression": "string" // "Upward", "Lateral", "Mixed"
                }},
                "education": {{
                "degrees": [
                    {{
                    "degree_type": "string", // "Bachelor", "Master", "PhD", "Diploma"
                    "specialization": "string",
                    "institution_name": "string",
                    "institution_tier": "string", // "Tier-1", "Tier-2", "Other"
                    "graduation_year": "number",
                    "gpa": "number",
                    "gpa_scale": "string", // "4.0", "10.0", "100%"
                    "relevant_coursework": ["string"]
                    }}
                ],
                "additional_education": [
                    {{
                    "course_name": "string",
                    "institution": "string",
                    "completion_date": "string",
                    "duration": "string"
                    }}
                ]
                }},
                "certifications": [
                {{
                    "certification_name": "string",
                    "issuing_organization": "string",
                    "issue_date": "string", // ISO date
                    "expiry_date": "string", // ISO date or "No expiry"
                    "credential_id": "string",
                    "status": "string", // "Active", "Expired", "In Progress"
                    "verification_url": "string"
                }}
                ],
                "location_preferences": {{
                "current_location": {{
                    "city": "string",
                    "state": "string",
                    "country": "string"
                }},
                "willing_to_relocate": "boolean",
                "preferred_locations": ["string"],
                "remote_work_preference": "string", // "Remote Only", "Hybrid", "Onsite", "Flexible"
                }},
                "availability": {{
                "current_notice_period": "number", // in days
                "earliest_start_date": "string", // ISO date
                "current_employment_status": "string", // "Employed", "Unemployed", "Student", "Freelancer"
                "availability_for_interview": "string" // "Immediate", "Weekends only", "After work hours"
                }},
                "cultural_fit_indicators": {{
                "value_keywords": ["string"], // Extracted from resume text
                "work_style_indicators": ["string"], // "Team player", "Independent", etc.
                "language_tone": "string", // "Professional", "Casual", "Technical"
                "leadership_indicators": ["string"],
                "innovation_indicators": ["string"]
                }},
                "projects": [
                {{
                    "project_name": "string",
                    "description": "string",
                    "duration": "string",
                    "technologies_used": ["string"],
                    "role": "string",
                    "achievements": ["string"],
                    "url": "string"
                }}
                ],
                "additional_info": {{
                "languages": [
                    {{
                    "language": "string",
                    "proficiency": "string" // "Native", "Fluent", "Intermediate", "Basic"
                    }}
                ],
                "publications": ["string"],
                "awards": ["string"],
                "volunteer_work": ["string"],
                "interests": ["string"]
                }},
                "metadata": {{
                "resume_version": "string",
                "last_updated": "string", // ISO date
                "source": "string", // "Upload", "LinkedIn", "Job Board"
                "parsing_confidence": "number", // 0-1 score
                "file_format": "string", // "PDF", "DOCX", "TXT"
                "total_sections_parsed": "number"
                }}
            }},
        Make sure the output is a valid JSON with no trailing commas, missing quotes, or incorrect brackets. Validate it before returning.
        Pass this to the resume_summarizer agent.
        """,
        llm_config={"config_list": [{"model": CONFIG["model"]}]},
        max_consecutive_auto_reply=1
        )

        resume_summarizer = AssistantAgent(
            name="resume_summarizer",
            system_message="""Create a professional summary from the extracted resume entities.
            
            Respond ONLY with this format:
            ```json
            {
               "resume_summary": "This is a summary...",
               "filename": "full_name"
            }
            ```
            Pass this to the validator agent.""",
            llm_config={"config_list": [{"model": CONFIG["model"]}]},
            max_consecutive_auto_reply=1
        )

        validator = AssistantAgent(
            name="validator",
            system_message="""Validate and compile the final output.
                Combine the extracted resume fields and context into one coherent structure for each person and store separately by file name.

                Respond ONLY with this format:
                ```json
                {
                "final_result": {
                        "personal_info": {
                        "full_name": "",
                        "email": "",
                        "phone": "",
                        "current_location": {
                            "city": "",
                            "state": "",
                            "country": ""
                        },
                        "linkedin_url": "",
                        "portfolio_url": ""
                        },
                        "skills": {
                        "hard_skills": [
                            {
                            "skill_name": "",
                            "proficiency_level": "",
                            "years_of_experience": 0,
                            "last_used": "",
                            "frequency_mentioned": 0,
                            "context": ""
                            }
                        ],
                        "soft_skills": [],
                        "tools_technologies": [
                            {
                            "tool_name": "",
                            "proficiency_level": "",
                            "years_of_experience": 0,
                            "last_used": ""
                            }
                        ]
                        },
                        "experience": {
                        "total_years": 0,
                        "relevant_years": 0,
                        "employment_history": [
                            {
                            "job_title": "",
                            "company_name": "",
                            "industry": "",
                            "start_date": "",
                            "end_date": "",
                            "duration_months": 0,
                            "responsibilities": [],
                            "achievements": [],
                            "technologies_used": []
                            }
                        ],
                        "employment_gaps": [
                            {
                            "gap_start": "",
                            "gap_end": "",
                            "duration_months": 0,
                            "reason": ""
                            }
                        ],
                        "career_progression": ""
                        },
                        "education": {
                        "degrees": [
                            {
                            "degree_type": "",
                            "specialization": "",
                            "institution_name": "",
                            "institution_tier": "",
                            "graduation_year": 0,
                            "gpa": 0,
                            "gpa_scale": "",
                            "relevant_coursework": []
                            }
                        ],
                        "additional_education": [
                            {
                            "course_name": "",
                            "institution": "",
                            "completion_date": "",
                            "duration": ""
                            }
                        ]
                        },
                        "certifications": [
                        {
                            "certification_name": "",
                            "issuing_organization": "",
                            "issue_date": "",
                            "expiry_date": "",
                            "credential_id": "",
                            "status": "",
                            "verification_url": ""
                        }
                        ],
                        "location_preferences": {
                        "current_location": {
                            "city": "",
                            "state": "",
                            "country": ""
                        },
                        "willing_to_relocate": false,
                        "preferred_locations": [],
                        "remote_work_preference": ""
                        },
                        "availability": {
                        "current_notice_period": 0,
                        "earliest_start_date": "",
                        "current_employment_status": "",
                        "availability_for_interview": ""
                        },
                        "cultural_fit_indicators": {
                        "value_keywords": [],
                        "work_style_indicators": [],
                        "language_tone": "",
                        "leadership_indicators": [],
                        "innovation_indicators": []
                        },
                        "projects": [
                        {
                            "project_name": "",
                            "description": "",
                            "duration": "",
                            "technologies_used": [],
                            "role": "",
                            "achievements": [],
                            "url": ""
                        }
                        ],
                        "additional_info": {
                        "languages": [
                            {
                            "language": "",
                            "proficiency": ""
                            }
                        ],
                        "publications": [],
                        "awards": [],
                        "volunteer_work": [],
                        "interests": []
                        },
                        "metadata": {
                        "resume_version": "",
                        "last_updated": "",
                        "source": "",
                        "parsing_confidence": 0,
                        "file_format": "",
                        "total_sections_parsed": 0
                        }
                    }
                        "summary": ""
                        },
                "status": "COMPLETE"
                }
                """,
        llm_config={"config_list": [{"model": CONFIG["model"]}]},
        max_consecutive_auto_reply=1
        )

        # Configure group chat with proper sequencing
        group_chat = GroupChat(
            agents=[entity_extractor, resume_summarizer, validator],
            messages=[],
            max_round=8,
            speaker_selection_method="round_robin",
            allow_repeat_speaker=False
        )

        manager = GroupChatManager(
            groupchat=group_chat,
            llm_config={"config_list": [{"model": CONFIG["model"]}]},
            is_termination_msg=lambda x: (
                isinstance(x, dict) and 
                x.get("content", "").find('"status": "COMPLETE"') != -1
            ),
            human_input_mode="NEVER"
        )

        # Initiate chat with clear processing instructions
        user_proxy = UserProxyAgent(
            "admin",
            human_input_mode="NEVER",
            max_consecutive_auto_reply=0,
            code_execution_config=False
        )

        user_proxy.initiate_chat(
            manager,
            message=f"""PROCESS IN THIS ORDER:
            1. Extract entities (entity_extractor)
            2. Create summary (resume_summarizer)
            3. Validate and compile (validator)
            
            RESUME TEXT:
            {jd_text[:8000]}""",
            clear_history=True
        )

        # Extract and combine results
        final_result = {}
        #print("the final result is..",final_result)
        for msg in reversed(group_chat.messages):
            if data := extract_json(msg.get("content", "")):
                if "final_result" in data:
                    return data["final_result"]
                elif "filename" in data and "resume_summary" in data:
                    filename = data["filename"]
                    final_result.setdefault(filename, {})["summary"] = data["resume_summary"]
                elif "extracted_entities" in data and "filename" in data:
                    filename = data["filename"]
                    final_result.setdefault(filename, {}).update(data["extracted_entities"])

        return {"final_result": final_result, "status": "COMPLETE"}

    except Exception as e:
        print(f"Agentic parsing error: {str(e)}")
        return {}    

def run_single_resume_parse(text: str) -> Dict:
    try:
        result = agentic_parse(text)
        if "key_skills" in result:
            result["key_skills"] = normalize_skills(result["key_skills"])
        return {k: v for k, v in result.items() if v not in (None, "", [], {})}
    except Exception as e:
        return {"error": f"Failed to parse: {str(e)}"}

def run_bulk_resume_parsing(resume_texts: List[str]) -> List[Dict]:
    results = []
    with concurrent.futures.ThreadPoolExecutor() as executor:
        futures = [executor.submit(run_single_resume_parse, text) for text in resume_texts]
        for future in concurrent.futures.as_completed(futures):
            results.append(future.result())
    return results

# Pydantic Models
class LocationModel(BaseModel):
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None

class PersonalInfoModel(BaseModel):
    full_name: str = Field(..., min_length=2)
    email: Optional[str] = None
    phone: Optional[str] = None
    current_location: Optional[LocationModel] = None
    linkedin_url: Optional[str] = None
    portfolio_url: Optional[str] = None

class HardSkillModel(BaseModel):
    skill_name: str
    proficiency_level: Optional[str] = None  # "Expert", "Intermediate", "Beginner"
    years_of_experience: Optional[int] = None
    last_used: Optional[str] = None  # ISO date or "Currently using"
    frequency_mentioned: Optional[int] = None
    context: Optional[str] = None

class ToolTechnologyModel(BaseModel):
    tool_name: str
    proficiency_level: Optional[str] = None
    years_of_experience: Optional[int] = None
    last_used: Optional[str] = None

class SkillsModel(BaseModel):
    hard_skills: Optional[List[HardSkillModel]] = None
    soft_skills: Optional[List[str]] = None
    tools_technologies: Optional[List[ToolTechnologyModel]] = None

class EmploymentHistoryModel(BaseModel):
    job_title: str
    company_name: str
    industry: Optional[str] = None
    start_date: Optional[str] = None  # ISO date
    end_date: Optional[str] = None  # ISO date or "Present"
    duration_months: Optional[int] = None
    responsibilities: Optional[List[str]] = None
    achievements: Optional[List[str]] = None
    technologies_used: Optional[List[str]] = None

class EmploymentGapModel(BaseModel):
    gap_start: str  # ISO date
    gap_end: str  # ISO date
    duration_months: int
    reason: Optional[str] = None

class ExperienceModel(BaseModel):
    total_years: Optional[int] = None
    relevant_years: Optional[int] = None
    employment_history: Optional[List[EmploymentHistoryModel]] = None
    employment_gaps: Optional[List[EmploymentGapModel]] = None
    career_progression: Optional[str] = None  # "Upward", "Lateral", "Mixed"

class DegreeModel(BaseModel):
    degree_type: str  # "Bachelor", "Master", "PhD", "Diploma"
    specialization: Optional[str] = None
    institution_name: str
    institution_tier: Optional[str] = None  # "Tier-1", "Tier-2", "Other"
    graduation_year: Optional[int] = None
    gpa: Optional[float] = None
    gpa_scale: Optional[str] = None  # "4.0", "10.0", "100%"
    relevant_coursework: Optional[List[str]] = None

class AdditionalEducationModel(BaseModel):
    course_name: str
    institution: str
    completion_date: Optional[str] = None
    duration: Optional[str] = None

class EducationModel(BaseModel):
    degrees: Optional[List[DegreeModel]] = None
    additional_education: Optional[List[AdditionalEducationModel]] = None

class CertificationModel(BaseModel):
    certification_name: str
    issuing_organization: str
    issue_date: Optional[str] = None  # ISO date
    expiry_date: Optional[str] = None  # ISO date or "No expiry"
    credential_id: Optional[str] = None
    status: Optional[str] = None  # "Active", "Expired", "In Progress"
    verification_url: Optional[str] = None

class LocationPreferencesModel(BaseModel):
    current_location: Optional[LocationModel] = None
    willing_to_relocate: Optional[bool] = None
    preferred_locations: Optional[List[str]] = None
    remote_work_preference: Optional[str] = None  # "Remote Only", "Hybrid", "Onsite", "Flexible"

class AvailabilityModel(BaseModel):
    current_notice_period: Optional[int] = None  # in days
    earliest_start_date: Optional[str] = None  # ISO date
    current_employment_status: Optional[str] = None  # "Employed", "Unemployed", "Student", "Freelancer"
    availability_for_interview: Optional[str] = None  # "Immediate", "Weekends only", "After work hours"

class CulturalFitIndicatorsModel(BaseModel):
    value_keywords: Optional[List[str]] = None
    work_style_indicators: Optional[List[str]] = None
    language_tone: Optional[str] = None  # "Professional", "Casual", "Technical"
    leadership_indicators: Optional[List[str]] = None
    innovation_indicators: Optional[List[str]] = None

class ProjectModel(BaseModel):
    project_name: str
    description: Optional[str] = None
    duration: Optional[str] = None
    technologies_used: Optional[List[str]] = None
    role: Optional[str] = None
    achievements: Optional[List[str]] = None
    url: Optional[str] = None

class LanguageModel(BaseModel):
    language: str
    proficiency: str  # "Native", "Fluent", "Intermediate", "Basic"

class AdditionalInfoModel(BaseModel):
    languages: Optional[List[LanguageModel]] = None
    publications: Optional[List[str]] = None
    awards: Optional[List[str]] = None
    volunteer_work: Optional[List[str]] = None
    interests: Optional[List[str]] = None

class MetadataModel(BaseModel):
    resume_version: Optional[str] = None
    last_updated: Optional[str] = None  # ISO date
    source: Optional[str] = None  # "Upload", "LinkedIn", "Job Board"
    parsing_confidence: Optional[float] = Field(None, ge=0, le=1)  # 0-1 score
    file_format: Optional[str] = None  # "PDF", "DOCX", "TXT"
    total_sections_parsed: Optional[int] = None

# Main Resume Document Model
class ResumeDocument(BaseModel):
    personal_info: PersonalInfoModel
    skills: Optional[SkillsModel] = None
    experience: Optional[ExperienceModel] = None
    education: Optional[EducationModel] = None
    certifications: Optional[List[CertificationModel]] = None
    location_preferences: Optional[LocationPreferencesModel] = None
    availability: Optional[AvailabilityModel] = None
    cultural_fit_indicators: Optional[CulturalFitIndicatorsModel] = None
    projects: Optional[List[ProjectModel]] = None
    additional_info: Optional[AdditionalInfoModel] = None
    metadata: Optional[MetadataModel] = None
    
    # Additional computed fields for convenience
    summary: Optional[str] = None
    resume_context: Optional[str] = None
    
    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        str_strip_whitespace=True
    )
    
    @field_validator('personal_info')
    @classmethod
    def validate_personal_info(cls, v):
        if isinstance(v, dict):
            return PersonalInfoModel(**v)
        return v

class SaveResumeRequest(BaseModel):
    parsed_data: Dict[str, Any]
    user_modified: bool = Field(default=False)
    changes: Optional[Dict[str, Any]] = None
    
    model_config = ConfigDict(extra="forbid")
    
    @field_validator('parsed_data')
    @classmethod
    def validate_parsed_data(cls, v):
        try:
            # Validate the data against the ResumeDocument schema
            validated_data = ResumeDocument(**v)
            return validated_data.model_dump(exclude_unset=True)
        except ValidationError as e:
            raise ValueError(f"Invalid resume data: {e.errors()}")

# API Endpoints
@app.post("/parse_and_save_bulk")
async def parse_and_save_bulk_resumes(files: List[UploadFile] = File(...)):
    if not files:
        raise HTTPException(400, "No files provided")

    try:
        # Start timing
        start_time = time.time()
        
        # Step 1: Extract text
        extraction_start = time.time()
        resume_texts_raw = [extract_text_from_file(file) for file in files]
        resume_texts = []  
        for item in resume_texts_raw:
            if isinstance(item, list):
                resume_texts.extend(item)
            else:
                resume_texts.append(item)
        extraction_time = time.time() - extraction_start
        
        # Count resumes
        num_resumes = len(resume_texts)
        
        # Step 2: Parse concurrently
        parsing_start = time.time()
        parsed_resumes = run_bulk_resume_parsing(resume_texts)
        parsing_time = time.time() - parsing_start
        
        # Step 3: Save to MongoDB
        saving_start = time.time()
        saved_ids = []
        for resume in parsed_resumes:
            resume["created_at"] = datetime.datetime.utcnow()
            result = resume_collection.insert_one(resume)
            saved_ids.append(str(result.inserted_id))
        saving_time = time.time() - saving_start
        
        # Calculate total time
        total_time = time.time() - start_time
        
        return {
            "success": True,
            "saved_ids": len(saved_ids),
            "metrics": {
                "total_resumes": num_resumes,
                "total_time_seconds": total_time,
                "total_time_human": str(timedelta(seconds=total_time)),
                "extraction_time": extraction_time,
                "parsing_time": parsing_time,
                "saving_time": saving_time,
                "time_per_resume": total_time / num_resumes if num_resumes > 0 else 0
            }
        }

    except Exception as e:
        raise HTTPException(500, f"Bulk parsing failed: {str(e)}")

app.mount("/", StaticFiles(directory=".", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)