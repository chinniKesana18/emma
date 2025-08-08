# Libraries
import os
from config import Config
import json
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from typing import List, Dict, Optional, Any, Union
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
db = mongo_client["ResumeParser"]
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
    content = file.file.read()
    
    if file.content_type == "application/pdf":
        with fitz.open(stream=content, filetype="pdf") as doc:
            text = "\n".join([page.get_text("text") for page in doc])
    elif "wordprocessingml" in file.content_type:
        doc = Document(BytesIO(content))
        text = [para.text for para in doc.paragraphs]
        tables = []
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    tables.append(cell.text)
        text = "\n".join(text + tables)
    else:
        raise HTTPException(400, "Unsupported file format")
    
    return text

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
            system_message=f"""Extract these fields from the job description:
        {json.dumps(Keys['required'], indent=2)}

        Respond ONLY with this example format do not use it's data only reference for fields you need to give:
        ```json
        {{
            "name": "Sneha Kulkarni",
            "email": "sneha.qa@datavalidate.in",
            "phone": "+91-8887744556",
            "linkedin": "",
            "location": "Chennai, India",
            "current_job_title": "Senior QA Engineer – Data Services",
            
            "experience": [
                {{
                "title": "Senior QA Engineer – Data Services",
                "company": "IntegraTech Consulting",
                "start_date": "Mar 2021",
                "end_date": "Present",
                "duration": "3+ years",
                "responsibilities": [
                    "Designed test cases for data conversion projects",
                    "Validated custom reports using SQL logic",
                    "Partnered with engineers and analysts to resolve data issues",
                    "Improved QA process turnaround by 20%",
                    "Led SQL training sessions internally",
                    "Maintained test documentation and logs"
                ],
                "technologies": ["SQL", "SSRS", "JIRA", "TestRail", "Excel"]
                }},
                {{
                "title": "QA Analyst (Data & Reporting)",
                "company": "CodeAnchor Solutions",
                "start_date": "Aug 2018",
                "end_date": "Feb 2021",
                "duration": "2.5 years",
                "responsibilities": [
                    "Executed QA for data transformation projects",
                    "Wrote SQL queries for validation",
                    "Participated in requirements grooming",
                    "Reported and tracked defects using JIRA"
                ],
                "technologies": ["SQL", "JIRA", "Excel"]
                }}
            ],
            "total_years_experience": "5+ years",
            "gap_years": "0",

            "hard_skills": [
                "SQL",
                "Manual Testing",
                "ETL Testing",
                "Report Testing",
                "Regression Testing",
                "Data Validation"
            ],
            "soft_skills": [
                "Cross-Functional Communication",
                "Process Improvement",
                "Documentation",
                "Agile Collaboration"
            ],
            "tools": [
                "SQL Server",
                "SSRS",
                "JIRA",
                "TestRail",
                "MS Excel",
                "Azure DevOps",
                "Confluence"
            ],
            "proficiency_level": {{
                "SQL": "Advanced",
                "SSRS": "Intermediate",
                "Excel": "Proficient"
            }},
            "recency_frequency": "Uses SQL and SSRS daily in current role",

            "education": [
                {{
                "degree": "Bachelor of Science (BSc)",
                "specialization": "Computer Science",
                "institution": "University of Madras",
                "gpa": "",
                "year": "2018"
                }}
            ],

            "certifications": [
                "Advanced SQL for Testers – Udemy",
                "ETL Testing Masterclass – Simplilearn"
            ],
            "tools_and_technologies_certified": ["SQL", "ETL Testing"],

            "relocation_preference": "Yes",
            "remote_preference": "Open to Remote",
            "city": "Chennai",
            "availability_status": "Currently employed",
            "notice_period": "30 Days",

            "personal_values": [
                "Data Integrity",
                "Team Collaboration",
                "Quality Ownership"
            ],
            "communication_style": "Professional and detail-oriented",
            "summary": "Meticulous QA Engineer with 5+ years of experience in SQL-driven data validation and test planning. Proven track record in ETL pipelines and reporting system QA with cross-functional team collaboration."
            }}
        Pass this to the resume_summarizer agent.
        """,
        llm_config={"config_list": [{"model": CONFIG["model"]}]},
        max_consecutive_auto_reply=1
        )

        resume_summarizer = AssistantAgent(
            name="resume_summarizer",
            system_message="""Create a professional summary from the extracted entities.
            
            Respond ONLY with this format:
            ```json
            {
                "resume_summary": "...",
                "status": "SUMMARIZED"
            }
            ```
            Pass this to the validator agent.""",
            llm_config={"config_list": [{"model": CONFIG["model"]}]},
            max_consecutive_auto_reply=1
        )

        validator = AssistantAgent(
            name="validator",
            system_message="""Validate and compile the final output.
        Combine the extracted resume fields and context into one coherent structure.

        Respond ONLY with this format:
        ```json
        {
        "final_result": {
                "name": "",
                "email": "",
                "phone": "",
                "linkedin": "",
                "location": "",
                "current_job_title": "",

                "experience": [
                    {
                    "title": "",
                    "company": "",
                    "start_date": "",
                    "end_date": "",
                    "duration": "",
                    "responsibilities": [],
                    "technologies": []
                    }
                ],
                "total_years_experience": "",
                "gap_years": "",

                "hard_skills": [],
                "soft_skills": [],
                "tools": [],
                "proficiency_level": {
                    "": ""
                },
                "recency_frequency": "",

                "education": [
                    {
                    "degree": "",
                    "specialization": "",
                    "institution": "",
                    "gpa": "",
                    "year": ""
                    }
                ],

                "certifications": [],
                "tools_and_technologies_certified": [],

                "relocation_preference": "",
                "remote_preference": "",
                "city": "",
                "availability_status": "",
                "notice_period": "",

                "personal_values": [],
                "communication_style": "",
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
        for msg in reversed(group_chat.messages):
            if data := extract_json(msg.get("content", "")):
                if "final_result" in data:
                    return data["final_result"]
                elif "extracted_entities" in data:
                    final_result.update(data["extracted_entities"])
                elif "resume_summary" in data:
                    final_result["resume_summary"] = data["resume_summary"]

        return final_result

    except Exception as e:
        print(f"Agentic parsing error: {str(e)}")
        return {}    

def hybrid_parse(text: str) -> Dict:
    """Combine parsing methods"""
    agentic_result = agentic_parse(text) if CONFIG["enable_openai"] else {}
    
    # Normalize skills format
    if "key_skills" in agentic_result:
        agentic_result["key_skills"] = normalize_skills(agentic_result["key_skills"])
    
    merged = {**agentic_result}
    
    cleaned = {}
    for k, v in merged.items():
        if v not in (None, "", [], {}):
            cleaned[k] = v
            
    return cleaned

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
class ResumeDocument(BaseModel):
    name: str = Field(..., min_length=2)
    email: Optional[str] = None
    phone: Optional[str] = None
    linkedin: Optional[str] = None
    portfolio: Optional[str] = None
    location: Optional[str] = None
    current_job_title: Optional[str] = None

    experience: Optional[List[Dict[str, Any]]] = None  # includes title, company, duration, etc.
    total_years_experience: Optional[str] = None
    gap_years: Optional[str] = None

    hard_skills: Optional[List[str]] = None
    soft_skills: Optional[List[str]] = None
    tools: Optional[List[str]] = None
    proficiency_level: Optional[Dict[str, str]] = None
    recency_frequency: Optional[str] = None

    education: Optional[List[Dict[str, Any]]] = None  # includes degree, specialization, etc.

    certifications: Optional[List[str]] = None
    tools_and_technologies_certified: Optional[List[str]] = None

    relocation_preference: Optional[str] = None
    remote_preference: Optional[str] = None
    city: Optional[str] = None
    availability_status: Optional[str] = None
    notice_period: Optional[str] = None

    personal_values: Optional[List[str]] = None
    communication_style: Optional[str] = None
    summary: Optional[str] = None

    resume_context: Optional[str] = None
    resume_summary: Optional[str] = None
    additional_fields: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(extra="forbid")

class SaveResumeRequest(BaseModel):
    parsed_data: Dict
    user_modified: bool
    changes: Optional[Dict] = None

    @field_validator('parsed_data')
    def validate_parsed_data(cls, v):
        try:
            return ResumeDocument(**v).model_dump()
        except ValidationError as e:
            raise ValueError(f"Invalid resume data: {e.errors()}")

# API Endpoints
@app.post("/parse_and_save_bulk")
async def parse_and_save_bulk_resumes(files: List[UploadFile] = File(...)):
    if not files:
        raise HTTPException(400, "No files provided")

    try:
        # ✅ Step 1: Use your existing helper
        resume_texts = [extract_text_from_file(file) for file in files]

        # Step 2: Parse concurrently
        parsed_resumes = run_bulk_resume_parsing(resume_texts)

        # Step 3: Save each result to MongoDB
        saved_ids = []
        for resume in parsed_resumes:
            resume["created_at"] = datetime.datetime.utcnow()
            result = resume_collection.insert_one(resume)
            saved_ids.append(str(result.inserted_id))

        return {"success": True, "saved_ids": saved_ids}

    except Exception as e:
        raise HTTPException(500, f"Bulk parsing failed: {str(e)}")

app.mount("/", StaticFiles(directory=".", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)