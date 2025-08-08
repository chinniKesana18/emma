import asyncio
import json
from bson import ObjectId
from fastapi import Depends, FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from typing import List
import datetime as dt
import bcrypt
from fastapi.responses import RedirectResponse
import asyncio
from parsers.jd_parser import jd_parsing
from parsers.resume_parser import resume_parsing_async, generate_cache_key
from tools.services.text_extract_service import extract_text_from_file
from tools.services.mongo_service import get_db
from tools.tools import preprocess_summary, get_embeddings, match_resumes
from parsers.resume_ranking import evaluate_resumes_parallel
from tools.services.auth import create_access_token, get_current_user, User
from prompts.config_gen import generate_hiring_config, default_values
from models.jd_models import JDParsingResponse, JDResult
from models.resume_models import BatchResumeParsingResponse, ResumeParsingResponse, ResumeResult, FilteredResume, CacheStats
from typing import Any
import hashlib
from fastapi import Path
from pymongo.collection import Collection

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

@app.post("/register")
async def register_user(
    username: str = Form(...),
    password: str = Form(...),
):
    # Check if user exists
    if db["users"].find_one({"username": username}):
        raise HTTPException(status_code=400, detail="Username already exists")
    
    # Hash password
    hashed_password = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    
    # Create user
    user_id = db["users"].insert_one({
        "username": username,
        "hashed_password": hashed_password,
        "created_at": dt.datetime.now()
    }).inserted_id
    
    # Create default configuration for the new user
    try:
        default_config_document = {
            "user_id": user_id,
            "config": default_values,
            "created_at": dt.datetime.now(),
            "updated_at": dt.datetime.now()
        }
        config_result = db["configurations"].insert_one(default_config_document)
        
        return {
            "message": "User created successfully with default configuration",
            "user_id": str(user_id),
            "config_id": str(config_result.inserted_id)
        }
    except Exception as e:
        # If configuration creation fails, we might want to clean up the user
        # or just log the error and continue
        print(f"Warning: Failed to create default configuration for user {user_id}: {str(e)}")
        return {
            "message": "User created successfully, but default configuration creation failed",
            "user_id": str(user_id),
            "warning": "Default configuration will be created on first use"
        }

@app.post("/token")
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    db = get_db()
    user = db["users"].find_one({"username": form_data.username})
    if not user or not bcrypt.checkpw(form_data.password.encode("utf-8"), user["hashed_password"].encode("utf-8")):
        raise HTTPException(status_code=400, detail="Incorrect username or password")
    access_token = create_access_token(data={"sub": str(user["_id"])})
    return {"access_token": access_token, "token_type": "bearer"}

@app.post("/jd_parsing", response_model=JDParsingResponse)
async def parse_and_save_jd(
    text: str = Form(None),
    file: UploadFile = File(None),
    current_user: User = Depends(get_current_user)
):
    user_id = current_user.user_id
    collection = db["parsed_jds"]

    # Extract from file or use direct input
    if file:
        texts, file_ids = await extract_text_from_file(file, file_type="job_description", user_id=user_id)
        jd_text = texts[0]
        file_id = file_ids[0]
    else:
        jd_text = text
        file_id = None

    # Parse the JD text
    parsed = await jd_parsing(jd_text)

    # Error handling
    if "error" in parsed:
        raise HTTPException(
            status_code=422,
            detail={"message": "Parsing failed", "details": parsed["error"]}
        )

    # Add file_id to parsed JD if available
    if file_id:
        parsed["file_id"] = file_id

    cache_key = parsed.get("cache_key")

    # Check cache
    if cache_key:
        existing_doc = collection.find_one({"cache_key": cache_key})
        if existing_doc:
            return JDParsingResponse(
                message="Already found in cache",
                data=JDResult(**existing_doc["result"]),
                cache_key=cache_key
            )

    # Add timestamp if missing
    if "completed_at" not in parsed:
        parsed["completed_at"] = dt.utcnow()

    # Insert parsed JD
    result = collection.insert_one(parsed)
    parsed["_id"] = str(result.inserted_id)

    return JDParsingResponse(
        message="Inserted successfully",
        data=JDResult(**parsed["result"]),
        cache_key=cache_key
    )

@app.post("/single_resume_parsing", response_model=ResumeParsingResponse)
async def parse_single_resume(
    text: str = Form(None),
    file: UploadFile = File(None),
    current_user: User = Depends(get_current_user)
):
    user_id = current_user.user_id
    collection = db["parsed_resumes"]

    # Extract resume text and file_id
    if file:
        texts, file_ids = await extract_text_from_file(file, file_type="resume", user_id=user_id)
        resume_text = texts[0]
        file_id = file_ids[0]
    else:
        resume_text = text
        file_id = None

    # Parse resume
    parsed = await resume_parsing_async(resume_text, user_id)

    # Handle error
    if "error" in parsed:
        raise HTTPException(
            status_code=422,
            detail={"message": "Parsing failed", "details": parsed["error"]}
        )

    # Add file_id if available
    if file_id:
        parsed["file_id"] = file_id

    cache_key = parsed.get("cache_key")

    # Check for cache
    if cache_key:
        existing_doc = collection.find_one({"cache_key": cache_key})
        if existing_doc:
            return ResumeParsingResponse(
                message="Already found in cache",
                data=ResumeResult(**existing_doc["result"]),
                cache_key=cache_key
            )

    # Add completion timestamp
    if "completed_at" not in parsed:
        parsed["completed_at"] = dt.utcnow()

    # Insert parsed result
    result = collection.insert_one(parsed)
    parsed["_id"] = str(result.inserted_id)

    # Return parsed resume
    return ResumeParsingResponse(
        message="Inserted successfully",
        data=ResumeResult(**parsed["result"]),
        cache_key=cache_key
    )

@app.post("/resume_parsing", response_model=BatchResumeParsingResponse)
async def parse_resume(
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
):
    user_id = current_user.user_id
    collection = db["parsed_resumes"]

    all_texts = []
    all_file_ids = []

    # Step 1: Extract texts + file_ids for each file
    for file in files:
        texts, file_ids = await extract_text_from_file(file, file_type="resume", user_id=user_id)
        all_texts.extend(texts)
        all_file_ids.extend(file_ids)

    all_parsed_results = []
    filtered_resumes = []
    cached_count = 0
    processed_count = 0

    # Step 2: Parse each resume
    for resume_text, file_id in zip(all_texts, all_file_ids):
        try:
            cache_key = generate_cache_key(resume_text, user_id)
            existing_doc = collection.find_one({"cache_key": cache_key})

            if existing_doc:
                print(f"Cache hit for Resume parsing: {cache_key[:8]}...")
                parsed_result = {
                    "result": existing_doc["result"],
                    "status": "completed",
                    "completed_at": existing_doc["completed_at"],
                    "cache_key": cache_key
                }
                cached_count += 1
            else:
                parsed_result = await resume_parsing_async(resume_text, user_id)

                if "error" in parsed_result:
                    print(f"Error parsing resume: {parsed_result['error']}")
                    continue

                if "completed_at" not in parsed_result:
                    parsed_result["completed_at"] = dt.utcnow()

                parsed_result["file_id"] = file_id

                insert_result = collection.insert_one(parsed_result)
                parsed_result["_id"] = str(insert_result.inserted_id)
                processed_count += 1

            all_parsed_results.append(parsed_result)

        except Exception as e:
            print(f"Error processing resume: {e}")
            continue

    # Step 3: Filter for UI response
    for parsed_result in all_parsed_results:
        try:
            resume = parsed_result.get("result", {})
            education = ""
            edu_list = resume.get('education', [])
            if edu_list:
                if isinstance(edu_list[0], dict):
                    education = edu_list[0].get('degree', "")
                elif isinstance(edu_list[0], str):
                    education = edu_list[0]

            filtered_resumes.append(FilteredResume(
                name=resume.get("name"),
                email=resume.get("email"),
                current_job_title=resume.get("current_job_title", ""),
                education=education,
                skills=[
                    skill.get("skill_name", "") if isinstance(skill, dict) else skill
                    for skill in resume.get("hard_skills", [])
                ] + resume.get("soft_skills", []),
                years_of_experience=resume.get("total_years_experience", ""),
                cache_key=parsed_result.get("cache_key")
            ))

        except Exception as e:
            print(f"Error filtering resume: {e}")
            continue

    cache_stats = CacheStats(
        cached_count=cached_count,
        processed_count=processed_count,
        total_count=len(filtered_resumes)
    )

    response_message = f"{len(filtered_resumes)} resumes processed successfully"
    if cached_count > 0:
        response_message += f" ({cached_count} from cache, {processed_count} newly processed)"

    return BatchResumeParsingResponse(
        count=len(filtered_resumes),
        resumes=filtered_resumes,
        message=response_message,
        cache_stats=cache_stats.model_dump()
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

def serialize_objectids(obj: Any) -> Any:
    """
    Recursively convert ObjectIds to strings for JSON serialization
    """
    if isinstance(obj, ObjectId):
        return str(obj)
    elif isinstance(obj, dict):
        return {key: serialize_objectids(value) for key, value in obj.items()}
    elif isinstance(obj, list):
        return [serialize_objectids(item) for item in obj]
    else:
        return obj

def generate_ranking_cache_key(jd_info: dict, resume_info: dict, agent_weights: dict) -> str:
    """Generate a unique cache key for ranking operations"""
    
    combined_data = {
        "jd": jd_info,
        "resume_info": resume_info,
        "agent_weights": agent_weights,
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d")  # Cache by day
    }
    
    # Convert ObjectIds to strings before serialization
    serializable_data = serialize_objectids(combined_data)
    
    # Now safely serialize to JSON
    combined_str = json.dumps(serializable_data, sort_keys=True, default=str)
    return hashlib.md5(combined_str.encode()).hexdigest()

@app.post("/resume_ranking")
async def rank_resume(
    text: str = Form(None),
    file: UploadFile = File(None),
    config_text: str = Form(None),
    use_cache: bool = Form(True),  # Add cache control parameter
    current_user: User = Depends(get_current_user)
):
    user_id = current_user.user_id
    config_collection = db["configurations"]
    ranking_collection = db["ranking_results"]  # Collection to store ranking results
    
    # Handle configuration
    if config_text:
        config = generate_hiring_config(config_text)
        if isinstance(config, str):
            config = json.loads(config)

        db["configurations"].update_one(
            {"user_id": ObjectId(user_id)},
            {
                "$set": {
                    "config": config,
                    "updated_at": dt.datetime.now()
                }
            },
            upsert=True
        )
    else:
        existing_config = config_collection.find_one({"user_id": ObjectId(user_id)})
        
        if existing_config:
            config = existing_config["config"]
        else:
            default_document = {
                "user_id": ObjectId(user_id),
                "config": default_values,
                "created_at": dt.datetime.now()
            }
            config_collection.insert_one(default_document)
            config = default_values
    
    # Write temporary config file
    config_path = "prompts/temp_config.py"
    with open(config_path, "w") as f:
        f.write("# Auto-generated temporary config\n")
        f.write("config = ")
        json.dump(config, f, indent=4)
    
    # Extract JD text
    jd_text = (
        await extract_text_from_file(file, file_type="job_description", user_id=user_id)
        if file else text
    )
    
    # Parse JD with caching
    parsed = await jd_parsing(jd_text, use_cache=use_cache)
    if "error" in parsed:
        raise HTTPException(
            status_code=422,
            detail={"message": "JD parsing failed", "details": parsed["error"]}
        )
    
    jd_result = parsed.get("result", parsed)
    
    # Save JD result to database
    jd_collection = db["parsed_jds"]
    jd_result["timestamp"] = dt.datetime.now()
    jd_result["user_id"] = ObjectId(user_id)
    
    # Check if JD already exists in database
    jd_cache_key = parsed.get("cache_key")
    existing_jd = None
    if jd_cache_key:
        existing_jd = jd_collection.find_one({"cache_key": jd_cache_key})
    
    if not existing_jd:
        jd_collection.insert_one(jd_result)
    
    # Get embeddings and match resumes
    summary = preprocess_summary(jd_result.get('jd_summary', ''))
    embeddings = get_embeddings(summary)
    resume_ids = match_resumes(embeddings, db)
    resume_data = list(get_resumes_by_id(resume_ids))
    
    # Get agent weights and scoring config
    agent_weights = config.get('agent_weights', {})
    scoring_config = config.get('scoring_config', {})
    
    # Generate cache key for this specific ranking operation
    ranking_cache_key = generate_ranking_cache_key({
        "jd_summary": jd_result.get('jd_summary', ''),
        "job_title": jd_result.get('job_title', ''),
        "requirements": jd_result.get('requirements', [])
    }, {"resume_ids": resume_ids}, agent_weights)
    
    # Check if we have cached ranking results
    cached_ranking = None
    if use_cache:
        cached_ranking = ranking_collection.find_one({"cache_key": ranking_cache_key})
        if cached_ranking:
            print(f"Cache hit for ranking: {ranking_cache_key[:8]}...")
            return {
                "jd": {
                    "title": jd_result.get("job_title", "none"),
                    "summary": jd_result.get("jd_summary", "none"),
                    "employment_type": jd_result.get("employment_type", "none")
                },
                "results": cached_ranking["results"],
                "modified_weights": cached_ranking["agent_weights"],
                "cache_info": {
                    "cached": True,
                    "cache_key": ranking_cache_key,
                    "cached_at": cached_ranking.get("created_at")
                }
            }
    
    # Process resumes with enhanced caching
    try:
        evaluation_results = await evaluate_resumes_parallel(
            jd=jd_result,
            resumes=resume_data,
            agent_weights=agent_weights,
            batch_size=50,
            use_cache=use_cache
        )
        
        # Process results to match the original format
        final_results = []
        cached_evaluations = 0
        new_evaluations = 0
        
        for i, evaluation_result in enumerate(evaluation_results):
            if i < len(resume_data):
                resume = resume_data[i]
                candidate_name = resume.get("name", "")
                
                # Check if this evaluation was cached
                if evaluation_result.get("cache_key"):
                    cached_evaluations += 1
                else:
                    new_evaluations += 1
                
                # Calculate weighted scores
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
                    "resume_id": str(resume.get("_id", "")),
                    "score_breakdown": evaluation_result.get("agents", []),
                    "total_raw_score": total_raw,
                    "total_weighted_score": total_weighted,
                    "evaluated_by": current_user.username,
                    "evaluation_timestamp": evaluation_result.get("completed_at", dt.datetime.now()),
                    "cache_hit": bool(evaluation_result.get("cache_key"))
                }
                final_results.append(result_doc)
        
        # Sort results by weighted score (descending)
        final_results.sort(key=lambda x: x["total_weighted_score"], reverse=True)
        
        # Store ranking results in cache if enabled
        if use_cache and final_results:
            ranking_result = {
                "cache_key": ranking_cache_key,
                "user_id": ObjectId(user_id),
                "jd_cache_key": jd_cache_key,
                "results": final_results,
                "agent_weights": agent_weights,
                "scoring_config": scoring_config,
                "total_candidates": len(final_results),
                "cached_evaluations": cached_evaluations,
                "new_evaluations": new_evaluations,
                "created_at": dt.datetime.now(),
                "jd_info": {
                    "job_title": jd_result.get("job_title", "none"),
                    "jd_summary": jd_result.get("jd_summary", "none"),
                    "employment_type": jd_result.get("employment_type", "none")
                }
            }
            try:
                ranking_collection.insert_one(ranking_result)
                print(f"Ranking results cached: {ranking_cache_key[:8]}...")
            except Exception as e:
                print(f"Failed to cache ranking results: {e}")
        
        # Prepare response
        response = {
                    "jd": {
                        "title": jd_result.get("job_title", "none"),
                        "summary": jd_result.get("jd_summary", "none"),
                        "employment_type": jd_result.get("employment_type", "none")
                    },
                    "results": final_results,
                    "config": {
                        "agent_weights": agent_weights,
                        "scoring_config": scoring_config
                    },
                    "cache_info": {
                        "cached": False,
                        "cache_key": ranking_cache_key,
                        "cached_evaluations": cached_evaluations,
                        "new_evaluations": new_evaluations,
                        "total_candidates": len(final_results)
                    },
                    "processing_stats": {
                        "total_resumes_processed": len(final_results),
                        "cache_hit_rate": f"{(cached_evaluations / len(final_results) * 100):.1f}%" if final_results else "0%",
                        "processing_time": dt.datetime.utcnow().isoformat() + "Z"
                    }
                }
        
        return response
        
    except Exception as e:
        print(f"Error in resume ranking: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail={
                "message": "Resume ranking failed",
                "error": str(e),
                "jd_title": jd_result.get("job_title", "Unknown")
            }
        )

def convert_objectids(doc):
    if isinstance(doc, list):
        return [convert_objectids(item) for item in doc]
    elif isinstance(doc, dict):
        return {k: convert_objectids(v) for k, v in doc.items()}
    elif isinstance(doc, ObjectId):
        return str(doc)
    elif isinstance(doc, dt.datetime):
        return doc.isoformat()
    else:
        return doc

@app.get("/config")
async def get_user_config(current_user: User = Depends(get_current_user)):
    config_doc = db["configurations"].find_one({"user_id": ObjectId(current_user.user_id)})
    if not config_doc:
        return {}
    return config_doc["config"]["agent_weights"] 

@app.get("/file/{file_id}")
async def get_file_metadata(
    file_id: str = Path(..., description="The ID of the uploaded file"),
    current_user: User = Depends(get_current_user)
):
    try:
        if not ObjectId.is_valid(file_id):
            raise HTTPException(status_code=400, detail="Invalid file ID format")

        file_doc = db["files"].find_one(
            {"_id": ObjectId(file_id), "user_id": ObjectId(current_user.user_id)},
            {"_id": 0}
        )

        if not file_doc:
            raise HTTPException(status_code=404, detail="File not found")

        return convert_objectids(file_doc)  # ✅ Fixes the ObjectId serialization issue

    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Server error: {str(e)}")

@app.get("/file/list")
async def list_user_files(current_user: User = Depends(get_current_user)):
    try:
        files_cursor = db["files"].find(
            {"user_id": ObjectId(current_user.user_id)},
            {"_id": 1, "file_name": 1, "file_type": 1, "s3_url": 1, "inserted_at": 1, "is_archive": 1}
        )

        files = []
        for file in files_cursor:
            file["file_id"] = str(file.pop("_id"))
            files.append(file)

        return files

    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Server error: {str(e)}")

@app.get("/resume")
async def get_resume_details(
    resume_id: str = Query(..., alias="resume_id"),
    current_user: User = Depends(get_current_user)
):
    if not ObjectId.is_valid(resume_id):
        raise HTTPException(status_code=400, detail="Invalid resume ID format")

    resume_doc = db["resumes"].find_one({"_id": ObjectId(resume_id)})
    if not resume_doc:
        raise HTTPException(status_code=404, detail="Parsed resume not found")

    resume_doc = convert_objectids(resume_doc)

    file_id = resume_doc.get("file_id")
    file_doc = None
    if file_id:
        file_doc = db["files"].find_one(
            {"_id": ObjectId(file_id), "user_id": ObjectId(current_user.user_id)},
            {"_id": 0}
        )

    return {
        "parsed": resume_doc,
        "original_file": file_doc  # Can be None if missing
    }
    
@app.get("/ranking_history")
async def get_ranking_history(
    limit: int = Query(10, ge=1, le=100),
    current_user: User = Depends(get_current_user)
):
    """Get user's ranking history"""
    ranking_collection = db["ranking_results"]
    
    history = ranking_collection.find(
        {"user_id": ObjectId(current_user.user_id)},
        {
            "cache_key": 1,
            "total_candidates": 1,
            "cached_evaluations": 1,
            "new_evaluations": 1,
            "created_at": 1,
            "jd_info.job_title": 1,
            "agent_weights": 1
        }
    ).sort("created_at", -1).limit(limit)
    
    return {
        "history": [convert_objectids(doc) for doc in history],
        "count": history.count()
    }

@app.delete("/ranking_cache")
async def clear_ranking_cache(
    current_user: User = Depends(get_current_user)
):
    """Clear user's ranking cache"""
    ranking_collection = db["ranking_results"]
    
    result = ranking_collection.delete_many({"user_id": ObjectId(current_user.user_id)})
    
    return {
        "message": f"Cleared {result.deleted_count} cached ranking results",
        "deleted_count": result.deleted_count
    } 
  