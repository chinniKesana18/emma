# import os
# import re
# import json
# from typing import List, Dict
# from fastapi import FastAPI, UploadFile, HTTPException
# from fastapi.middleware.cors import CORSMiddleware
# from fastapi.responses import JSONResponse
# from pymongo import MongoClient
# from datetime import datetime
# import numpy as np
# from concurrent.futures import ThreadPoolExecutor
# from autogen import AssistantAgent, UserProxyAgent, GroupChat, GroupChatManager
# from dotenv import load_dotenv
# from config import Config
# import logging
# from jd import hybrid_parse as parse_jd
# from resume import hybrid_parse as parse_resume
# from utils import extract_text_from_file

# # Load environment variables
# load_dotenv()

# # Initialize FastAPI
# app = FastAPI(title="Candidate Ranking API", docs_url="/docs")

# logging.basicConfig(level=logging.INFO)
# logger = logging.getLogger(__name__)

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["*"],
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# with open("matching_config.json") as f:
#     MATCHING_CONFIG = json.load(f)

# def get_llm_config():
#     """Returns properly formatted LLM config for AutoGen"""
#     return {
#         "config_list": [
#             {
#                 "model": Config.MODEL_NAME,
#                 "api_key": Config.OPENAI_API_KEY,
#                 "base_url": None  # Explicitly set to None if not using OpenAI
#             }
#         ],
#         "timeout": Config.TIMEOUT,
#         "temperature": Config.TEMPERATURE,  # Moved to top level
#         "max_tokens": Config.MAX_TOKENS,
#         "cache_seed": 42  # For reproducibility
#     }

# # Initialize MongoDB
# MONGO_URI = os.getenv("MONGO_URI")
# mongo_client = MongoClient(MONGO_URI)
# db = mongo_client["ATS"]
# matches_collection = db["matches"]

# def extract_json(text: str) -> dict:
#     """Extract JSON object from text with multiple fallbacks"""
#     patterns = [
#         r'```json\n({.*?})\n```',  # Code block format
#         r'```\n({.*?})\n```',      # Alternative code block
#         r'({.*})'                   # General JSON pattern
#     ]
    
#     for pattern in patterns:
#         try:
#             match = re.search(pattern, text, re.DOTALL)
#             if match:
#                 return json.loads(match.group(1))
#         except:
#             continue
            
#     raise ValueError(f"No valid JSON found in text: {text[:200]}...")

# skill_format = {
#                 "score": 0-30,
#                 "matches": {
#                     "exact": ["skill1", "skill2"],
#                     "related": ["skill3", "skill4"],
#                     "missing": ["required_skill1"],
#                     "proficiency": {"skill1": "Advanced"},
#                     "recency": {"skill1": "Current"},
#                     "frequency": {"skill1": "High"}
#                 },
#                 "reasoning": "Brief explanation"
#             }

# experience_format = {
#                 "score": 0-20,
#                 "breakdown": {
#                     "years": {
#                         "required": "X",
#                         "actual": "Y",
#                         "score": "Z"
#                     },
#                     "title": {
#                         "similarity": 0-1,
#                         "score": "X"
#                     },
#                     "industry": {
#                         "match": "true/false",
#                         "score": "X"
#                     },
#                     "gap": {
#                         "months": "X",
#                         "penalty": "-Y"
#                     }
#                 },
#                 "reasoning": "Brief explanation"
#             }

# education_format = {
#                 "score": 0-10,
#                 "breakdown": {
#                     "degree": {
#                         "match": "required/higher/lower",
#                         "score": "X"
#                     },
#                     "specialization": {
#                         "match": "exact/related/unrelated",
#                         "score": "X"
#                     },
#                     "institution": {
#                         "tier": "1/2/other",
#                         "score":"X"
#                     },
#                     "gpa": {
#                         "score": 0/1
#                     }
#                 },
#                 "reasoning": "Brief explanation"
#             }

# certification_format = {
#                 "score": 0-10,
#                 "breakdown": {
#                     "certifications": {
#                         "required": ["cert1", "cert2"],
#                         "bonus": ["cert3"],
#                         "expired": ["old_cert"],
#                         "missing": ["req_cert"]
#                     },
#                     "tools": {
#                         "required": ["tool1"],
#                         "bonus": ["tool2"]
#                     },
#                     "points": {
#                         "required_certs": "X",
#                         "bonus_certs": "Y",
#                         "tools": "Z",
#                         "expired_penalty": "-W"
#                     }
#                 },
#                 "reasoning": "Brief explanation"
#             }

# location_format = {
#                 "score": 0-10,
#                 "breakdown": {
#                     "location": {
#                         "match": "same_city/same_country/international",
#                         "score": "X"
#                     },
#                     "relocation": {
#                         "willing": "true/false",
#                         "score": "X"
#                     },
#                     "remote": {
#                         "match": "true/false",
#                         "score": "X"
#                     }
#                 },
#                 "reasoning": "Brief explanation"
#             }

# availability_format = {
#                 "score": 0-5,
#                 "breakdown": {
#                     "notice_period": {
#                         "value": "immediate/2weeks/etc",
#                         "score": "X"
#                     }
#                 },
#                 "reasoning": "Brief explanation"
#             }

# cultural_format = {
#                 "score": 0-10,
#                 "breakdown": {
#                     "values": {
#                         "alignment": "strong/moderate/weak",
#                         "score": "X"
#                     },
#                     "work_style": {
#                         "match": "match/partial/mismatch",
#                         "score": "X"
#                     },
#                     "communication": {
#                         "strength": "strong/adequate/weak",
#                         "score": "X"
#                     },
#                     "red_flags": {
#                         "count": "X",
#                         "penalty": "-Y"
#                     }
#                 },
#                 "reasoning": "Brief explanation"
#             }

# PARAMETER_KEY_MAP = {
#     "skill_evaluator": "skill_matching",
#     "experience_evaluator": "experience_matching",
#     "education_evaluator": "education_matching",
#     "certification_evaluator": "certification_matching",
#     "location_evaluator": "location_preference",
#     "availability_evaluator": "availability",
#     "cultural_fit_evaluator": "cultural_fit"
# }

# # Agent Definitions
# def create_scoring_agents() -> Dict[str, AssistantAgent]:
#     """Create all scoring agents with precise evaluation prompts"""
#     return {
#         "skill_evaluator": AssistantAgent(
#             name="Skill_Evaluator",
#             system_message=f"""Analyze skills match between JD and resume. Use these rules:
#             - Exact match with required skill: 3 points
#             - Related/similar skill: 2 points
#             - Proficiency: Advanced(3), Intermediate(2), Beginner(1)
#             - Recency: Current(3), Recent(2), Past(1)
#             - Frequency: High(3), Medium(2), Low(1)

#             *** DO NOT MAKE IT LENGTHY KEEP IT CONCISE ***

#             Response Format:
#             - Strictly return in this format: {skill_format}.
#             - Use double quotes (") instead of single quotes.
#             - Do not add explanations, extra syntax, or formatting like backticks (```).
#             """,
#             llm_config=get_llm_config()
#         ),
        
#         "experience_evaluator": AssistantAgent(
#             name="Experience_Evaluator",
#             system_message=f"""Evaluate experience match using:
#             - Years experience: 1 point per year (max 10)
#             - Title similarity: High(5), Medium(3), Low(1)
#             - Industry match: 3 points
#             - Employment gap: -0.5 per month (max -5)

#             *** DO NOT MAKE IT LENGTHY KEEP IT CONCISE ***

#             Response Format:
#             - Strictly return in this format: {experience_format}.
#             - Use double quotes (") instead of single quotes.
#             - Do not add explanations, extra syntax, or formatting like backticks (```).
#             """,
#             llm_config=get_llm_config()
#         ),
        
#         "education_evaluator": AssistantAgent(
#             name="Education_Evaluator",
#             system_message=f"""Evaluate education match using:
#             - Degree: Required(4), Higher(5), Lower(2)
#             - Specialization: Exact(3), Related(2), Unrelated(0)
#             - Institution: Tier1(2), Tier2(1), Other(0)
#             - GPA: 1 point if ≥3.0

#             *** DO NOT MAKE IT LENGTHY KEEP IT CONCISE ***

#             Response Format:
#             - Strictly return in this format: {education_format}.
#             - Use double quotes (") instead of single quotes.
#             - Do not add explanations, extra syntax, or formatting like backticks (```).
#             """,
#             llm_config=get_llm_config()
#         ),
        
#         "certification_evaluator": AssistantAgent(
#             name="Certification_Evaluator",
#             system_message=f"""Evaluate certifications match using:
#             - Required certs: 3 points each (max 6)
#             - Bonus certs: 1 point each (max 2)
#             - Tools: Required(1), Bonus(0.5) (max 2)
#             - Expired certs: -1 each (max -2)

#             *** DO NOT MAKE IT LENGTHY KEEP IT CONCISE ***

#             Response Format:
#             - Strictly return in this format: {certification_format}.
#             - Use double quotes (") instead of single quotes.
#             - Do not add explanations, extra syntax, or formatting like backticks (```).
#             """,
#             llm_config=get_llm_config()
#         ),
        
#         "location_evaluator": AssistantAgent(
#             name="Location_Evaluator",
#             system_message=f"""Evaluate location preference using:
#             - Location match: Same city(5), Same country(3), International(0)
#             - Relocation: Willing(3), Unwilling(0)
#             - Remote: Match(2), Mismatch(-1)
            
#             *** DO NOT MAKE IT LENGTHY KEEP IT CONCISE ***

#             Response Format:
#             - Strictly return in this format: {location_format}.
#             - Use double quotes (") instead of single quotes.
#             - Do not add explanations, extra syntax, or formatting like backticks (```).
#             """,
#             llm_config=get_llm_config()
#         ),
        
#         "availability_evaluator": AssistantAgent(
#             name="Availability_Evaluator",
#             system_message=f"""Evaluate availability using:
#             - Notice period: Immediate(5), 2 weeks(4), 1 month(3), 2 months(1), 3+ months(0)

#             *** DO NOT MAKE IT LENGTHY KEEP IT CONCISE ***

#             Response Format:
#             - Strictly return in this format: {availability_format}.
#             - Use double quotes (") instead of single quotes.
#             - Do not add explanations, extra syntax, or formatting like backticks (```).
#             """,
#             llm_config=get_llm_config()
#         ),
        
#         "cultural_fit_evaluator": AssistantAgent(
#             name="Cultural_Fit_Evaluator",
#             system_message=f"""Evaluate cultural fit using:
#             - Values alignment: Strong(4), Moderate(2), Weak(0)
#             - Work style: Match(3), Partial(1), Mismatch(-1)
#             - Communication: Strong(2), Adequate(1), Weak(0)
#             - Red flags: -2 each (max -4)

#             *** DO NOT MAKE IT LENGTHY KEEP IT CONCISE ***

#             Response Format:
#             - Strictly return in this format: {cultural_format}.
#             - Use double quotes (") instead of single quotes.
#             - Do not add explanations, extra syntax, or formatting like backticks (```).
#             """,
#             llm_config=get_llm_config()
#         )
#     }

# def create_orchestrator() -> AssistantAgent:
#     """Create the ranking orchestrator agent with corrected config"""
#     return AssistantAgent(
#         name="Ranking_Orchestrator",
#         system_message="""You are the Ranking Controller. Your tasks:
# 1. Process evaluation scores from all agents
# 2. Apply these weights: 
#    - Skills(30%), Experience(25%), Education(15%), 
#    - Certifications(10%), Location(10%), 
#    - Availability(5%), Cultural Fit(5%)
# 3. Generate concise final rankings

# Respond with this JSON format:
# ```json
# {
#     "rankings": [{
#         "candidate_id": "ID",
#         "composite_score": 0-100,
#         "parameter_scores": {
#             "skills": 0-30,
#             "experience": 0-20, 
#             "education": 0-10,
#             "certifications": 0-10,
#             "location": 0-10,
#             "availability": 0-5,
#             "cultural_fit": 0-10
#         },
#         "key_strengths": ["max 3 items"],
#         "key_considerations": ["max 3 items"],
#         "fit_summary": "1-2 sentence explanation"
#     }],
#     "summary": {
#         "top_candidate": "ID",
#         "score_range": [min, max],
#         "strong_candidates": ["ID1", "ID2"],
#         "marginal_candidates": ["ID3"]
#     }
# }
# ```""",
#         llm_config=get_llm_config(),
#         human_input_mode="NEVER"
#     )

# def score_candidate(jd: Dict, resume: Dict, agents: Dict, MATCHING_CONFIG: Dict) -> Dict:
#     """Score a single candidate using all evaluators"""
#     user_proxy = UserProxyAgent("scoring_proxy", human_input_mode="NEVER")
#     scores = {}
#     breakdown = {}

#     for param_name, agent in agents.items():
#         agent.reset()
#         try:
#             param_key = PARAMETER_KEY_MAP[param_name]
#             rules = MATCHING_CONFIG["parameters"].get(param_key, {})

#             input_data = {
#                 "job_description": jd,
#                 "resume": resume,
#                 "rules": rules
#             }

#             user_proxy.initiate_chat(
#                 agent,
#                 message=json.dumps(input_data),
#                 clear_history=True
#             )

#             result = extract_json(agent.last_message()["content"])
#             scores[param_name] = result.get("score", 0)
#             breakdown[param_name] = result

#         except Exception as e:
#             logger.error(f"Error scoring {param_name} for candidate {resume.get('id', 'unknown')}: {str(e)}")
#             scores[param_name] = 0
#             breakdown[param_name] = {"error": str(e)}

#     return {
#         "scores": scores,
#         "breakdown": breakdown
#     }

# def rank_candidates(jd: Dict, resumes: List[Dict], agents: Dict, MATCHING_CONFIG: Dict) -> List[Dict]:
#     """Evaluate and rank all candidates for a given job description"""
#     candidate_results = []

#     for resume in resumes:
#         candidate_id = resume.get("id")
#         logger.info(f"Scoring candidate {candidate_id}")

#         try:
#             result = score_candidate(jd, resume, agents, MATCHING_CONFIG)
#             weighted_score = calculate_weighted_score(result["scores"], MATCHING_CONFIG)

#             candidate_results.append({
#                 "candidate_id": candidate_id,
#                 "scores": result["scores"],
#                 "composite_score": weighted_score,
#                 "parameter_scores": result["scores"],
#                 "score_breakdown": result["breakdown"],
#                 "resume": resume
#             })

#         except Exception as e:
#             logger.error(f"Unexpected error scoring candidate {candidate_id}: {str(e)}")

#     ranked = sorted(candidate_results, key=lambda x: x["composite_score"], reverse=True)
#     return ranked

# def calculate_weighted_score(scores: Dict, MATCHING_CONFIG: Dict) -> float:
#     """Calculate weighted composite score"""
#     weight_mapping = PARAMETER_KEY_MAP
#     return sum(
#         scores.get(agent, 0) * MATCHING_CONFIG["weights"].get(weight_key, 0)
#         for agent, weight_key in weight_mapping.items()
#     )

# def save_match_results(jd_id: str, rankings: list, matches_collection) -> str:
#     """Save matching results to MongoDB"""
#     from datetime import datetime
#     import numpy as np

#     result = matches_collection.insert_one({
#         "jd_id": jd_id,
#         "rankings": rankings,
#         "created_at": datetime.now(),
#         "stats": {
#             "top_score": rankings[0]["composite_score"] if rankings else 0,
#             "average_score": np.mean([r["composite_score"] for r in rankings]) if rankings else 0,
#             "candidate_count": len(rankings)
#         }
#     })
#     return str(result.inserted_id)

# def run_matching_group_chat(jd: Dict, top_candidates: List[Dict]) -> Dict:
#     """
#     Conduct multi-agent debate for candidates with close scores to determine final ranking.
    
#     Args:
#         jd: Parsed job description data
#         top_candidates: List of top candidates (typically 3-5) with close scores
        
#     Returns:
#         Final ranking decision with justification from the agent debate
#     """
#     try:
#         logger.info(f"Initiating group chat debate for {len(top_candidates)} candidates")
        
#         # 1. Initialize all required agents
#         agents = create_scoring_agents()  # From the clean architecture
#         orchestrator = create_orchestrator()
        
#         # 2. Create group chat with all evaluators + orchestrator
#         group_chat = GroupChat(
#             agents=list(agents.values()) + [orchestrator],
#             messages=[],
#             max_round=len(agents) * 2 + 2,  # Enough rounds for each agent to speak twice
#             speaker_selection_method="auto",
#             allow_repeat_speaker=True
#         )
        
#         manager = GroupChatManager(
#             groupchat=group_chat,
#             llm_config={"config_list": [{"model": "gpt-4"}]}
#         )
        
#         # 3. Prepare debate prompt
#         debate_prompt = f"""
#         Debate the rankings for these candidates who have very close scores.
#         Focus on these aspects:
#         1. Must-have requirements from the JD: {jd.get('critical_requirements', [])}
#         2. Overall fit for the role
#         3. Potential for growth and adaptability
        
#         Candidates:
#         {json.dumps(top_candidates, indent=2)}
        
#         Job Requirements:
#         - Title: {jd.get('job_title', 'N/A')}
#         - Key Skills: {', '.join(jd.get('required_skills', []))}
#         - Experience: {jd.get('required_experience', 'N/A')}
        
#         Each specialist should analyze their area of expertise and debate the rankings.
#         The orchestrator will make the final decision.
#         """
        
#         # 4. Initiate chat
#         user_proxy = UserProxyAgent(
#             "admin",
#             human_input_mode="NEVER",
#             max_consecutive_auto_reply=0
#         )
        
#         user_proxy.initiate_chat(
#             manager,
#             message=debate_prompt,
#             clear_history=True
#         )
        
#         # 5. Extract and return final decision
#         final_output = extract_json(orchestrator.last_message()["content"])
        
#         if not final_output:
#             logger.warning("Group chat didn't produce valid output, returning original rankings")
#             return {
#                 "rankings": top_candidates,
#                 "summary": {
#                     "resolution": "No consensus reached",
#                     "top_candidate": top_candidates[0]["candidate_id"],
#                     "score_difference": (
#                         top_candidates[0]["composite_score"] - 
#                         top_candidates[1]["composite_score"]
#                     )
#                 }
#             }
        
#         logger.info("Group chat debate completed successfully")
#         return final_output

#     except Exception as e:
#         logger.error(f"Group chat debate failed: {str(e)}", exc_info=True)
#         return {
#             "rankings": top_candidates,
#             "summary": {
#                 "resolution": "Debate failed - using original scores",
#                 "error": str(e)
#             }
#         }

# def trim_content(content: str, max_words: int = 500) -> str:
#     """Trim content to specified word count"""
#     words = content.split()
#     if len(words) > max_words:
#         return ' '.join(words[:max_words]) + '... [trimmed]'
#     return content    

# # API Endpoints
# @app.post("/match")
# async def match_candidates(
#     jd_file: UploadFile,
#     resume_files: List[UploadFile]
# ):
#     """
#     Match candidates against a job description using AI evaluation.
    
#     Args:
#         jd_file: Uploaded job description file (PDF/DOCX/TXT)
#         resume_files: List of uploaded resume files
        
#     Returns:
#         JSON response with matching results including:
#         - rankings: Ordered list of candidates with scores
#         - match_id: Unique identifier for this matching session
#         - analysis_summary: Key insights from the matching
#     """
#     try:
#         logger.info("Starting candidate matching process")
        
#         # Step 1: Extract text from uploaded files
#         logger.info("Extracting text from files")
#         jd_text = extract_text_from_file(jd_file)
#         resume_texts = [extract_text_from_file(f) for f in resume_files]
        
#         if not jd_text:
#             raise HTTPException(400, "Job description text extraction failed")
#         if not any(resume_texts):
#             raise HTTPException(400, "Resume text extraction failed for all files")

#         # Step 2: Parse documents
#         logger.info("Parsing job description and resumes")
#         jd = parse_jd(jd_text)
#         if not jd:
#             raise HTTPException(400, "Failed to parse job description")
        
#         # Process resumes in parallel
#         with ThreadPoolExecutor(max_workers=min(4, len(resume_texts))) as executor:
#             resumes = list(executor.map(parse_resume, resume_texts))
        
#         valid_resumes = [r for r in resumes if r]
#         if not valid_resumes:
#             raise HTTPException(400, "Failed to parse any resumes")

#         # Step 3: Score candidates
#         logger.info(f"Scoring {len(valid_resumes)} candidates")
#         ranking_results = rank_candidates(jd, valid_resumes)
        
#         # Step 4: Handle close scores with debate
#         rankings = ranking_results.get("rankings", [])
#         if len(rankings) > 1:
#             score_diff = rankings[0]["composite_score"] - rankings[1]["composite_score"]
#             if score_diff < MATCHING_CONFIG.get("close_score_threshold", 5):
#                 logger.info("Close scores detected, initiating group debate")
#                 top_candidates = rankings[:MATCHING_CONFIG.get("debate_candidate_count", 3)]
#                 final_results = run_matching_group_chat(jd, top_candidates)
#                 ranking_results.update(final_results)

#         # Step 5: Save results
#         logger.info("Saving matching results")
#         match_id = save_match_results(
#             job_id=jd.get("id", str(hash(json.dumps(jd)))),
#             candidates=ranking_results["rankings"]
#         )
        
#         # Prepare response
#         response_data = {
#             "success": True,
#             "match_id": match_id,
#             "analysis_summary": ranking_results.get("summary", {}),
#             "rankings": ranking_results.get("rankings", []),
#             "metrics": {
#                 "candidates_processed": len(valid_resumes),
#                 "processing_time": "N/A",  # Would be calculated in real implementation
#                 "score_range": (
#                     rankings[-1]["composite_score"] if rankings else 0,
#                     rankings[0]["composite_score"] if rankings else 0
#                 )
#             }
#         }

#         logger.info("Matching process completed successfully")
#         return JSONResponse(
#             content=response_data,
#             status_code=200
#         )

#     except HTTPException as he:
#         logger.error(f"HTTP error during matching: {he.detail}")
#         raise
#     except Exception as e:
#         logger.error(f"Unexpected error during matching: {str(e)}", exc_info=True)
#         raise HTTPException(
#             status_code=500,
#             detail={
#                 "error": "Candidate matching failed",
#                 "message": str(e),
#                 "resolution": "Please check the input files and try again"
#             }
#         )

# @app.get("/match_results/{match_id}")
# async def get_match_results(match_id: str):
#     try:
#         result = matches_collection.find_one({"_id": match_id})
#         if not result:
#             raise HTTPException(404, "Match results not found")
        
#         return JSONResponse({
#             "success": True,
#             "data": {
#                 "match_id": str(result["_id"]),
#                 "jd_id": result["jd_id"],
#                 "created_at": result["created_at"],
#                 "rankings": result["rankings"],
#                 "stats": result["stats"]
#             }
#         })
#     except Exception as e:
#         raise HTTPException(500, detail=str(e))

# if __name__ == "__main__":
#     import uvicorn
#     uvicorn.run(app, host="0.0.0.0", port=8000)

import os
import json
import logging
import numpy as np
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
import datetime
from config import Config
from db_interface import get_latest_jd, get_all_resumes
from evaluator import score_candidate
from bson import ObjectId
from fastapi import APIRouter

# Load environment variables
load_dotenv()
os.environ["AUTOGEN_USE_DOCKER"] = "False"

router = APIRouter()

# Initialize FastAPI
app = FastAPI(title="ATS")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load matching config
with open("matching_config.json") as f:
    MATCHING_CONFIG = json.load(f)

# Initialize MongoDB collections
mongo_client = Config.get_mongo_client()
match_collection = mongo_client["ATS"]["matches"]

def sanitize_mongo_document(doc: dict) -> dict:
    """Recursively convert ObjectId and datetime to str in nested structures"""
    if not doc:
        return {}
        
    sanitized = {}
    for key, value in doc.items():
        if isinstance(value, ObjectId):
            sanitized[key] = str(value)
        elif isinstance(value, datetime):
            sanitized[key] = value.isoformat()
        elif isinstance(value, dict):
            sanitized[key] = sanitize_mongo_document(value)
        elif isinstance(value, list):
            sanitized[key] = [
                sanitize_mongo_document(i) if isinstance(i, dict) 
                else str(i) if isinstance(i, (ObjectId, datetime)) 
                else i 
                for i in value
            ]
        else:
            sanitized[key] = value
    return sanitized

def rank_and_save():
    jd = get_latest_jd()
    resumes = get_all_resumes()

    jd_id = str(jd.get("_id"))
    print(f"Evaluating JD: {jd_id} against {len(resumes)} resumes...")

    all_rankings = []
    for resume in resumes:
        candidate_id = str(resume.get("_id"))
        result = score_candidate(jd, resume, MATCHING_CONFIG, candidate_id)
        all_rankings.append({
            "candidate_id": candidate_id,
            "resume": resume,
            "scores": result.get("scores", {}),
            "breakdown": result.get("breakdown", {}),
            "composite_score": result.get("composite_score", 0),
            "status": result.get("status")
        })

    # Sort candidates by composite score descending
    ranked = sorted(all_rankings, key=lambda x: x["composite_score"], reverse=True)

    # Save to MongoDB
    match_doc = {
        "jd_id": jd_id,
        "created_at": datetime.datetime.now(),
        "rankings": ranked,
        "stats": {
            "top_score": ranked[0]["composite_score"] if ranked else 0,
            "average_score": float(np.mean([r["composite_score"] for r in ranked])) if ranked else 0,
            "candidate_count": len(ranked)
        }
    }

    inserted = match_collection.insert_one(match_doc)
    print(f"✅ Ranking saved with match_id: {inserted.inserted_id}")
    return str(inserted.inserted_id)

@router.post("/rank", tags=["Ranking"])
def rank_candidates():
    jd = get_latest_jd()
    resumes = get_all_resumes()

    if not jd:
        return {"error": "No parsed job description found."}
    if not resumes:
        return {"error": "No parsed resumes found."}

    jd_id = str(jd.get("_id"))
    rankings = []
    for resume in resumes:
        candidate_id = str(resume.get("_id"))
        result = score_candidate(jd, resume, MATCHING_CONFIG, candidate_id)

        rankings.append({
            "candidate_id": candidate_id,
            "resume": resume,
            "scores": result.get("scores", {}),
            "breakdown": result.get("breakdown", {}),
            "composite_score": result.get("composite_score", 0),
            "status": result.get("status", "ERROR")
        })

    # Sort by composite score
    ranked = sorted(rankings, key=lambda x: x["composite_score"], reverse=True)

    # Save to DB
    match_doc = {
        "jd_id": jd_id,
        "created_at": datetime.datetime.now(),
        "rankings": ranked,
        "stats": {
            "top_score": ranked[0]["composite_score"] if ranked else 0,
            "average_score": float(np.mean([r["composite_score"] for r in ranked])) if ranked else 0,
            "candidate_count": len(ranked)
        }
    }

    inserted = match_collection.insert_one(match_doc)

    return {
        "success": True,
        "match_id": str(inserted.inserted_id),
        "ranked_candidates": ranked[:5],  # show top 5
        "summary": match_doc["stats"]
    }

app.include_router(router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
