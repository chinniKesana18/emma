from typing import Dict, List, Any
import json
import datetime
import hashlib
import asyncio
from autogen_agentchat.agents import AssistantAgent
from autogen_ext.models.openai import OpenAIChatCompletionClient
from autogen_ext.models.cache import ChatCompletionCache, CHAT_CACHE_VALUE_TYPE
from autogen_ext.cache_store.diskcache import DiskCacheStore
from autogen_agentchat.conditions import TextMentionTermination
from autogen_agentchat.ui import Console
from autogen_agentchat.teams import RoundRobinGroupChat
from prompts.resume_ranking import (
    skill_format_prompt,
    experience_format_prompt,
    education_format_prompt,
    location_format_prompt,
    availability_format_prompt,
    certification_format_prompt,
    culturalfit_format_prompt,
    diversity_format_prompt
)
import os
from dotenv import load_dotenv
from diskcache import Cache
from bson import ObjectId

load_dotenv()

MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini")
CACHE_DIR = os.getenv("CACHE_DIR", "./cache")
os.makedirs(CACHE_DIR, exist_ok=True)

# Initialize global cache store
cache_store = DiskCacheStore[CHAT_CACHE_VALUE_TYPE](Cache(CACHE_DIR))

def create_cached_model_client():
    """Create a cached model client"""
    base_client = OpenAIChatCompletionClient(model=MODEL_NAME, seed=42, temperature=0)
    return ChatCompletionCache(base_client, cache_store)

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

def generate_cache_key(jd: Dict, resume: Dict, agent_weights: Dict = None) -> str:
    """Generate a unique cache key for the job description, resume, and config combination"""
    MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini")
    
    combined_data = {
        "jd": jd,
        "resume": resume,
        "agent_weights": agent_weights or {},
        "model": MODEL_NAME
    }
    
    # Convert ObjectIds to strings before serialization
    serializable_data = serialize_objectids(combined_data)
    
    # Now safely serialize to JSON
    combined_str = json.dumps(serializable_data, sort_keys=True, default=str)
    return hashlib.md5(combined_str.encode()).hexdigest()

async def evaluate_single_resume(jd: Dict, resume: Dict, agent_weights: Dict = None, use_cache: bool = True) -> Dict:
    """
    Evaluate a single resume against a job description with optional caching.
    
    Args:
        jd: Job description dictionary
        resume: Resume dictionary
        agent_weights: Agent weights configuration
        use_cache: Whether to use caching (default: True)
    
    Returns:
        Dictionary containing evaluation results
    """
    # Generate cache key for this specific jd-resume-config combination
    cache_key = generate_cache_key(jd, resume, agent_weights)
    
    # Check if we have cached results for this specific evaluation
    if use_cache:
        try:
            cached_result = cache_store.get(cache_key)
            if cached_result is not None:
                print(f"Cache hit for evaluation: {cache_key[:8]}...")
                return cached_result
        except Exception as e:
            print(f"Cache read error: {e}")
    
    model_client = create_cached_model_client() if use_cache else OpenAIChatCompletionClient(model=MODEL_NAME, seed=42, temperature=0)

    try:
        agents = [
            AssistantAgent("SkillAssistant", system_message=skill_format_prompt, model_client=model_client),
            AssistantAgent("ExperienceAssistant", system_message=experience_format_prompt, model_client=model_client),
            AssistantAgent("EducationAssistant", system_message=education_format_prompt, model_client=model_client),
            AssistantAgent("LocationAssistant", system_message=location_format_prompt, model_client=model_client),
            AssistantAgent("AvailabilityAssistant", system_message=availability_format_prompt, model_client=model_client),
            AssistantAgent("CertificationAssistant", system_message=certification_format_prompt, model_client=model_client),
            AssistantAgent("CulturalfitAssistant", system_message=culturalfit_format_prompt, model_client=model_client),
            AssistantAgent("DiversityAssistant", system_message=diversity_format_prompt, model_client=model_client)
        ]
        
        termination = TextMentionTermination("TERMINATE")
        team = RoundRobinGroupChat(agents, termination_condition=termination, max_turns=8)

        result = await Console(team.run_stream(
            task=f"Please rank the provided resume {resume} against the given job description {jd}."
        ))
        
        total_raw_score = 0
        evaluation_result = {}
        evaluation_result["agents"] = []

        for message in result.messages:
            if hasattr(message, 'source') and message.source.endswith('Assistant'):
                try:
                    content = json.loads(message.content) if isinstance(message.content, str) else message.content
                    numeric_scores = [
                        float(value) 
                        for key, value in content.items() 
                        if key != "Remarks" and str(value).replace('.', '').isdigit()
                    ]
                    agent_raw_score = sum(numeric_scores)
                    total_raw_score += agent_raw_score
                    
                    evaluation_result["agents"].append({
                        "agent_name": message.source,
                        "content": content,
                        "raw_score": agent_raw_score,
                        "remarks": content.get("Remarks", "")
                    })
                    
                except (json.JSONDecodeError, AttributeError) as e:
                    evaluation_result["agents"].append({
                        "agent_name": message.source,
                        "error": str(e)
                    })
                    raise
                    
        evaluation_result["total_raw_score"] = total_raw_score
        evaluation_result["status"] = "completed"
        evaluation_result["completed_at"] = datetime.datetime.now()
        evaluation_result["cache_key"] = cache_key
        evaluation_result["agent_weights"] = agent_weights or {}
        
        # Cache the result for future use
        if use_cache:
            try:
                cache_store.set(cache_key, evaluation_result)
                print(f"Cached evaluation result: {cache_key[:8]}...")
            except Exception as e:
                print(f"Cache write error: {e}")
        
        return evaluation_result
        
    except Exception as e:
        print(f"Error in resume evaluation: {e}")
        return {"error": str(e)}
        
    finally:
        try:
            if hasattr(model_client, 'close'):
                await model_client.close()
        except:
            pass

async def evaluate_resume_batch(jd: Dict, resumes: List[Dict], agent_weights: Dict = None, use_cache: bool = True) -> List[Dict]:
    """
    Evaluate a batch of resumes against a job description with caching.
    
    Args:
        jd: Job description dictionary
        resumes: List of resume dictionaries
        agent_weights: Agent weights configuration
        use_cache: Whether to use caching (default: True)
    
    Returns:
        List of evaluation results
    """
    results = []
    cached_count = 0
    processed_count = 0
    
    # Process each resume individually to handle caching properly
    for resume in resumes:
        try:
            # Generate cache key for this specific combination
            cache_key = generate_cache_key(jd, resume, agent_weights)
            
            # Check if we have cached results first
            if use_cache:
                try:
                    cached_result = cache_store.get(cache_key)
                    if cached_result is not None:
                        print(f"Cache hit for evaluation: {cache_key[:8]}...")
                        results.append(cached_result)
                        cached_count += 1
                        continue
                except Exception as e:
                    print(f"Cache read error: {e}")
            
            # Evaluate the resume
            evaluation_result = await evaluate_single_resume(jd, resume, agent_weights, use_cache)
            
            # Error handling
            if "error" in evaluation_result:
                print(f"Error evaluating resume: {evaluation_result['error']}")
                continue
            
            results.append(evaluation_result)
            processed_count += 1
            
        except Exception as e:
            print(f"Error processing resume evaluation: {e}")
            continue
    
    print(f"Evaluation batch completed: {cached_count} from cache, {processed_count} newly processed")
    return results

async def evaluate_resumes_parallel(jd: Dict, resumes: List[Dict], agent_weights: Dict = None, batch_size: int = 50, use_cache: bool = True) -> List[Dict]:
    """
    Evaluate multiple resumes in parallel batches with caching.
    
    Args:
        jd: Job description dictionary
        resumes: List of resume dictionaries
        agent_weights: Agent weights configuration
        batch_size: Number of resumes to process in each batch
        use_cache: Whether to use caching (default: True)
    
    Returns:
        List of evaluation results
    """
    all_results = []
    
    # Process resumes in batches
    for i in range(0, len(resumes), batch_size):
        batch = resumes[i:i + batch_size]
        print(f"Processing batch {i//batch_size + 1} of {len(resumes)//batch_size + 1}")
        
        # Use asyncio.gather for parallel processing within each batch
        batch_tasks = [
            evaluate_single_resume(jd, resume, agent_weights, use_cache) 
            for resume in batch
        ]
        
        batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)
        
        # Filter out exceptions and errors
        for result in batch_results:
            if isinstance(result, Exception):
                print(f"Exception in batch processing: {result}")
                continue
            elif isinstance(result, dict) and "error" not in result:
                all_results.append(result)
            else:
                print(f"Error in evaluation: {result}")
                continue
    
    return all_results

def clear_cache():
    """Clear the entire cache"""
    try:
        cache_store.clear()
        print("Cache cleared successfully")
    except Exception as e:
        print(f"Error clearing cache: {e}")

def get_cache_stats():
    """Get cache statistics"""
    try:
        # Get basic stats from cache store
        stats = {
            "cache_size": len(cache_store),
            "cache_directory": CACHE_DIR,
            "model_name": MODEL_NAME
        }
        return stats
    except Exception as e:
        print(f"Error getting cache stats: {e}")
        return None