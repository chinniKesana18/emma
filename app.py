import asyncio
import json
from bson import ObjectId
from fastapi import Depends, FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from typing import List
import datetime
import bcrypt
import asyncio
from parsers.jd_parser import jd_parsing
from parsers.resume_parser import process_all_resumes
from tools.services.text_extract_service import extract_text_from_file
from tools.services.mongo_service import get_db
from tools.tools import preprocess_summary, get_embeddings, match_resumes
from tools.agent_tools import *
from parsers.resume_ranking import evaluate_single_resume
from tools.services.auth import create_access_token, get_current_user, User
from config import *
from prompts.config_gen import llm_calling

app = FastAPI(title="ATS", docs_url="/docs")
db = get_db()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="templates", html=True), name="static")

@app.get("/")
def read_root():
    return RedirectResponse(url="/static/login.html")

@app.post("/token")
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    db = get_db()
    user = db["users"].find_one({"username": form_data.username})
    if not user or not bcrypt.checkpw(form_data.password.encode("utf-8"), user["hashed_password"].encode("utf-8")):
        raise HTTPException(status_code=400, detail="Incorrect username or password")
    access_token = create_access_token(data={"sub": str(user["_id"])})
    return {"access_token": access_token, "token_type": "bearer"}

@app.post("/jd_parsing")
async def parse_and_save_jd(
    text: str = Form(None),
    file: UploadFile = File(None),
    current_user: User = Depends(get_current_user)
):
    jd_text = (
        await extract_text_from_file(file, file_type="job_description")
        if file
        else text
    )
    parsed = jd_parsing(jd_text)
    collection = db["parsed_jds"]
    # parsed["timestamp"] = datetime.datetime.now()

    result = collection.insert_one(parsed)
    return JSONResponse(
        content={"message": "Inserted successfully", "id": str(result.inserted_id)}
    )

@app.post("/resume_parsing")
async def parse_resume(
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
):
    user_id = current_user.user_id
    
    results = await asyncio.gather(
        *[extract_text_from_file(file, file_type="resume",user_id=user_id) for file in files]
    )
    resume_texts = [text for texts in results for text in texts]
    parsed_results = process_all_resumes(resume_texts, batch_size=10,user_id=user_id)

    filtered_resumes = []
    
    if isinstance(parsed_results,str):
        parsed_results = json.loads(parsed_results)
        
    for resume in parsed_results:
        hard_skills = [skill['skill_name'] for skill in resume.get("hard_skills", [])]
        print("resume",resume)
        print(hard_skills)
        soft_skills = resume.get("soft_skills", [])
        all_skills = hard_skills + soft_skills

        education = ""
        edu_list = resume.get('education', [])
        if edu_list:
            education = edu_list[0].get('degree', "")

        filtered_resumes.append({
            "name": resume.get("name"),
            "email": resume.get("email"),
            "current_job_title": resume.get("current_job_title", ""),
            "education": education,
            "skills": all_skills,
            "years_of_experience": resume.get("total_years_experience", "")
        })
        print(filtered_resumes)

    count = len(filtered_resumes)
    return JSONResponse(
        content={
            "count": count,
            "resumes": filtered_resumes,
            "message": f"{count} resumes uploaded successfully"
        }
    )

def get_resumes_by_id(id_list):
    collection = db["resumes"]
    object_ids = [ObjectId(id_str) for id_str in id_list]
    resumes = collection.find(
        {"_id": {"$in": object_ids}},
        {
            "embeddings": 0,
            "timestamp": 0,
            "status": 0
        }
    )
    return resumes


def batcher(iterable, batch_size):
    """Yield successive batches from an iterable."""
    batch = []
    for item in iterable:
        batch.append(item)
        if len(batch) == batch_size:
            yield batch
            batch = []
    if batch:
        yield batch

@app.get("/config")
async def get_user_config(current_user: User = Depends(get_current_user)):
    config_doc = db["configurations"].find_one({"user_id": ObjectId(current_user.user_id)})
    if not config_doc:
        return {}
    return config_doc["config"]["agent_weights"]

@app.post("/resume_ranking")
async def rank_resume(
    text: str = Form(None),
    file: UploadFile = File(None),
    config_text: str = Form(None),
    current_user: User = Depends(get_current_user)
):
    user_id = current_user.user_id
    jd_text = (
        await extract_text_from_file(file, file_type="job_description",user_id=user_id)
        if file
        else text
    )

    user_id = current_user.user_id
    check_user = db["configurations"].find_one({"user_id": ObjectId(user_id)})
    if not check_user:
        db["configurations"].insert_one({
            "user_id": ObjectId(user_id),
            "config": {
                            "scoring_config": {
                            "skill_max_score": 5,
                            "experience_max_score": 5,
                            "education_max_score": 5,
                            "certification_max_score": 5,
                            "location_max_score": 5,
                            "availability_max_score": 5,
                            "culturalfit_max_score": 5,
                            "diversity_max_score": 5
                            },
                            "agent_weights": {
                            "SkillAssistant": 20,
                            "ExperienceAssistant": 20,
                            "EducationAssistant": 10,
                            "CertificationAssistant": 10,
                            "LocationAssistant": 10,
                            "AvailabilityAssistant": 10,
                            "CulturalfitAssistant": 10,
                            "DiversityAssistant": 10
                            }
                        },
            "created_at": datetime.datetime.now()
        })
    if config_text:
        config = llm_calling(config_text)
        if isinstance(config,str):
            config = json.loads(config)
        db["configurations"].insert_one({
            "user_id": ObjectId(user_id),
            "config": config,
            "updated_at": datetime.datetime.now()
        })
    else:
        config = db["configurations"].find_one({"user_id": ObjectId(user_id)})
        config = config["config"]
        
    parsed = jd_parsing(jd_text)
    collection = db["parsed_jds"]
    jd_result = parsed['final_result']
    jd_result["timestamp"] = datetime.datetime.now()

    summary = preprocess_summary(jd_result['jd_summary'])
    embeddings = get_embeddings(summary)
    resumes_ids = match_resumes(embeddings, db)
    collection.insert_one(jd_result)
    resume_data = get_resumes_by_id(resumes_ids)
    resume_data_cursor = get_resumes_by_id(resumes_ids)
    batch_size = 50
    resume_data = list(resume_data_cursor)
    final_results = []
    
    agent_weights  = config['agent_weights']
    scoring_config = config['scoring_config']
    
    resumes_ids = match_resumes(get_embeddings(preprocess_summary(parsed['final_result']['jd_summary'])), db)
    resume_data = list(get_resumes_by_id(resumes_ids))
    final_results = []
    batch_size = 50

    def batcher(iterable, batch_size):
        batch = []
        for item in iterable:
            batch.append(item)
            if len(batch) == batch_size:
                yield batch
                batch = []
        if batch:
            yield batch

    for batch in batcher(resume_data, batch_size):
        batch_results = await asyncio.gather(
            *[evaluate_single_resume(jd=parsed, resume=resume) for resume in batch]
        )
        for resume, evaluation_result in zip(batch, batch_results):
            candidate_name = resume.get("name", "")
            total_raw = 0
            total_weighted = 0
            for agent in evaluation_result.get("agents", []):
                agent_name = agent.get("agent_name")
                raw_score = agent.get("raw_score", 0)
                weight = agent_weights.get(agent_name, 1)
                weighted_score = raw_score * weight
                agent["weight"] = weight
                agent["weighted_score"] = weighted_score
                total_raw += raw_score
                total_weighted += weighted_score
            result_doc = {
                "candidate_name": candidate_name,
                "score_breakdown": evaluation_result.get("agents", []),
                "total_raw_score": total_raw,
                "total_weighted_score": total_weighted,
                "config_used": {
                    "scoring_config": scoring_config,
                    "agent_weights": agent_weights
                },
                "evaluated_by": current_user.username,
            }
            final_results.append(result_doc)
    final_results.sort(key=lambda x: x["total_weighted_score"], reverse=True)
    return {
    "jd": {
        "title": jd_result.get("job_title","none"),
        "summary": jd_result.get("jd_summary","none"),
        "employment_type": jd_result.get("employment_type","none")
    },
    "results": final_results
}
