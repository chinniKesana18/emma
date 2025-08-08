# Libraries
import os
import re
import json
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from typing import List, Dict, Optional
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
import fitz

# Load environment variables
load_dotenv()
os.environ["AUTOGEN_USE_DOCKER"] = "False"

OPENAI_API_KEY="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"

# FastAPI Initiation
app = FastAPI(title="ATS",docs_url="/docs", )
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

FULL_SCHEMA = {
    # Critical fields that MUST be present in every job description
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
    
    # Fields that enhance the JD but aren't deal-breakers if missing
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
    
    # Metadata for validation
    "field_descriptions": {
        "job_title": "Official position name (e.g. 'Senior HR Manager')",
        "location": "given value in location field (e.g. 'Remote', 'New York')",
        "company": "Legal employer name",
        "employment_type": "Full-time/Part-time/Contract/Temporary",
        "job_summary": "1-2 paragraph overview of role purpose",
        "responsibilities": "List of core duties (action verbs required)"
        # ... other field docs ...
    },
    
    # Validation rules
    "rules": {
        "required_skills": "Minimum 3 items required",
        "employment_type": "Must match enum: Full-time|Part-time|Contract|Temporary",
        "location": "Must not be missed if present"
}}

# ========================
# Helper Functions
# ========================

def extract_dynamic_fields(text: str) -> Dict:
    """Extract both standard and non-standard fields from text"""
    patterns = {
        "security_clearance": r"security clearance[:\s]*(required|preferred|not required)",
        "relocation_package": r"relocation (assistance|package)[:\s]*(.*?)(?:\n|$)",
        "work_authorization": r"work authorization[:\s]*(.*?)(?:\n|$)",
        "reporting_to": r"reports? to[:\s]*(.*?)(?:\n|$)",
        "travel_requirements": r"travel\s*requirements[:\s]*(.*?)(?:\n|$)",
        # Add more patterns as needed
    }
    
    results = {}
    for field, pattern in patterns.items():
        if match := re.search(pattern, text, re.IGNORECASE):
            # Use the last group that matched (most specific capture)
            results[field] = match.group(match.lastindex or 1).strip()
    
    return results

def normalize_jd_text(raw_text: str) -> str:
    """Convert any pasted JD into consistent format while preserving structure."""
    # First, preserve line breaks and normalize bullet characters
    text = re.sub(r'\r\n', '\n', raw_text)           # Normalize Windows line endings
    text = re.sub(r'[\•\-\*\]', '-', text)          # Normalize bullets
    text = re.sub(r'[ \t]+', ' ', text)              # Collapse multiple spaces/tabs
    text = re.sub(r'\n\s*\n+', '\n\n', text)         # Collapse extra blank lines to max two
    text = re.sub(r'[ \t]+\n', '\n', text)           # Remove trailing spaces before newlines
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

def extract_keywords(text: str, section_header: str, min_length: int = 3) -> List[str]:
    """Extract keywords while preserving tool groupings in parentheses"""
    # Find the section content
    section_pattern = rf'(?:{section_header})[:\s]*(.*?)(?:\n\w|$)'
    match = re.search(section_pattern, text, re.DOTALL | re.IGNORECASE)
    if not match:
        return []
    
    content = match.group(1)
    items = []
    current_item = []
    in_parentheses = False
    
    for char in content:
        if char == '(':
            in_parentheses = True
            current_item.append(char)
        elif char == ')':
            in_parentheses = False
            current_item.append(char)
        elif char in '\n,;' and not in_parentheses:
            # Split only when not inside parentheses
            if current_item:
                item = ''.join(current_item).strip()
                if item:  # Only add non-empty items
                    items.append(item)
                current_item = []
        else:
            current_item.append(char)
    
    # Add the last item if exists
    if current_item:
        item = ''.join(current_item).strip()
        if item:
            items.append(item)
    
    # Clean and filter items
    keywords = []
    for item in items:
        # Remove bullet points/numbers at start
        item = re.sub(r'^[\d\-•]\s*', '', item).strip()
        
        # Filter short items (unless acronyms)
        if len(item) >= min_length or (item.isupper() and len(item) >= 2):
            keywords.append(item)
    
    return keywords

def extract_text_from_file(file: UploadFile) -> tuple[str, dict]:
    content = file.file.read()
    
    if file.content_type == "application/pdf":
        with fitz.open(stream=content,filetype="pdf") as doc:
            text = "\n".join([page.get_text("text") for page in doc])
            
    elif "wordprocessingml" in file.content_type:
        doc = Document(BytesIO(content))
        text = [para.text for para in doc.paragraphs]
        tables=[]
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    tables.append(cell.text)
        text = "\n".join(text + tables)
        print("the doc text iss...",text)
                
    else:
        print("please upload the correct format file...")
    
    # Apply complex preprocessing
    #processed_text = preprocess_complex_document(text)
    return text

def extract_precise_job_title(text: str) -> Optional[str]:
    """Extract and clean job title with multiple fallbacks"""
    # Try explicit title patterns first
    patterns = [
        r'job\s*title[:\s]*(.*?)(?:\n|$)',
        r'position\s*title[:\s]*(.*?)(?:\n|$)',
        r'role[:\s]*(.*?)(?:\n|$)',
        r'we\s+are\s+hiring\s+(?:a|an)\s+(.*?)(?:\n|$)',
        r'^(.*?)(?:\n|$)'
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            title = match.group(1).strip()
            if title:
                # Clean up the title
                title = re.split(r'[–\-—]', title)[0].strip()  # Split on separators
                title = re.sub(r'\(.*?\)', '', title).strip()  # Remove parentheses
                title = re.sub(r'[^a-zA-Z0-9\s\-]', '', title).strip()  # Remove special chars
                return title[:100]  # Limit length
    
    return None

def extract_section(text: str, section_name: str) -> str:
    """Extract a complete section until next section starts"""
    # Use lookahead to find text until next section or end
    pattern = rf'(?:{section_name})[:\s]*(.*?)(?=\n\s*\n|\n\s*[A-Z][a-z]+\s*:|$)'
    match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else ""

def extract_location(text: str) -> Optional[str]:
    """Enhanced location extraction with multiple patterns"""
    patterns = [
        r'\*\*Location:\*\*\s*(\S+)', 
        r'location[:\s]*(\S+)(?:\n|$)',
        r'(?:location|work location|office location|job location)[:\s-]*(.*?)(?:\n|$)',
        r'(?:based in|located in|headquartered in)\s*(.*?)(?:\n|$)',
        r'(?:remote|hybrid|on-site|in-office)(?:\s*(?:work|position))?',
        r'\b(?:in|at)\s+([A-Z][a-zA-Z\s,]+?(?:,\s*[A-Z]{2})?(?:\s*\d{5})?)(?:\n|$)',
        r'(?:must be able to work in|must reside in)\s*(.*?)(?:\n|$)'
    ]
    
    for pattern in patterns:
        if match := re.search(pattern, text, re.IGNORECASE):
            loc = match.group(1).strip()
            if loc:
                return loc.capitalize() if loc.lower() in ['remote', 'hybrid'] else loc
    
    return None

def analyze_document_structure(raw_text: str) -> dict:
    """Identify structural patterns before extraction"""
    structure_metrics = {
        'has_columns': False,
        'has_markdown': False,
        'section_headers': []
    }
    
    # Detect multi-column layout
    line_lengths = [len(line) for line in raw_text.split('\n')]
    avg_line_length = sum(line_lengths) / len(line_lengths)
    if avg_line_length < 60:  # Likely multi-column
        structure_metrics['has_columns'] = True
        
    # Detect markdown-style patterns
    markdown_patterns = [
        r'^\s*[#]+\s',  # Headers
        r'^\s*[-*]\s',  # Bullets
        r'\[.*?\]\(.*?\)',  # Links
        r'^\s*\|\s*.+\s*\|\s*$'  # Tables
    ]
    if any(re.search(p, raw_text, re.MULTILINE) for p in markdown_patterns):
        structure_metrics['has_markdown'] = True
    
    # Extract section headers
    header_pattern = r'^(?P<header>[A-Z][A-Z0-9\s&]+[A-Z])\s*[\n:—-]'
    structure_metrics['section_headers'] = [
        m.group('header').strip() 
        for m in re.finditer(header_pattern, raw_text, re.MULTILINE)
    ]
    
    return structure_metrics

def reconstruct_columns(text: str) -> str:
    """Convert multi-column text to linear flow"""
    lines = text.split('\n')
    column_threshold = 60  # Characters per column
    reconstructed = []
    buffer = ""
    
    for line in lines:
        if len(line) < column_threshold:
            # Potential column break
            if buffer and len(buffer) + len(line) > column_threshold:
                reconstructed.append(buffer)
                buffer = line
            else:
                buffer += (" " + line) if buffer else line
        else:
            if buffer:
                reconstructed.append(buffer)
                buffer = ""
            reconstructed.append(line)
    
    if buffer:
        reconstructed.append(buffer)
        
    return '\n'.join(reconstructed)

def extract_markdown_sections(text: str) -> dict:
    """Parse markdown-style documents with field: value pairs"""
    sections = {}
    current_section = None
    
    # Handle both markdown and regular section headers
    header_pattern = r'^(?:#+\s*)?(?P<header>[A-Za-z\s]+?)[:\s]*$'
    
    for line in text.split('\n'):
        if header_match := re.match(header_pattern, line.strip(), re.IGNORECASE):
            current_section = header_match.group('header').strip()
            sections[current_section] = []
        elif current_section:
            clean_line = line.strip()
            if clean_line:
                sections[current_section].append(clean_line)
    
    # Convert lists to appropriate formats
    for section, content in sections.items():
        if len(content) == 1 and ':' in content[0]:
            # Likely field: value pair
            field, *values = content[0].split(':')
            sections[section] = {field.strip(): ':'.join(values).strip()}
        elif all(line.startswith('- ') or line.startswith('* ') for line in content):
            # Bullet list
            sections[section] = [line[2:].strip() for line in content]
    
    return sections

def preprocess_complex_document(raw_text: str) -> str:
    """Handle complex layouts before parsing"""
    structure = analyze_document_structure(raw_text)
    
    # Step 1: Column reconstruction
    if structure['has_columns']:
        processed_text = reconstruct_columns(raw_text)
    else:
        processed_text = raw_text
    
    # Step 2: Markdown handling
    if structure['has_markdown']:
        sections = extract_markdown_sections(processed_text)
        # Convert back to linear text but with clear structure
        processed_text = "\n\n".join(
            f"{header}:\n{content}" 
            if isinstance(content, list) 
            else f"{header}: {content}"
            for header, content in sections.items()
        )
    
    # Step 3: Normalize with structure preservation
    return normalize_jd_text(processed_text)

# ==============================
# Core Parsing Functions
# ==============================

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

def hybrid_parse(text: str) -> Dict:
    """Combine rule-based, AI, and dynamic field parsing"""
    # Standard parsing
    rule_based = rule_based_parse(text)
    openai = openai_parse(text) if CONFIG["enable_openai"] else {}
    agentic = agentic_parse(text) if CONFIG["enable_openai"] else {}
    
    # Dynamic field extraction
    dynamic_fields = extract_dynamic_fields(text)
    
    # Merge all sources with priority:
    # 1. Agentic parse (most accurate)
    # 2. Rule-based parse
    # 3. Dynamic fields
    merged = {**rule_based, **openai, **agentic, **dynamic_fields}
    
    # Clean empty values and convert to proper types
    cleaned = {}
    for k, v in merged.items():
        if v not in (None, "", [], {}):
            # Convert string lists if needed
            if isinstance(v, str) and k.endswith(('skills', 'qualifications', 'education')):
                if ',' in v:
                    v = [item.strip() for item in v.split(',')]
                elif ';' in v:
                    v = [item.strip() for item in v.split(';')]
            cleaned[k] = v
    
    return cleaned

def rule_based_parse(text: str) -> Dict:
    """Initial parsing with precise field extraction"""
    normalized = normalize_jd_text(text)
    
    # Extract sections first to prevent overlap
    responsibilities_section = extract_section(normalized, "key responsibilities|job duties|what you[']?ll do")
    qualifications_section = extract_section(normalized, "required qualifications|key skills|what you bring")
    preferred_section = extract_section(normalized, "preferred qualifications|nice to have")
    
    result = {
        "job_title": extract_precise_job_title(normalized),
        "location": extract_location(normalized),
        "job_summary": extract_clean_field(normalized, r'(?:job summary|role overview|position purpose|about the role)[:\s]*(.*?)(?:\n\n|\n\w|$)', 50),
        "responsibilities": extract_keywords(responsibilities_section, ""), 
        "required_qualifications": extract_keywords(qualifications_section, ""),
        "preferred_qualifications": extract_keywords(preferred_section, ""),
        "employment_type": extract_clean_field(normalized, r'employment\s*type[:\s]*(.*?)(?:\n|$)') or 
                         extract_clean_field(normalized, r'(full\s*time|part\s*time|contract|temporary|permanent)', 3),
        "required_experience": extract_clean_field(normalized, r'experience[:\s]*(.*?)(?:\n|$)') or
                     extract_clean_field(normalized, r'(\d+\+?\s*years?)\s+experience'),
        "education": extract_keywords(extract_section(normalized, "education requirements|degree"), ""),
        #"salary": extract_clean_field(normalized, r'salary[:\s]*(.*?)(?:\n|$)') or
                # extract_clean_field(normalized, r'\$(.*?)(?:\s+per\s+|\n|$)'),
        #"working_hours": extract_clean_field(normalized, r'working\s*hours[:\s]*(.*?)(?:\n|$)') or
                      # extract_clean_field(normalized, r'schedule[:\s]*(.*?)(?:\n|$)'),
        "company": extract_clean_field(normalized, r'company[:\s]*(.*?)(?:\n|$)')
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
        - company: "Tech Corp Inc." (just the name)

        ...For each field, provide a confidence score 0-1:
       
            "field": {{
                "value": "extracted_value",
                "confidence": 0.95,
                "source_text": "relevant excerpt" 
            }}

        Rules:
        1. Extract ONLY explicitly stated information
        2. Never include explanatory text in fields
        3. For lists, extract only the key bullet points
        4. Keep strings short and to the point
        5. If information is missing, set to null
        6. Never combine multiple fields
        7. Return the output in JSON format

        Job Description:
        {text[:8000]}"""
        
        response = client.chat.completions.create(
            model=CONFIG["model"],
            messages=[{
                "role": "system",
                "content": "You are a precise job description keyword extractor. Return only the most important information in a clean structured JSON format."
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

def agentic_parse(jd_text: str) -> Dict:
    """Optimized agentic parser with proper QC output handling"""
    if not CONFIG["enable_openai"]:
        return {}

    try:
        with timeout(CONFIG.get("timeout", 60)):
            # =============================================
            # 1. PROPERLY SEQUENCED AGENTS
            # =============================================
            agents = [
                # --- Title/Company Specialist (First) ---
                AssistantAgent(
                    name="Main_Info_Extractor",
                    system_message="""You are FIRST agent your task is to Extract ONLY:
                    ```json
                    {
                        "job_title": "(Official role title, short and clean)",
                        "company": "(Company name)",
                        "employment_type": "(Full-time | Part-time | Contract | Temporary)",
                        "location": "(City, State or Remote/Hybrid/On-site)"
                    }
                    ```
                    RULES:
                    1.Use exact matches from text; do not infer.
                    2. Respond ONLY with this JSON structure
                    2. Pass to Location_Hours_Specialist next""",
                    llm_config={"config_list": [{"model": CONFIG["model"]}]},
                    max_consecutive_auto_reply=1
                ),
                
                # --- Core Content Specialist (Third) ---
                AssistantAgent(
                    name="Core_Content_Specialist",
                    system_message="""You are the second agent.Extract only fileds like job_summary`, `essential_functions`, `responsibilities`
                    ```json
                    {
                        "job_summary": "(just 2 lines of overview)",
                        "essential_functions": ["action-driven bullet 1", "bullet 2"],
                        "responsibilities": ["primary duty 1", "primary duty 2"]
                    }
                    ```
                    RULES:
                    1. Keep functions under 10 words each
                    3. Focus on unique content; avoid generic filler.""",
                    llm_config={"config_list": [{"model": CONFIG["model"]}]},
                    max_consecutive_auto_reply=1
                ),

                # --- Qualifications Specialist (Fourth) ---
                AssistantAgent(
                    name="Requirements_Extractor",
                    system_message="""You are Third agent. Extract ONLY:
                    ```json
                    {
                        "required_skills": ["Python", "AWS", "React"],
                        "education": ["Bachelor’s in Computer Science"],
                        "required_experience": "3+ years of frontend development"
                    }
                    ```
                    RULES:
                    1. Wait for Core_Content_Specialist first
                    2. Be specific about requirements
                    3. Pass to Compensation_Specialist next""",
                    llm_config={"config_list": [{"model": CONFIG["model"]}]},
                    max_consecutive_auto_reply=1
                ),

                # --- Compensation Specialist (Fifth) ---
                AssistantAgent(
                    name="Compensation_Benefits_Extractor",
                    system_message="""You are the fourth agent. Extract ONLY fields like :
                    ```json
                    {
                        "salary": "salary range or information",
                        "benefits": ["list", "of", "benefits"],
                        "bonuses": "bonus information if specified"
                    }
                    ```
                    RULES:
                    1. Wait for Qualifications_Specialist first
                    2. Extract ONLY numerical compensation data
                    3. Pass to Duties_Specialist next""",
                    llm_config={"config_list": [{"model": CONFIG["model"]}]},
                    max_consecutive_auto_reply=1
                ),

                # --- Quality Control (Last) ---
                ConversableAgent(
                    name="*Context_Validator_Agent",
                    system_message=f"""You are the final agent. Compile all previous data into:
                    1. COMPILE all extracted data
                    2. VALIDATE against FULL_SCHEMA:
                    {json.dumps(FULL_SCHEMA["required"], indent=4)}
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
                max_round=len(agents)*2 + 5,  # Allow for more retries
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
                    x.get("content", "").find('"status": "COMPLETE"') != -1
                ),
                human_input_mode="NEVER",
                max_consecutive_auto_reply=len(agents) + 2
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
            1. Title_Company_Specialist → 
            2. Location_Hours_Specialist → 
            3. Core_Content_Specialist → 
            4. Qualifications_Specialist → 
            5. Compensation_Specialist → 
            6. Duties_Specialist → 
            7. Context_Specialist → 
            8. Quality_Control

            JOB DESCRIPTION:
            {jd_text[:8000]}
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
                            # Extract the JSON portion
                            json_str = content.split("```json")[1].split("```")[0].strip() if "```json" in content else content.split("```")[1].split("```")[0].strip()
                            qc_output = json.loads(json_str)
                            break
                        except (json.JSONDecodeError, IndexError):
                            continue

            if qc_output and 'final_result' in qc_output:
                return qc_output['final_result']
            return {}

    except TimeoutError:
        print("Agentic parsing timed out")
        return {}
    except Exception as e:
        print(f"Agentic parsing error: {str(e)}")
        return {}
    
def autogen_validate(data: Dict, original_text: str) -> Dict:
    """Validates the parsed data against original text"""
    if not CONFIG["enable_openai"]:
        return data 
    
    original_text = normalize_jd_text(original_text[:3000])
    original_text = re.sub(r'\.[^\.]*$', '.', original_text)

    try:
        validator = AssistantAgent(
            name="Validator",
            llm_config={
                "config_list": [{"model": CONFIG["model"]}],
                "temperature": 0
            },
            system_message=f"""
            VALIDATION PROTOCOL:
            1. You are validating this EXTRACTED DATA against ORIGINAL TEXT
            2. ORIGINAL TEXT: {original_text[:3000]}
            3. Return ONLY this format:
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
                "validation_notes": ["list", "of", "issues", "fixed"]
            }}
            ```
            """
        )

        user_proxy = UserProxyAgent(
            "Validation_Proxy",
            human_input_mode="NEVER",
            max_consecutive_auto_reply=1,
            is_termination_msg=lambda x: x.get("content", "").find('validated_data') != -1,
            code_execution_config=False
        )

        user_proxy.initiate_chat(
            validator,
            message=f"""
            Please validate this extracted data:
            {json.dumps(data, indent=2)}
            """
        )

        # Extract validation result
        last_msg = validator.last_message().get("content", "")
        if "```json" in last_msg:
            validation_result = json.loads(last_msg.split("```json")[1].split("```")[0].strip())
            if "validated_data" in validation_result:
                # Merge validated fields
                for field in validation_result["validated_data"]:
                    if validation_result["validated_data"][field].get("value"):
                        data[field] = validation_result["validated_data"][field]["value"]
                
                # Add validation metadata
                #data["validation_metadata"] = {
                    #"notes": validation_result.get("validation_notes", []),
                   # "confidence_scores": {
                        #field: details.get("confidence", 0.0)
                       # for field, details in validation_result["validated_data"].items()
                    #}
                #}
        return data

    except Exception as e:
        print(f"Validation error: {str(e)}")
        return data    

# ========================
# PyDantic Classes
# ========================
        
class JDDocument(BaseModel):
    """Flexible job description model with core validation"""
    job_title: str = Field(..., min_length=2)
    company: str = Field(..., min_length=2)
    employment_type: str
    location: str
    job_summary: str
    responsibilities: List[str] = Field(..., min_items=3)
    required_skills: List[str] 
    required_experience: str
    salary: Optional[str] = None
    education: Optional[List[str]] = None
    
    # Pydantic v2 config to allow extra fields
    model_config = ConfigDict(extra="allow")
    
    # Custom validators
    @field_validator('employment_type')
    def validate_employment_type(cls, v):
        valid_types = {'Full-time', 'Part-time', 'Contract', 'Temporary'}
        if v not in valid_types:
            raise ValueError(f"Employment type must be one of {valid_types}")
        return v
    
    @field_validator('required_skills')
    def validate_skills(cls, v):
        if len(v) < 3:
            raise ValueError("At least 3 skills required")
        # Remove duplicates while preserving order
        seen = set()
        return [x for x in v if not (x in seen or seen.add(x))]

class SaveJDRequest(BaseModel):
    """Wrapper for JD save request with dynamic data support"""
    parsed_data: Dict  # Now accepts any dict that can be converted to JDDocument
    user_modified: bool
    changes: Optional[Dict] = None
    
    @field_validator('parsed_data')
    def validate_parsed_data(cls, v):
        """Convert and validate the dynamic input against JDDocument"""
        try:
            return JDDocument(**v).model_dump()
        except ValidationError as e:
            raise ValueError(f"Invalid job description data: {e.errors()}")
       
# ========================
# API Endpoints
# ========================

@app.post("/parse_jd")
async def parse_jd(
    text: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    enable_openai_parse: bool = Form(True),
    enable_agentic_parse: bool = Form(True),
    enable_validation: bool = Form(True),
    include_debug: bool = Form(False)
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
            tables_data = {}
            input_type = "text"

        # Use hybrid parse as the primary parsing method
        merged_result = hybrid_parse(jd_text)
        
        # Get individual parse results for debug info if needed
        rule_based = {}
        openai_result = {}
        agentic_result = {}
        if include_debug:
            rule_based = rule_based_parse(jd_text)
            if CONFIG["enable_openai"] and enable_openai_parse:
                openai_result = openai_parse(jd_text)
            if CONFIG["enable_openai"] and enable_agentic_parse:
                agentic_result = agentic_parse(jd_text)
                

        # Validation if enabled
        validation_metadata = {}
        if enable_validation and CONFIG["enable_openai"]:
            validated_result = autogen_validate(merged_result, jd_text)
            if validated_result.get("validation_metadata"):
                validation_metadata = validated_result["validation_metadata"]
                merged_result = {**merged_result, **validated_result}

        # Prepare response
        response = {
            "success": True,
            "data": {k: v for k, v in merged_result.items() if v is not None},
            "input_type": input_type,
            #"parse_methods_used": {
               # "hybrid": True,
                #"openai": enable_openai_parse and CONFIG["enable_openai"],
                #"agentic": enable_agentic_parse and CONFIG["enable_openai"],
                #"validation": enable_validation and CONFIG["enable_openai"]
            #},
            "status": "complete",
            "message": "Parsing completed successfully"
        }

        # Add debug info if requested
        if include_debug:
            response["debug"] = {
                "parse_sources": merged_result.get("_parse_sources", {}),
                "validation": validation_metadata,
                "config": CONFIG
            }

        return JSONResponse(response)

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, detail=f"Processing failed: {str(e)}")

@app.post("/save_jd")
async def save_jd_to_db(request: SaveJDRequest):
    try:
        # The request.parsed_data is already validated by SaveJDRequest
        jd_doc = request.parsed_data
        
        # Add metadata
        jd_doc.update({
            "parsed_at": datetime.datetime.now(),
            "source": "file" if request.user_modified else "text",
            "changes": request.changes or {}
        })
        
        # Print the document before insertion for debugging
        print("Attempting to save document:", jd_doc)
        
        # Insert into MongoDB (will store all fields including extras)
        result = jd_collection.insert_one(jd_doc)
        
        # Verify insertion
        if not result.inserted_id:
            raise HTTPException(500, "Insertion failed - no ID returned")
            
        # Verify the document exists in DB
        saved_doc = jd_collection.find_one({"_id": result.inserted_id})
        if not saved_doc:
            raise HTTPException(500, "Document not found after insertion")
        
        return JSONResponse({
            "success": True,
            "saved_id": str(result.inserted_id),
            "stored_fields": list(jd_doc.keys())
        })
        
    except ValidationError as e:
        print("Validation error:", e.errors())
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Validation error",
                "errors": e.errors(),
                "required_fields": list(JDDocument.model_fields.keys())
            }
        )
    except Exception as e:
        print("Database error:", str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Database error: {str(e)}"
        )
    
app.mount("/", StaticFiles(directory=".", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)