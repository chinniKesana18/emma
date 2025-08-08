# Libraries
import os
import re
import json
import fitz
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from typing import List, Dict, Optional, Tuple
import datetime
from io import BytesIO
from docx import Document
from autogen import AssistantAgent, UserProxyAgent, ConversableAgent
from openai import OpenAI
from dotenv import load_dotenv
from pymongo import MongoClient
from pydantic import BaseModel, Field, ConfigDict, field_validator, ValidationError
import datetime
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from autogen import GroupChat, GroupChatManager
from contextlib import contextmanager
import threading
import _thread

# Load environment variables
load_dotenv()
os.environ["AUTOGEN_USE_DOCKER"] = "False"

# FastAPI Initiation
app = FastAPI(title="ATS")
app.add_middleware(CORSMiddleware, allow_origins=["*"])

# Initialize OpenAI client
try:
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    CONFIG = {
        "autogen_threshold": 0.8,
        "model": "gpt-4-1106-preview",
        "enable_openai": True if client.api_key else False
    }
except Exception:
    client = None
    CONFIG = {
        "autogen_threshold": 0.8,
        "model": "gpt-4-1106-preview",
        "enable_openai": True if client.api_key else False,
        "max_rounds": 10, 
        "timeout": 60, 
        "max_validation_attempts": 2,  # How many times to try validation
        "validation_timeout": 30  # Seconds before timing out
    }

# ========================
# DataBase Connections
# ========================

MONGO_URI = os.getenv("MONGO_URI")
mongo_client = MongoClient(MONGO_URI)
db = mongo_client["ATS"]
jd_collection = db["parsed_jds"]
resume_collection = db["parsed_resumes"]

# ========================
# SCHEMAS
# ========================

RESUME_SCHEMA = {
    "required": [
        "name",
        "address_info",
        "Email",
        "linked in url",
        "git url",
        "education",
        "skills",
        "projects",
        "professional_summary",
        "work_experience"
    ],
    
    "optional": [
        "certifications",
        "languages",
        "publications",
        "volunteer_experience",
        "awards",
        "references"
    ],
    
    "field_descriptions": {
        "name": "Full name of candidate",
        "contact_info": " phone, and optionally address",
        "professional_summary": "2-3 sentence career overview",
        "work_experience": "List of positions with company, title, dates, and bullet points",
        "education": "Degrees with institution names and dates",
        "skills": "Technical and soft skills"
    },
    
    "rules": {
        "work_experience": "Must include company name , title, and total dueration for each position",
        "education": "Must include degree and institution name",
        "Technical skills": 'the skills must be related to teachable abilities related to tasks and tools',
        "soft skills":"skills like are personal traits that influence how you interact and work with others."
    }
}

# ========================
# Helper Functions
# ========================

def extract_resume_name(text: str) -> Optional[str]:
    """Extract candidate name from resume text"""
    # Name is typically at the very top
    first_line = text.split('\n')[0].strip()
    # Simple check for name pattern (2-4 words, capitalized)
    if re.match(r'^([A-Z][a-z]+)(\s[A-Z][a-z]+){1,3}$', first_line):
        return first_line
    return None

def extract_contact_info(text: str) -> Dict:
    """Extract email, phone, and optionally address"""
    email = extract_clean_field(text, r'([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})')
    phone = extract_clean_field(text, r'(\+?\d[\d\s\-\(\)]{7,}\d)')
    
    # Address is trickier - look for multi-line pattern after name
    address_match = re.search(r'(?:\n\s*)(\d+\s+[\w\s]+,\s*\w{2,}\s+\d{5}(?:-\d{4})?)', text)
    address = address_match.group(1) if address_match else None
    
    return {
        "email": email,
        "phone": phone,
        "address": address
    }

def extract_work_experience(text: str) -> List[Dict]:
    """Enhanced work experience extraction"""
    experiences = []
    
    # Pattern to match company/position blocks
    exp_pattern = r'(?:Currently working as|Previously worked at)\s*\*\*(.*?)\*\*,\s*(.*?)\s*\*\*\((.*?)\)\*\*'
    
    for match in re.finditer(exp_pattern, text, re.DOTALL):
        position = match.group(1).strip()
        company = match.group(2).strip()
        dates = match.group(3).strip()
        
        # Find the corresponding project details
        details = []
        project_section = text[match.end():]
        next_section = re.search(r'(?:Currently working as|Previously worked at)', project_section)
        if next_section:
            project_section = project_section[:next_section.start()]
            
        # Extract bullet points
        bullets = re.findall(r'-\s*(.*?)(?=\n-|\n\w|\n$)', project_section, re.DOTALL)
        details.extend([b.strip() for b in bullets if b.strip()])
        
        experiences.append({
            "title": position,
            "company": company,
            "dates": dates,
            "details": details
        })
        
    return experiences

def extract_education(text: str) -> List[Dict]:
    """
    Extract education history from resume text with structured details.
    Returns list of education entries with degree, institution, dates, etc.
    """
    education_section = extract_section(text, r'education|academic background|degrees')
    
    if not education_section:
        return []
    
    # Pattern to match education entries
    pattern = r"""
        (?P<degree>[A-Z][a-zA-Z\s&]+(?:Degree|Diploma|Certificate|Studies)?)\s*  # Degree name
        (?:in\s*(?P<major>[A-Z][a-zA-Z\s&]+))?\s*                                # Optional major
        (?P<institution>[A-Z][a-zA-Z\s&.,-]+)\s*                                 # Institution name
        (?P<dates>\(?\d{4}\s*[–\-—to]+\s*\d{4}\)?|\w+\s*\d{4}\s*[–\-—to]+\s*     # Date range
        (?:present|current|\w+\s*\d{4})|(?:present|current))                     # Or single date
        (?P<details>.*?)(?=\n[A-Z][a-zA-Z\s&]+(?:Degree|Diploma|Certificate|Studies)?\s|\Z)
    """
    
    education = []
    for match in re.finditer(pattern, education_section, re.DOTALL | re.VERBOSE | re.IGNORECASE):
        details = [d.strip() for d in re.split(r'[\n•\-]', match.group('details')) if d.strip()]
        education.append({
            "degree": match.group('degree').strip(),
            "major": match.group('major').strip() if match.group('major') else None,
            "institution": match.group('institution').strip(),
            "dates": match.group('dates').strip(),
            "details": details,
            "gpa": extract_gpa(match.group('details'))  # Additional GPA extraction
        })
    
    return education

def extract_gpa(text: str) -> Optional[float]:
    """Extract GPA from education details if present"""
    gpa_match = re.search(r'(GPA|Grade Point Average)[:\s]*(\d\.\d{1,2})', text, re.IGNORECASE)
    return float(gpa_match.group(2)) if gpa_match else None

def extract_skills(text: str) -> Dict[str, List[str]]:
    """
    Extract categorized skills from resume text.
    Returns dictionary with technical and soft skills separated.
    """
    skills_section = extract_section(text, r'skills|technical skills|competencies')
    
    if not skills_section:
        return {"technical": [], "soft": []}
    
    # Common technical skill indicators
    tech_keywords = [
        'programming', 'framework', 'database', 'cloud', 'devops',
        'languages', 'tools', 'software', 'platform', 'technical'
    ]
    
    # Common soft skill indicators
    soft_keywords = [
        'communication', 'leadership', 'team', 'problem solving',
        'management', 'interpersonal', 'collaboration'
    ]
    
    # Split into items while preserving parenthetical groupings
    items = []
    current_item = ""
    in_parentheses = False
    
    for char in skills_section:
        if char == '(':
            in_parentheses = True
            current_item += char
        elif char == ')':
            in_parentheses = False
            current_item += char
        elif char in [',', ';', '\n'] and not in_parentheses:
            if current_item.strip():
                items.append(current_item.strip())
            current_item = ""
        else:
            current_item += char
    
    if current_item.strip():
        items.append(current_item.strip())
    
    # Categorize skills
    technical_skills = []
    soft_skills = []
    
    for item in items:
        # Clean each item
        item = re.sub(r'^[\d\-•]\s*', '', item)  # Remove bullets/numbers
        item = item.strip()
        
        if not item:
            continue
        
        # Check if item contains technical keywords
        is_technical = any(
            re.search(rf'\b{kw}\b', item, re.IGNORECASE)
            for kw in tech_keywords
        )
        
        # Check if item contains soft skill keywords
        is_soft = any(
            re.search(rf'\b{kw}\b', item, re.IGNORECASE)
            for kw in soft_keywords
        )
        
        # Special handling for programming languages
        is_programming = (
            "experience with" in item.lower() or 
            "knowledge of" in item.lower() or
            any(lang.lower() in item.lower() for lang in [
                'Python', 'Java', 'C++', 'JavaScript', 'SQL'
            ])
        )
        
        if is_technical or is_programming:
            technical_skills.append(item)
        elif is_soft:
            soft_skills.append(item)
        else:
            # Default to technical if contains typical tech terms
            if re.search(r'[A-Z]{2,}|[A-Z][a-z]+[A-Z]', item):  # Acronyms/camelCase
                technical_skills.append(item)
            else:
                soft_skills.append(item)
    
    return {
        "technical": technical_skills,
        "soft": soft_skills,
        "certifications": extract_certifications(text)
    }

def extract_certifications(text: str) -> List[str]:
    """Extract certifications from resume text"""
    cert_section = extract_section(text, r'certifications|licenses|qualifications')
    
    if not cert_section:
        return []
    
    # Pattern to match certification entries
    certs = []
    for match in re.finditer(r'([A-Z][a-zA-Z\s&]+(?:Certified|Certificate|License)\b[^.,;]*)', cert_section):
        cert = match.group(1).strip()
        # Clean up the certification text
        cert = re.sub(r'\([^)]*\)', '', cert)  # Remove parentheses
        cert = re.sub(r'[^a-zA-Z0-9\s-]', '', cert).strip()  # Remove special chars
        if cert:
            certs.append(cert)
    
    return certs

def normalize_jd_text(raw_text: str) -> str:
    """Convert any pasted JD into consistent format"""
    text = re.sub(r'[\•\-\*\]', '-', raw_text)  # Normalize bullets
    text = re.sub(r'\s+', ' ', text)  # Collapse whitespace
    text = re.sub(r'\n+', '\n', text)        # Standardize line breaks
    return text.strip()

def extract_clean_field(text: str, pattern: str, max_words: int = 15) -> Optional[str]:
    """Extract field and clean it up, limiting to key information"""
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return None
    
    extracted = match.group(1).strip()
    # Remove anything in parentheses that comes after the main info
    extracted = re.sub(r'\(.*?\)$', '', extracted).strip()
    # Remove trailing special characters
    extracted = re.sub(r'[:\-—–]\s*$', '', extracted).strip()
    # Limit to max_words if needed
    words = extracted.split()
    if len(words) > max_words:
        extracted = ' '.join(words[:max_words]) + '...'
    return extracted

def extract_text_from_file(file: UploadFile) -> str:
    """Enhanced file extraction with proper type detection"""
    try:
        raw_bytes = file.file.read()
        
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Uploaded file is empty")
        
        file.file.seek(0)
        
        text_content = ""
        tables_data = {}
        
        # Get file extension from filename if content_type is unreliable
        file_extension = file.filename.split('.')[-1].lower() if file.filename else ""
        
        # Handle PDF files
        if file.content_type == "application/pdf" or file_extension == "pdf":
            try:
                with fitz.open(stream=raw_bytes, filetype="pdf") as doc:
                    text_content = "\n".join([page.get_text("text") for page in doc])
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Invalid PDF file: {str(e)}")
            
        # Handle Word documents
        elif (file.content_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document" 
              or file_extension in ["docx", "doc"]):
            try:
                doc = Document(BytesIO(raw_bytes))
                text = [para.text for para in doc.paragraphs]
                tables = []
                for table in doc.tables:
                    for row in table.rows:
                        for cell in row.cells:
                            tables.append(cell.text)
                text = "\n".join(text + tables)
                print("the doc file text is....",text)
            except:
                raise HTTPException(400, "Invalid Word document")
            
        else:  # Plain text
            try:
                text_content = raw_bytes.decode('utf-8')
            except UnicodeDecodeError:
                raise HTTPException(400, "Unsupported file format")
            
        return (normalize_jd_text(text_content), tables_data)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, detail=f"File processing error: {str(e)}")

def extract_professional_summary(text: str) -> Optional[str]:
    """Extract the professional summary/objective section"""
    section = extract_section(text, r'professional summary|career objective|profile')
    if not section:
        return None
    
    # Clean up the summary
    summary = re.sub(r'\s+', ' ', section).strip()
    # Limit to 3 sentences
    sentences = re.split(r'(?<=[.!?])\s+', summary)
    if len(sentences) > 3:
        summary = ' '.join(sentences[:3]) + '...'
    
    return summary

def extract_projects(tables: List[List[List[str]]]) -> List[Dict]:
    """Improved project extraction that handles complex resume tables"""
    projects = []
    current_project = None
    
    for table in tables:
        if not table or len(table) < 2:
            continue
            
        for row in table:
            # Look for project name patterns
            if (len(row) > 0 and 
                any(x in row[0].lower() for x in ['project', 'plf', 'fms', 'olms'])):
                if current_project:  # Save previous project if exists
                    projects.append(current_project)
                
                current_project = {
                    "name": row[0].strip(),
                    "description": "",
                    "technologies": [],
                    "role": "",
                    "duration": ""
                }
                
                # Check if other columns contain additional info
                if len(row) > 1:
                    current_project["description"] = row[1].strip()
                    
            elif current_project:  # We're in a project block
                # Look for duration patterns
                if any(x in row[0].lower() for x in ['duration', 'date']):
                    current_project["duration"] = row[1] if len(row) > 1 else ""
                
                # Look for technology mentions
                if any(x in row[0].lower() for x in ['tech', 'stack', 'tools']):
                    techs = row[1] if len(row) > 1 else row[0]
                    current_project["technologies"] = [
                        t.strip() for t in techs.split(',') if t.strip()
                    ]
                
                # Accumulate description from multiple rows
                elif row[0].strip() and not any(
                    x in row[0].lower() for x in ['role', 'responsibilit']
                ):
                    current_project["description"] += "\n" + row[0].strip()
    
    if current_project:  # Add the last project
        projects.append(current_project)
        
    return projects

def extract_section(text: str, section_name: str) -> str:
    """Extract a complete section until next section starts"""
    # Use lookahead to find text until next section or end
    pattern = rf'(?:{section_name})[:\s]*(.*?)(?=\n\s*\n|\n\s*[A-Z][a-z]+\s*:|$)'
    match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else ""  

def extract_projects_from_experience(text: str) -> List[Dict]:
    """Extract projects embedded in professional experience sections"""
    projects = []
    
    # Split text into project blocks
    project_blocks = re.split(
        r'(Project \d+|PLF|FMS|OLMS|Quality Control of Fertilizers)[:\s]*',
        text, 
        flags=re.IGNORECASE
    )
    
    for i in range(1, len(project_blocks), 2):
        name = project_blocks[i]
        content = project_blocks[i+1] if i+1 < len(project_blocks) else ""
        
        # Extract duration
        duration_match = re.search(
            r'Duration\s*:\s*(\d{2}/\d{2}/\d{4}\s*to\s*\d{2}/\d{2}/\d{4})', 
            content
        )
        
        # Extract technologies
        tech_matches = re.findall(
            r'(?:Tech|Tools|Stack)[:\s]*(.*?)(?:\n|$)', 
            content, 
            re.IGNORECASE
        )
        
        projects.append({
            "name": name.strip(),
            "description": " ".join(content.split()[:100]),  # First 100 words
            "duration": duration_match.group(1) if duration_match else "",
            "technologies": [
                t.strip() 
                for tech in tech_matches 
                for t in tech.split(',')
            ],
            "role": "Developer"  # Default role
        })
    
    return projects

def is_complex_table(table: List[List[str]]) -> bool:
    """Determine if a table has complex structure that needs special parsing"""
    if not table or len(table) < 2:
        return False
    
    # Check for multi-column tables with merged cells or complex headers
    if len(table[0]) > 3:  # More than 3 columns is likely complex
        return True
    
    # Check for merged cells (empty cells in first row)
    if any(not cell.strip() for cell in table[0]):
        return True
        
    # Check for multi-line headers
    if any('\n' in cell for row in table[:2] for cell in row):
        return True
        
    return False

# ========================
# Core Parsing Functions
# ========================

@contextmanager
def timeout(seconds):
    timer = threading.Timer(seconds, lambda: _thread.interrupt_main())
    timer.start()
    try:
        yield
    except KeyboardInterrupt:
        raise TimeoutError("Operation timed out")
    finally:
        timer.cancel()

def parse_complex_tables_with_openai(tables: List[List[List[str]]], original_text: str = "") -> str:
    """Convert complex tables to text using OpenAI"""
    if not CONFIG["enable_openai"]:
        return original_text
    
    try:
        # Prepare table descriptions
        table_descriptions = []
        for i, table in enumerate(tables, 1):
            if not is_complex_table(table):
                continue
                
            table_str = "\n".join(["\t".join(row) for row in table])
            table_descriptions.append(f"Table {i}:\n{table_str}\n")
        
        if not table_descriptions:
            return original_text
            
        prompt = f"""Convert these complex resume tables into well-structured text paragraphs. 
        Preserve ALL information but format it naturally. Include:
        - Job titles, companies and dates for work experience
        - Degree names, institutions and dates for education
        - Detailed skill descriptions
        - Project names, durations and technologies
        
        TABLES:
        {"\n".join(table_descriptions)}
        
        Return ONLY the cleaned text with no additional commentary."""
        
        response = client.chat.completions.create(
            model=CONFIG["model"],
            messages=[{
                "role": "system", 
                "content": "You are an expert resume formatter. Convert tables to clean paragraphs."
            }, {
                "role": "user",
                "content": prompt
            }],
            temperature=0.3
        )
        
        cleaned_text = response.choices[0].message.content
        return f"{original_text}\n\n{cleaned_text}" if original_text else cleaned_text
        
    except Exception as e:
        print(f"OpenAI table parsing error: {str(e)}")
        return original_text
    
def hybrid_resume_parse(text: str, file: Optional[UploadFile] = None) -> Dict:
    """Enhanced resume parser with proper table handling"""
    # Initialize result
    parsed_data = {
        "projects": [],
        "skills": {
            "technical": [],
            "soft": []
        }
    }
    
    # Process file if provided
    if file:
        text_content, tables_data = extract_text_from_file(file)
        
        # Check for complex tables
        complex_tables = []
        if tables_data:
            for table_type in ["work_experience", "education", "skills", "projects"]:
                if table_type in tables_data and tables_data[table_type]:
                    # Check if any table is complex
                    if any(is_complex_table(t) for t in tables_data[table_type]):
                        complex_tables.extend(tables_data[table_type])
        
        if complex_tables:
            # Use OpenAI to parse complex tables
            combined_text = parse_complex_tables_with_openai(complex_tables, text_content)
            if combined_text:
                text = combined_text if not text else text + "\n" + combined_text
        else:
            text = text_content if not text else text + "\n" + text_content
            
            # Extract projects from tables if no complex tables found
            if "professional experience" in text.lower():
                projects = extract_projects_from_experience(text)
                if projects:
                    parsed_data["projects"].extend(projects)
            
            # Extract skills from tables
            if tables_data.get("skills"):
                if isinstance(tables_data["skills"], list):
                    parsed_data["skills"]["technical"].extend(tables_data["skills"])
                elif isinstance(tables_data["skills"], dict):
                    for skill_type in ["technical", "soft"]:
                        if skill_type in tables_data["skills"]:
                            parsed_data["skills"][skill_type].extend(tables_data["skills"][skill_type])
    
    # Standard parsing
    rule_based = rule_based_resume_parse(text)
    
    # AI parsing if enabled
    agentic = resume_agentic_parse(text) if CONFIG["enable_openai"] else {}
    
    # Merge all sources with priority:
    # 1. Rule-based (most reliable for basic fields)
    # 2. Table data (if not complex)
    # 3. Agentic parse
    merged = {**rule_based, **parsed_data, **agentic}
    
    # Deduplicate skills
    if "skills" in merged:
        for skill_type in ["technical", "soft"]:
            if skill_type in merged["skills"]:
                merged["skills"][skill_type] = list(dict.fromkeys(merged["skills"][skill_type]))
    
    return {k: v for k, v in merged.items() if v not in (None, "", [], {})}

def rule_based_resume_parse(text: str) -> Dict:
    """Initial parsing with precise field extraction for resumes"""
    normalized = normalize_jd_text(text)
    
    # Extract sections first to prevent overlap
    work_section = extract_section(normalized, "work experience|professional experience")
    education_section = extract_section(normalized, "education|academic background")
    skills_section = extract_section(normalized, "skills|technical skills|competencies")
    projects_section = extract_section(normalized, "projects|key projects")
    
    result = {
        "name": extract_resume_name(normalized),
        "contact_info": extract_contact_info(normalized),
        "professional_summary": extract_professional_summary(normalized),
        "work_experience": extract_work_experience(work_section),
        "education": extract_education(education_section),
        "skills": extract_skills(skills_section),
        "projects": extract_projects(projects_section),
        "certifications": extract_certifications(normalized)
    }
    
    # Clean up empty fields and trim long strings
    cleaned_result = {}
    for k, v in result.items():
        if isinstance(v, str):
            v = v.strip()
            if v and len(v.split()) > 20:  # If too long, take first part
                v = ' '.join(v.split()[:20]) + '...'
        if v not in (None, "", [], {}):
            cleaned_result[k] = v
    
    return cleaned_result

def openai_parse(text: str) -> Dict:
    """AI-enhanced parsing with strict schema and keyword focus"""
    if not CONFIG["enable_openai"]:
        return {}
    
    try:
        prompt = f"""Extract the most important keywords and structured data from this job description.
        Focus on extracting only the most salient information for each field. Be concise and precise.

        Required fields with examples:
        - job_title: "Senior Software Engineer" (clean, without location or other details)
        - location: "New York, NY" or "Remote" (just the location)
        - job_summary: 1-2 sentence overview
        - responsibilities: ["Develop features", "Write tests"] (only key bullet points)
        - required_qualifications: ["5+ years Python", "CS degree"] (only key requirements)
        - employment_type: "Full-time" (just the type)
        - experience: "5+ years" (just the requirement)
        - education: ["Bachelor's degree"] (just the requirements)
        - salary: "$120,000 - $140,000" (just the numbers/range)
        - working_hours: "9am-5pm" (just the schedule)
        - company: "Tech Corp Inc." (just the name)

        Rules:
        1. Extract ONLY explicitly stated information
        2. Never include explanatory text in fields
        3. For lists, extract only the key bullet points
        4. Keep strings short and to the point
        5. If information is missing, set to null
        6. Never combine multiple fields

        Job Description:
        {text[:8000]}"""
        
        response = client.chat.completions.create(
            model=CONFIG["model"],
            messages=[{
                "role": "system",
                "content": "You are a precise job description keyword extractor. Return only the most important information in a clean structured format."
            }, {
                "role": "user",
                "content": prompt
            }],
            response_format={"type": "json_object"},
            temperature=0.1  # Low temperature for minimal creativity
        )
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        print(f"OpenAI parsing error: {str(e)}")
        return {}   

def autogen_validate_resume(data: Dict, original_text: str) -> Dict:
    """Specialized validator for resume data with proper scoring"""
    if not CONFIG["enable_openai"]:
        return data
    
    # Normalize and truncate text for the prompt
    original_text = normalize_jd_text(original_text[:3000])
    original_text = re.sub(r'\.[^\.]*$', '.', original_text)

    try:
        validator = AssistantAgent(
            name="Resume_Validator",
            llm_config={
                "config_list": [{"model": CONFIG["model"]}],
                "temperature": 0
            },
            system_message=f"""
            RESUME VALIDATION PROTOCOL:
            1. Validate this EXTRACTED RESUME DATA against ORIGINAL TEXT
            2. ORIGINAL TEXT: {original_text[:3000]}
            3. Use RESUME_SCHEMA: {json.dumps(RESUME_SCHEMA, indent=2)}
            4. Return ONLY this format:
            ```json
            {{
                "validated_data": {{
                    "field1": {{
                        "value": "corrected_value",
                        "confidence": 0.95,
                        "source": "text_excerpt"
                    }},
                    ...
                }},
                "validation_metrics": {{
                    "completeness_score": 0.0-1.0,
                    "missing_required_fields": ["field1", "field2"],
                    "skill_coverage": {{
                        "technical": 0.0-1.0,
                        "soft": 0.0-1.0
                    }},
                    "experience_quality": 0.0-1.0
                }}
            }}
            ```
            """
        )

        user_proxy = UserProxyAgent(
            "Resume_Validation_Proxy",
            human_input_mode="NEVER",
            max_consecutive_auto_reply=1,
            is_termination_msg=lambda x: x.get("content", "").find('validated_data') != -1,
            code_execution_config=False
        )

        user_proxy.initiate_chat(
            validator,
            message=f"""
            Please validate this extracted resume data:
            {json.dumps(data, indent=2)}
            """
        )

        # Extract validation result
        last_msg = validator.last_message().get("content", "")
        if "```json" in last_msg:
            validation_result = json.loads(last_msg.split("```json")[1].split("```")[0].strip())
            
            # Merge validated fields
            if "validated_data" in validation_result:
                for field in validation_result["validated_data"]:
                    if validation_result["validated_data"][field].get("value"):
                        data[field] = validation_result["validated_data"][field]["value"]
                
                # Add resume-specific validation metadata
                data["resume_validation"] = {
                    "metrics": validation_result.get("validation_metrics", {}),
                    "confidence_scores": {
                        field: details.get("confidence", 0.0)
                        for field, details in validation_result["validated_data"].items()
                    }
                }
        return data

    except Exception as e:
        print(f"Resume validation error: {str(e)}")
        return data
    
def resume_agentic_parse(resume_text: str) -> Dict:
    """Optimized agentic parser for resumes with proper QC output handling"""
    if not CONFIG["enable_openai"]:
        return {}

    try:
        with timeout(CONFIG.get("timeout", 60)):
            # =============================================
            # 1. PROPERLY SEQUENCED AGENTS
            # =============================================
            agents = [
                # --- Personal Info Specialist (First) ---
                AssistantAgent(
                    name="Personal_Info_Specialist",
                    system_message="""You are FIRST in sequence. Extract ONLY:
                    ```json
                    {
                        "name": "(Full name)",
                        "contact_info": {
                            "email": "",
                            "phone": "",
                            "address": ""
                        },
                        "professional_summary": "(in 2-3 sentences keeping only a concise summary here without skills and other fields)"
                    }
                    ```
                    RULES:
                    1. Respond ONLY with this JSON structure
                    2. Pass to Work_History_Specialist next""",
                    llm_config={"config_list": [{"model": CONFIG["model"]}]},
                    max_consecutive_auto_reply=1
                ),
                
                # --- Work History Specialist (Second) ---
                AssistantAgent(
                    name="Work_History_Specialist",
                    system_message="""You are SECOND in sequence. Extract ONLY:
                    ```json
                    {
                        "work_experience": [{
                            "title": "",
                            "company": "",
                            "dates": ""
                        }]
                    }
                    ```
                    RULES:
                    1. Wait for Personal_Info_Specialist first
                    2. Respond ONLY with this JSON
                    3. Pass to Education_Specialist next""",
                    llm_config={"config_list": [{"model": CONFIG["model"]}]},
                    max_consecutive_auto_reply=1
                ),
                
                # --- Education Specialist (Third) ---
                AssistantAgent(
                    name="Education_Specialist",
                    system_message="""You are THIRD in sequence. Extract ONLY:
                    ```json
                    {
                        "education": [{
                            "degree": "",
                            "institution": "",
                            "dates": ""
                        }]
                    }
                    ```
                    RULES:
                    1. Wait for Work_History_Specialist first
                    2. Respond ONLY with this JSON
                    3. Pass to Skills_Specialist next""",
                    llm_config={"config_list": [{"model": CONFIG["model"]}]},
                    max_consecutive_auto_reply=1
                ),
                
                # --- Skills Specialist (Fourth) ---
                AssistantAgent(
                    name="Skills_Specialist",
                    system_message="""You are FOURTH in sequence. 
                    Extract ALL skills in the given input which can be in tabular format.
                    skills can be sometimes present under particular fields check whole input for various skills and group them:

                    SEARCH FOR:
                    1. Any section with 'skills' in title or sub-title or heading or sub-heading
                    2. Bullet points starting with skill names
                    3. Table-like structures with skill infomation under any heading or field
                    4. Group as technical skills or soft skills if you can
                    5. return only required data which you find and oraginze it accordingly  

                    ```json
                    {
                        "skills": {technical_skills = [],
                                   soft_skills = []
                                   },
                        "certifications": []
                    }
                    ```
                    RULES:
                    1. Wait for Education_Specialist first
                    2. Respond ONLY with this JSON
                    3. Pass to Projects_Specialist next""",
                    llm_config={"config_list": [{"model": CONFIG["model"]}]},
                    max_consecutive_auto_reply=1
                ),

                # --- Projects Specialist (Fifth) ---
                AssistantAgent(
                    name="Projects_Specialist",
                    system_message="""You are FIFTH in sequence. Extract ALL projects from:
                    1. Explicit 'Projects' sections
                    2. Tables with project information
                    3. Work experience descriptions containing project details
                    
                    Return structured data:
                    ```json
                    {
                        "projects": [{
                            "name": "Project Name",
                            "duration": "Time period",
                            "role": "Candidate's role",
                            "description": "Detailed project description",
                            "technologies": ["Tech1", "Tech2"]
                        }]
                    }
                    ```
                    RULES:
                    1. Wait for Skills_Specialist first
                    2. Extract from both text and tables
                    3. Pass to Quality_Control next""",
                    llm_config={"config_list": [{"model": CONFIG["model"]}]},
                    max_consecutive_auto_reply=1
                ),
                
                # --- Quality Control (Last) ---
                ConversableAgent(
                    name="Quality_Control",
                    system_message=f"""You are LAST in sequence. After ALL others complete:
                    1. COMPILE all extracted data
                    2. VALIDATE against RESUME_SCHEMA:
                    {json.dumps(RESUME_SCHEMA["required"], indent=4)}
                    3. RETURN EXACTLY:
                    ```json
                    {{
                        "final_result": {{ /* compiled data */ }},
                        "validation_metrics": {{
                            "missing_fields": ["field1", "field2"],
                            "confidence_score": 0.0-1.0
                        }},
                        "status": "COMPLETE"
                    }}
                    ```
                    TERMINATION RULES:
                    1. MUST include "status": "COMPLETE"
                    2. MUST end with closing ```""",
                    llm_config={"config_list": [{"model": CONFIG["model"]}]},
                    max_consecutive_auto_reply=1
                )
            ]
            
            # =============================================
            # 2. ENHANCED GROUP CHAT CONFIGURATION
            # =============================================
            group_chat = GroupChat(
                agents=agents,
                messages=[],
                max_round=len(agents)*2 + 3,  # Allow for retries
                speaker_selection_method="round_robin",
                allow_repeat_speaker=False
            )

            manager = GroupChatManager(
                groupchat=group_chat,
                llm_config={
                    "config_list": [{"model": CONFIG["model"]}],
                    "temperature": 0
                },
                is_termination_msg=lambda x: (
                    isinstance(x, dict) and 
                    '"status": "COMPLETE"' in x.get("content", "")
                ),
                human_input_mode="NEVER",
                max_consecutive_auto_reply=len(agents) + 1
            )

            # =============================================
            # 3. STRICT INITIATION PROTOCOL
            # =============================================
            user_proxy = UserProxyAgent(
                "Admin",
                human_input_mode="NEVER",
                max_consecutive_auto_reply=0,
                code_execution_config=False
            )

            initiation_message = f"""
            STRICT SEQUENTIAL PROTOCOL:
            1. Personal_Info_Specialist → 
            2. Work_History_Specialist → 
            3. Education_Specialist → 
            4. Skills_Specialist → 
            5. Projects_Specialist → 
            6. Quality_Control

            RESUME TEXT:
            {resume_text[:8000]}
            """

            user_proxy.initiate_chat(
                manager,
                message=initiation_message,
                clear_history=True
            )

            # =============================================
            # 4. ROBUST RESULT EXTRACTION
            # =============================================
            qc_output = None
            for msg in reversed(group_chat.messages):
                if msg.get('name') == 'Quality_Control':
                    content = msg.get('content', '')
                    if '"status": "COMPLETE"' in content:
                        try:
                            if "```json" in content:
                                json_str = content.split("```json")[1].split("```")[0].strip()
                            else:
                                json_str = content.split("```")[1].split("```")[0].strip()
                            qc_output = json.loads(json_str)
                            break
                        except json.JSONDecodeError:
                            continue

            if qc_output and 'final_result' in qc_output:
                return qc_output['final_result']
            return {}

    except TimeoutError:
        print("Resume parsing timed out")
        return {}
    except Exception as e:
        print(f"Resume parsing error: {str(e)}")
        return {}

# ========================
# PyDantic Classes
# ========================

class ResumeDocument(BaseModel):
    """Flexible resume model with core validation"""
    name: str = Field(..., min_length=2)
    contact_info: Dict[str, Optional[str]] = Field(
        default_factory=lambda: {
            "email": None,
            "phone": None,
            "address": None
        }
    )
    professional_summary: Optional[str] = None
    work_experience: List[Dict] = Field(
        default_factory=list,
        description="List of work experiences with title, company, dates, and details"
    )
    education: List[Dict] = Field(
        default_factory=list,
        description="List of education entries with degree, institution, and dates"
    )
    skills: Dict[str, List[str]] = Field(
        default_factory=lambda: {
            "technical": [],
            "soft": [],
            "certifications": []
        }
    )
    
    # Optional fields
    projects: Optional[List[Dict]] = None
    languages: Optional[List[str]] = None
    
    # Pydantic v2 config
    model_config = ConfigDict(extra="allow")
    
    @field_validator('work_experience')
    def validate_work_experience(cls, v):
        for exp in v:
            if not all(key in exp for key in ['title', 'company', 'dates']):
                raise ValueError("Each work experience must have title, company and dates")
        return v
    
    @field_validator('education')
    def validate_education(cls, v):
        for edu in v:
            if not all(key in edu for key in ['degree', 'institution']):
                raise ValueError("Each education entry must have degree and institution")
        return v
    
    @field_validator('skills')
    def validate_skills(cls, v):
        if not v.get("technical") or len(v["technical"]) < 3:
            raise ValueError("At least 3 technical skills required")
        return v

class SaveResumeRequest(BaseModel):
    """Wrapper for resume save request with dynamic data support"""
    parsed_data: Dict
    user_modified: bool
    changes: Optional[Dict] = None
    
    @field_validator('parsed_data')
    def validate_parsed_data(cls, v):
        """Convert and validate the dynamic input against ResumeDocument"""
        try:
            # Ensure required fields are present
            if not v.get("name"):
                raise ValueError("Name is required")
                
            if not v.get("contact_info", {}).get("email"):
                raise ValueError("Email is required")
                
            if not v.get("work_experience"):
                raise ValueError("At least one work experience is required")
                
            # Convert to ResumeDocument
            return ResumeDocument(**v).model_dump()
        except ValidationError as e:
            error_messages = []
            for error in e.errors():
                field = ".".join(str(loc) for loc in error['loc'])
                error_messages.append(f"{field}: {error['msg']}")
            raise ValueError(f"Resume validation errors: {', '.join(error_messages)}")
        
# ========================
# API Endpoints
# ========================


@app.post("/parse_resume")
async def parse_resume(
    text: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    enable_validation: bool = Form(True)
):
    if not text and not file:
        raise HTTPException(400, "Either text or file must be provided")
    
    try:
        parsed_data = {}
        input_type = "text" if text else "file"
        
        if file:
            # Get both text and tables from file
            text_content, tables_data = extract_text_from_file(file)
            # Parse the text content
            parsed_data = hybrid_resume_parse(text_content, None)
            # Explicitly merge table data
            for key in ["work_experience", "education", "skills", "projects"]:
                if key in tables_data and tables_data[key]:
                    if key not in parsed_data:
                        parsed_data[key] = []
                    if isinstance(parsed_data[key], list):
                        parsed_data[key].extend(tables_data[key])
                    elif isinstance(parsed_data[key], dict) and key == "skills":
                        for skill_type in ["technical", "soft"]:
                            if skill_type in tables_data[key]:
                                parsed_data[key][skill_type].extend(tables_data[key][skill_type])
        else:
            # Just parse the text input
            parsed_data = hybrid_resume_parse(text, None)
        
        if enable_validation and CONFIG["enable_openai"]:
            validation_text = text if text else text_content
            parsed_data = autogen_validate_resume(parsed_data, validation_text)

        return JSONResponse({
            "success": True,
            "data": parsed_data,
            "input_type": input_type,
            "parse_mode": "autogen+validation" if enable_validation else "hybrid",
            "status": "review_needed",
            "tables_processed": bool(file)  # Indicate if tables were processed
        })

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, detail=f"Processing failed: {str(e)}")
   
@app.post("/save_resume")
async def save_resume_to_db(request: SaveResumeRequest):
    try:
        # The request.parsed_data is already validated by SaveResumeRequest
        resume_doc = request.parsed_data
        
        # Add metadata
        resume_doc.update({
            "parsed_at": datetime.datetime.now(),
            "source": "file" if request.user_modified else "text",
            "changes": request.changes or {}
        })
        
        # Insert into MongoDB
        result = resume_collection.insert_one(resume_doc)
        
        return JSONResponse({
            "success": True,
            "saved_id": str(result.inserted_id),
            "stored_fields": list(resume_doc.keys())
        })
        
    except ValidationError as e:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Validation error",
                "errors": e.errors(),
                "required_fields": list(ResumeDocument.model_fields.keys())
            }
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Database error: {str(e)}"
        )
    
app.mount("/", StaticFiles(directory=".", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)