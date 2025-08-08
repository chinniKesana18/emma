# Libraries
import os
from fastapi.staticfiles import StaticFiles
import json
from fastapi import Body
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from typing import List, Dict, Optional, Any
from io import BytesIO
from docx import Document
from autogen import AssistantAgent, UserProxyAgent, GroupChat, GroupChatManager
from openai import OpenAI
from dotenv import load_dotenv
from pymongo import MongoClient
from pydantic import BaseModel, Field, ConfigDict, field_validator, ValidationError
import datetime
import fitz
from config import Config

# Load environment variables
load_dotenv()
os.environ["AUTOGEN_USE_DOCKER"] = "False"

# FastAPI Initiation
app = FastAPI(title="JD Parser", docs_url="/docs")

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
def get_llm_config():
    return {
        "config_list": [{
            "model": Config.MODEL_NAME,
            "api_key": Config.OPENAI_API_KEY,
        }],
        "timeout": Config.TIMEOUT,
        "temperature": Config.TEMPERATURE,
        "max_tokens": Config.MAX_TOKENS
    }

# Get MongoDB client
mongo_client = Config.get_mongo_client()
db = mongo_client["ATS"] if mongo_client else None
jd_collection = db["parsed_jds"] if db is not None else None

# Schemas
Keys = {
    "required": [
        "job_title",
        "company",
        "employment_type",
        "location",
        "job_summary",
        "responsibilities",
        "required_skills",
        "required_experience",
        "Context"
    ],
    "optional": [
        "company_intro",
        "working_hours",
        "working_conditions",
        "essential_functions",
        "education",
        "preferred_qualifications",
        "benefits",
        "bonuses",
        "testing_requirements"
    ],
    "field_descriptions": {
        "job_title": "Official position name",
        "location": "Location value",
        "company": "Legal employer name",
        "employment_type": "Full-time/Part-time/Contract/Temporary",
        "job_summary": "1-2 paragraph overview",
        "responsibilities": "List of core duties"
    }
}

def extract_text_from_file(file: UploadFile) -> str:
    """Extract text from PDF or DOCX files"""
    content = file.file.read()
    
    if file.content_type == "application/pdf":
        with fitz.open(stream=content, filetype="pdf") as doc:
            return "\n".join([page.get_text("text") for page in doc])
    elif "wordprocessingml" in file.content_type:
        doc = Document(BytesIO(content))
        text = [para.text for para in doc.paragraphs]
        tables = [cell.text for table in doc.tables for row in table.rows for cell in row.cells]
        return "\n".join(text + tables)
    else:
        raise HTTPException(400, "Unsupported file format")

def extract_json(content: str) -> Optional[Dict]:
    """Robust JSON extraction from agent responses"""
    try:
        if "```json" in content:
            json_str = content.split("```json")[1].split("```")[0].strip()
        elif "```" in content:
            json_str = content.split("```")[1].split("```")[0].strip()
        else:
            json_str = content[content.find("{"):content.rfind("}")+1]
        return json.loads(json_str)
    except Exception:
        return None

def agentic_parse(jd_text: str) -> Dict:
    """Improved agentic parser with proper data passing"""
    if not CONFIG["enable_openai"]:
        return {}

    try:
        # Define agents with clear roles and data formats
        entity_extractor = AssistantAgent(
            name="entity_extractor",
            system_message=f"""Extract these fields from the job description do not add your own data:
            {json.dumps(Keys['required'], indent=2)}
            
                Respond ONLY with this example format:
            json
                {{
                    "job_title": "string",
                    "company_name": "string",
                    "department": "string",
                    "job_level": "string",
                    "skills": {{
                    "hard_skills": [
                        {{
                        "skill_name": "string",
                        "proficiency_required": "string", // "Expert", "Intermediate", "Beginner"
                        "is_mandatory": "boolean",
                        "alternatives": ["string"] // Related/acceptable skills
                        }}
                    ],
                    "soft_skills": ["string"],
                    "tools_technologies": [
                        {{
                        "tool_name": "string",
                        "proficiency_required": "string",
                        "is_mandatory": "boolean"
                        }}
                    ]
                    }},
                    "experience": {{
                    "total_years_required": {{
                        "min": "number",
                        "max": "number"
                    }},
                    "relevant_experience_years": {{
                        "min": "number",
                        "max": "number"
                    }},
                    "preferred_job_titles": ["string"],
                    "preferred_industries": ["string"],
                    "acceptable_employment_gap": "number" // in months
                    }},
                    "education": {{
                    "minimum_degree": "string", // "Bachelor", "Master", "PhD", "Diploma"
                    "preferred_specializations": ["string"],
                    "institution_tier_preference": "string", // "Tier-1", "Tier-2", "Any"
                    "minimum_gpa": "number",
                    "is_education_mandatory": "boolean"
                    }},
                    "certifications": {{
                    "required_certifications": [
                        {{
                        "certification_name": "string",
                        "is_mandatory": "boolean",
                        "acceptable_alternatives": ["string"]
                        }}
                    ],
                    "preferred_certifications": ["string"]
                    }},
                    "location": {{
                    "work_locations": ["string"], // Cities where work is based
                    "work_mode": "string", // "Remote", "Onsite", "Hybrid"
                    "relocation_required": "boolean",
                    "relocation_assistance": "boolean"
                    }},
                    "availability": {{
                    "max_notice_period": "number", // in days
                    "preferred_start_date": "string", // ISO date
                    "urgency_level": "string" // "Immediate", "Normal", "Flexible"
                    }},
                    "cultural_fit": {{
                    "company_values": ["string"],
                    "work_culture_keywords": ["string"],
                    "team_structure": "string", // "Individual", "Collaborative", "Mixed"
                    }},
                    "diversity_preferences": {{
                    "diversity_goals": ["string"], // Optional organizational preferences
                    "inclusive_language": ["string"]
                    }},
                    ,
                    "compensation": {{
                    "salary_range": {{
                        "min": "number",
                        "max": "number",
                        "currency": "string"
                    }}
                    }},
                    "metadata": {{
                    "created_date": "string", // ISO date
                    "posted_by": "string",
                    "job_priority": "string", // "High", "Medium", "Low"
                    "application_deadline": "string" // ISO date
                    }}
                }},
                    "status": "EXTRACTED"
                
            Pass this to the validator agent.""",
            llm_config={"config_list": [{"model": CONFIG["model"]}]},
            max_consecutive_auto_reply=1
        )

        jd_summarixer = AssistantAgent(
            name="jd_summarixer",
            system_message="""Create a professional summary from the extracted entities.
            Include: job title, company, key responsibilities, and required qualifications.
            
            Respond ONLY with this format:
            ```json
            {
                "jd_summary": "...",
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
            Combine the extracted entities and summary into one coherent structure.
            
            Respond ONLY with this format:
        json
            {
                "final_result": {
                    "job_title": "",
                    "company_name": "",
                    "department": "",
                    "job_level": "",
                    "skills": {
                    "hard_skills": [
                        {
                        "skill_name": "",
                        "proficiency_required": "",
                        "is_mandatory": false,
                        "alternatives": []
                        }
                    ],
                    "soft_skills": [],
                    "tools_technologies": [
                        {
                        "tool_name": "",
                        "proficiency_required": "",
                        "is_mandatory": false
                        }
                    ]
                    },
                    "experience": {
                    "total_years_required": {
                        "min": 0,
                        "max": 0
                    },
                    "relevant_experience_years": {
                        "min": 0,
                        "max": 0
                    },
                    "preferred_job_titles": [],
                    "preferred_industries": [],
                    "acceptable_employment_gap": 0
                    },
                    "education": {
                    "minimum_degree": "",
                    "preferred_specializations": [],
                    "institution_tier_preference": "",
                    "minimum_gpa": 0,
                    "is_education_mandatory": false
                    },
                    "certifications": {
                    "required_certifications": [
                        {
                        "certification_name": "",
                        "is_mandatory": false,
                        "acceptable_alternatives": []
                        }
                    ],
                    "preferred_certifications": []
                    },
                    "location": {
                    "work_locations": [],
                    "work_mode": "",
                    "relocation_required": false,
                    "relocation_assistance": false
                    },
                    "availability": {
                    "max_notice_period": 0,
                    "preferred_start_date": "",
                    "urgency_level": ""
                    },
                    "cultural_fit": {
                    "company_values": [],
                    "work_culture_keywords": [],
                    "team_structure": ""
                    },
                    "diversity_preferences": {
                    "diversity_goals": [],
                    "inclusive_language": []
                    },
                    "compensation": {
                    "salary_range": {
                        "min": 0,
                        "max": 0,
                        "currency": ""
                    }
                    },
                    "metadata": {
                    "created_date": "",
                    "posted_by": "",
                    "job_priority": "",
                    "application_deadline": ""
                    }
                }
                    },
                "status": "COMPLETE"
            }
        """,
            llm_config={"config_list": [{"model": CONFIG["model"]}]},
            max_consecutive_auto_reply=1
        )

        # Configure group chat with proper sequencing
        group_chat = GroupChat(
            agents=[entity_extractor, jd_summarixer, validator],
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
            2. Create summary (jd_summarixer)
            3. Validate and compile (validator)
            
            JOB DESCRIPTION TEXT:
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
                elif "jd_summary" in data:
                    final_result["jd_summary"] = data["jd_summary"]

        return final_result

    except Exception as e:
        print(f"Agentic parsing error: {str(e)}")
        return {}
    
def hybrid_parse(text: str) -> Dict:
    """Combine parsing methods"""
    agentic_result = agentic_parse(text) if CONFIG["enable_openai"] else {}
    
    merged = {**agentic_result}
    
    cleaned = {}
    for k, v in merged.items():
        if v not in (None, "", [], {}):
            if isinstance(v, str) and k.endswith(('skills', 'qualifications', 'education')):
                if ',' in v:
                    v = [item.strip() for item in v.split(',')]
                elif ';' in v:
                    v = [item.strip() for item in v.split(';')]
            cleaned[k] = v
            
    return cleaned

# Pydantic Models
class JDDocument(BaseModel):
    # Basic Info
    job_id: Optional[str] = None
    job_title: str = Field(..., min_length=2)
    company_name: Optional[str] = None
    department: Optional[str] = None
    job_level: Optional[str] = None
    job_summary: Optional[str] = None
    responsibilities: List[str] = []
    
    # Structured AI Matching Fields
    skills: Dict[str, Any] = {
        "hard_skills": [],
        "soft_skills": [],
        "tools_technologies": []
    }
    
    experience: Dict[str, Any] = {
        "total_years_required": {"min": 0, "max": 0},
        "relevant_experience_years": {"min": 0, "max": 0},
        "preferred_job_titles": [],
        "preferred_industries": [],
        "acceptable_employment_gap": 0
    }
    
    education: Dict[str, Any] = {
        "minimum_degree": "",
        "preferred_specializations": [],
        "institution_tier_preference": "",
        "minimum_gpa": 0,
        "is_education_mandatory": False
    }
    
    certifications: Dict[str, Any] = {
        "required_certifications": [],
        "preferred_certifications": []
    }
    
    location: Dict[str, Any] = {
        "work_locations": [],
        "work_mode": "",
        "relocation_required": False,
        "relocation_assistance": False
    }
    
    availability: Dict[str, Any] = {
        "max_notice_period": 0,
        "preferred_start_date": "",
        "urgency_level": ""
    }
    
    cultural_fit: Dict[str, Any] = {
        "company_values": [],
        "work_culture_keywords": [],
        "team_structure": ""
    }
    
    compensation: Dict[str, Any] = {
        "salary_range": {
            "min": 0,
            "max": 0,
            "currency": "INR"
        }
    }
    
    # Metadata
    metadata: Dict[str, Any] = {
        "created_date": "",
        "posted_by": "",
        "job_priority": "",
        "application_deadline": ""
    }

    model_config = ConfigDict(extra="forbid")

# Updated Save Request to handle both formats
class SaveJDRequest(BaseModel):
    parsed_data: Dict
    user_modified: bool = False
    changes: Optional[Dict] = None

    @field_validator('parsed_data')
    def validate_parsed_data(cls, v):
        try:
            # Try to validate with the enhanced model
            return JDDocument(**v).model_dump(exclude_none=True)
        except Exception as e:
            # If validation fails, return as-is (for flexibility)
            print(f"Validation warning: {e}")
            return v

# API Endpoints
@app.post("/parse_jd")  
async def parse_jd(
    text: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None)
):
    if not text and not file:
        raise HTTPException(400, "Either text or file must be provided")
    
    try:
        # Process input
        if file:
            jd_text = extract_text_from_file(file)
            input_type = "file"
        else:
            jd_text = text
            input_type = "text"

        # Parse the text
        merged_result = hybrid_parse(jd_text)
        
        merged_result["created_at"] = datetime.datetime.utcnow()
        # Insert into MongoDB
        result = jd_collection.insert_one(merged_result)
        # Add inserted _id to result manually as a string
        merged_result["_id"] = str(result.inserted_id)

        # Prepare response
        response = {
            "success": True,
            "data": {k: v for k, v in merged_result.items() if v is not None},
            "input_type": input_type,
            "status": "complete"
        }

        return {"success": True,  "data": merged_result,  "input_type": input_type, "status": "complete"}
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, detail=f"Processing failed: {str(e)}")

app.mount("/", StaticFiles(directory=".", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)