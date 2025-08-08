# Libraries
import os
from fastapi.staticfiles import StaticFiles
import json
from fastapi import Body
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from typing import List, Dict, Optional, Any, Union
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
app = FastAPI(title="ATS", docs_url="/docs")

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
            system_message=f"""Extract these fields from the job description:
            {json.dumps(Keys['required'], indent=2)}
            
                Respond ONLY with this example format:
            json
                {{
                    "job_title": "Services Software Engineer",
                    "company": "",
                    "employment_type": "Full-time",
                    "location": {{
                        "work_mode": "Off-Shore",
                        "client_travel": "Occasional",
                        "city": "Any offshore hub (e.g., India, Philippines)",
                        "relocation": "May require travel to client sites"
                    }},
                    "job_summary": "The Services Software Engineer is responsible for creating databases with client data in pre-and post-sales processes, including data extraction, transformation, and load (ETL). Key tasks include optimizing conversions, recommending best practices, and collaborating with internal teams while traveling to client sites as needed.",
                    "responsibilities": [
                        "Build and analyze SQL queries",
                        "Create SQL scripts to resolve issues and provide client data",
                        "Plan and execute technical demo setups",
                        "Champion department initiatives and values",
                        "Develop solutions using best-of-breed technologies",
                        "Review business report requirements",
                        "Assist Customer Support/IT/DevOps teams in troubleshooting",
                        "Provide time management reporting",
                        "Identify improvement opportunities"
                    ],
                    "required_skills": {{
                        "Database": ["SQL Server", "SSMS", "SSRS", "SSIS"],
                        "Programming": ["C#", "ASP.NET", "JavaScript", "jQuery"],
                        "Web": ["HTML", "CSS", "JSON", "Ajax"],
                        "Tools": ["Azure DevOps", "Microsoft Excel"]
                    }},
                    "required_experience": {{
                        "Database": "1-3 years with SQL Server/SSMS/SSRS/SSIS",
                        "Programming": "1-3 years with C#, ASP.NET, JavaScript",
                        "Web": "1-3 years with HTML, CSS, jQuery",
                        "General": "Familiarity with Windows Services, Azure DevOps"
                    }},
                    "education": {{
                        "degree_required": "BS degree or equivalent real-world experience",
                        "specialization": "Computer Science, Engineering, or related field"
                    }},
                    "ai_matching_parameters": {{
                        "skill_matching": {{
                        "hard_skills": ["SQL", "SSIS", "SSRS", "C#", "JavaScript", "ASP.NET"],
                        "tools": ["SSMS", "Azure DevOps", "Microsoft Excel"],
                        "proficiency_level": "Intermediate (1-3 years)",
                        "recency_frequency": "Recent hands-on experience preferred"
                        }},
                        "experience_matching": {{
                        "years_of_experience": "1-3 years",
                        "job_title": ["Software Engineer", "Database Engineer", "ETL Developer"],
                        "industry": "Professional Services/SaaS",
                        "gap": "No significant employment gaps"
                        }},
                        "certification_matching": {{
                        "certifications_expected": ["Microsoft SQL Server Certifications"],
                        "tools_and_technologies": ["Azure DevOps", "SSMS"]
                        }},
                        "cultural_fit": {{
                        "value_alignment": ["Collaborative", "Process-driven", "Client-focused"],
                        "tone_and_communication": "Professional, clear, and proactive"
                        }}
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
                    "company": "",
                    "employment_type": "",
                    "location": {
                        "work_mode": "",
                        "client_travel": "",
                        "city": "",
                        "relocation": ""
                    },
                    "job_summary": "",
                    "responsibilities": [],
                    "required_skills": [],
                    "required_experience": [],
                    "education": {
                        "degree_required": "",
                        "specialization": "",
                        "institution_tier": "",
                        "gpa": ""
                    },
                    "jd_context": "",
                    "jd_summary": "",
                    "ai_matching_parameters": {
                        "skill_matching": {
                        "hard_skills": [],
                        "tools": [],
                        "proficiency_level": "",
                        "recency_frequency": ""
                        },
                        "experience_matching": {
                        "years_of_experience": "",
                        "job_title": "",
                        "total_experience_required": "",
                        "industry": "",
                        "gap": ""
                        },
                        "education_matching": {
                        "degree_required": "",
                        "specialization": "",
                        "institution_tier": "",
                        "gpa": ""
                        },
                        "certification_matching": {
                        "certifications_expected": [],
                        "tools_and_technologies": []
                        },
                        "location_preference": {
                        "remote": null,
                        "relocation_required": null,
                        "city_match": ""
                        },
                        "availability": {
                        "notice_period": "",
                        "availability_status": ""
                        },
                        "cultural_fit": {
                        "value_alignment": [],
                        "tone_and_communication": ""
                        },
                        "diversity": ""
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
    job_title: str = Field(..., min_length=2)
    company: Optional[str] = None
    employment_type: Optional[str] = None
    location: Optional[Dict[str, Any]] = None  # work_mode, city, travel, relocation
    job_summary: Optional[str] = None
    responsibilities: Optional[List[str]] = None
    required_skills: Optional[List[str]] = None
    required_experience: Optional[List[str]] = None
    education: Optional[Dict[str, Any]] = None
    jd_context: Optional[str] = None
    jd_summary: Optional[str] = None
    ai_matching_parameters: Optional[Dict[str, Any]] = None  # all matching sub-parameters

    model_config = ConfigDict(extra="forbid")

    @field_validator('required_skills', mode='before')
    def validate_skills(cls, v):
        if isinstance(v, str):
            return [x.strip() for x in v.split(',') if x.strip()]
        if isinstance(v, list):
            return v
        raise ValueError("Invalid format for required_skills")

    @field_validator('required_experience', mode='before')
    def validate_experience(cls, v):
        if isinstance(v, str):
            return [x.strip() for x in v.split('\n') if x.strip()]
        if isinstance(v, list):
            return v
        raise ValueError("Invalid format for required_experience")

class SaveJDRequest(BaseModel):
    parsed_data: Dict
    user_modified: bool
    changes: Optional[Dict] = None

    @field_validator('parsed_data')
    def validate_parsed_data(cls, v):
        try:
            # Accepts flexible structure
            return JDDocument(**v).model_dump()
        except ValidationError as e:
            raise ValueError(f"Invalid JD structure: {e.errors()}")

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

        # Prepare response
        response = {
            "success": True,
            "data": {k: v for k, v in merged_result.items() if v is not None},
            "input_type": input_type,
            "status": "complete"
        }

        return JSONResponse(response)

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, detail=f"Processing failed: {str(e)}")

@app.post("/save_jd")
async def save_jd_to_db(payload: SaveJDRequest = Body(...)):
    if jd_collection is None:
        raise HTTPException(500, "Database not connected")

    parsed = payload.parsed_data
    parsed["user_modified"] = payload.user_modified
    parsed["changes"] = payload.changes
    parsed["created_at"] = datetime.datetime.utcnow()

    result = jd_collection.insert_one(parsed)
    return {"success": True, "jd_id": str(result.inserted_id)}

app.mount("/", StaticFiles(directory=".", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)