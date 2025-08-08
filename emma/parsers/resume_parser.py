from typing import Dict, List
import datetime
import asyncio
import json
import hashlib
from fastapi import Response
from bson import ObjectId
from autogen_agentchat.agents import AssistantAgent
from autogen_ext.models.openai import OpenAIChatCompletionClient
from autogen_ext.models.cache import ChatCompletionCache, CHAT_CACHE_VALUE_TYPE
from autogen_ext.cache_store.diskcache import DiskCacheStore
from autogen_agentchat.conditions import TextMentionTermination
from autogen_agentchat.ui import Console
from autogen_agentchat.teams import RoundRobinGroupChat
from parsers.utils import get_content
from prompts.resume_parser_prompts import (
    entity_extractor_prompt, 
    resume_summarizer, 
    resume_validator
)
from tools.services.mongo_service import get_db
from tools.tools import get_embeddings, preprocess_summary
from diskcache import Cache
import os
from dotenv import load_dotenv

load_dotenv()

db = get_db()

MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini")
CACHE_DIR = os.getenv("CACHE_DIR", "./cache")
os.makedirs(CACHE_DIR, exist_ok=True)

# Initialize global cache store
cache_store = DiskCacheStore[CHAT_CACHE_VALUE_TYPE](Cache(CACHE_DIR))

def create_cached_model_client():
    """Create a cached model client"""
    base_client = OpenAIChatCompletionClient(model=MODEL_NAME, seed=50, temperature=0)
    return ChatCompletionCache(base_client, cache_store)

def generate_cache_key(resume_text: str, user_id: str) -> str:
    """Generate a unique cache key for the resume text and user combination"""
    combined_data = {
        "resume_text": resume_text,
        "user_id": user_id,
        "model": MODEL_NAME
    }
    combined_str = json.dumps(combined_data, sort_keys=True, default=str)
    return hashlib.md5(combined_str.encode()).hexdigest()

async def agentic_resume_parser(resume_text: str, user_id: str, use_cache: bool = True) -> Dict:
    """Async version of agentic resume parser with caching"""
    
    # Generate cache key for this specific resume-user combination
    cache_key = generate_cache_key(resume_text, user_id)
    
    # Check if we have cached results for this specific parsing
    if use_cache:
        try:
            cached_result = cache_store.get(cache_key)
            if cached_result is not None:
                print(f"Cache hit for resume parsing: {cache_key[:8]}...")
                return cached_result
        except Exception as e:
            print(f"Cache read error: {e}")
    
    model_client = create_cached_model_client() if use_cache else OpenAIChatCompletionClient(model=MODEL_NAME, seed=50, temperature=0)
    
    try:
        # Create agents with the latest autogen structure
        entity_extractor = AssistantAgent(
            "EntityExtractor", 
            system_message=entity_extractor_prompt, 
            model_client=model_client
        )
        
        summarizer = AssistantAgent(
            "Summarizer", 
            system_message=resume_summarizer, 
            model_client=model_client
        )
        
        validator = AssistantAgent(
            "Validator", 
            system_message=resume_validator, 
            model_client=model_client
        )
        
        agents = [entity_extractor, summarizer, validator]
        
        # Create termination condition - looking for complete status
        termination = TextMentionTermination('"status": "complete"')
        
        # Create team with RoundRobinGroupChat (maintains original flow)
        team = RoundRobinGroupChat(
            agents, 
            termination_condition=termination, 
            max_turns=3
        )
        
        # Run the chat
        result = await Console(team.run_stream(
            task=f"You will be given a resume file in text format. You have to parse it through multiple agents and provide me the final JSON response as output. Here is the resume text --> {resume_text}."
        ))
        
        # Extract response from the last validator message
        response = None
        for message in reversed(result.messages):
            if hasattr(message, 'source') and message.source == "Validator":
                try:
                    content = json.loads(message.content) if isinstance(message.content, str) else message.content
                    if isinstance(content, dict):
                        if content.get("status", "").lower() == "complete":
                            response = content
                            break
                        elif "final_result" in content and content["final_result"].get("status", "").lower() == "complete":
                            response = content["final_result"]
                            break
                except:
                    continue
        
        if response:
            # Process the response similar to original logic
            flat_response = response.get("final_result", response)
            summary = preprocess_summary(flat_response.get('summary', ''))
            flat_response['embeddings'] = get_embeddings(summary)
            flat_response["status"] = response.get("status", "COMPLETE")
            flat_response["timestamp"] = datetime.datetime.now()
            flat_response["user_id"] = ObjectId(user_id)
            flat_response["cache_key"] = cache_key
            
            parsing_result = {
                "result": flat_response,
                "completed_at": datetime.datetime.now(),
                "cache_key": cache_key
            }
            
            # Cache the result for future use
            if use_cache:
                try:
                    cache_store.set(cache_key, parsing_result)
                    print(f"Cached resume parsing result: {cache_key[:8]}...")
                except Exception as e:
                    print(f"Cache write error: {e}")
            
            return parsing_result
        
        return {"error": "Resume Parsing Failed"}
        
    except Exception as e:
        print(f"Error in resume parsing: {e}")
        return {"error": str(e)}
        
    finally:
        try:
            if hasattr(model_client, 'close'):
                await model_client.close()
        except:
            pass

async def resume_parsing_async(resume_text: str, user_id: str, use_cache: bool = True) -> Dict:
    """Async version of resume parsing with caching"""
    
    try:
        response = await agentic_resume_parser(resume_text, user_id, use_cache)
        
        if "error" in response:
            return {"error": response["error"]}
        
        return response
        
    except Exception as e:
        print(f"Error in resume parsing: {e}")
        return {"error": str(e)}

# Legacy function - kept for backward compatibility but now uses new agentic parser
async def resume_parsing_async_legacy(resume_text: str, user_id, use_cache: bool = True) -> Dict:
    """Legacy resume parsing function - now redirects to agentic parser"""
    return await agentic_resume_parser(resume_text, user_id, use_cache)

async def process_batch_async(batch: List[str], user_id: str) -> List[Dict]:
    """Process a batch of resumes asynchronously"""
    results = []
    tasks = [resume_parsing_async(resume_text, user_id) for resume_text in batch]
    
    completed_results = await asyncio.gather(*tasks, return_exceptions=True)
    
    for result in completed_results:
        if isinstance(result, Exception):
            print(f"Error parsing resume: {result}")
        else:
            # Extract just the result part for backward compatibility
            if isinstance(result, dict) and "result" in result:
                results.append(result["result"])
            else:
                results.append(result)
    
    return results

async def process_all_resumes_async(resume_texts: List[str], batch_size: int, user_id: str) -> List[Dict]:
    """Process all resumes asynchronously in batches"""
    all_results = []
    batches = list(chunked(resume_texts, batch_size))
    
    for i, batch in enumerate(batches):
        batch_results = await process_batch_async(batch, user_id)
        all_results.extend(batch_results)
        print(f"Processed batch {i+1}/{len(batches)}")

    return all_results

# Synchronous wrapper functions to maintain API compatibility

def chunked(iterable, size):
    for i in range(0, len(iterable), size):
        yield iterable[i:i + size]

def process_batch(batch: List[str], user_id: str) -> List[Dict]:
    """Synchronous wrapper for process_batch_async"""
    return asyncio.run(process_batch_async(batch, user_id))

def process_all_resumes(resume_texts: List[str], batch_size: int, user_id: str) -> List[Dict]:
    """Synchronous wrapper for process_all_resumes_async"""
    return asyncio.run(process_all_resumes_async(resume_texts, batch_size, user_id))

def resume_parsing(resume_text: str, user_id: str) -> Dict:
    """Synchronous wrapper for resume_parsing_async"""
    result = asyncio.run(resume_parsing_async(resume_text, user_id))
    
    if "error" in result:
        return Response(status_code=500, content=result["error"])
    
    return result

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
        stats = cache_store.stats()
        return stats
    except Exception as e:
        print(f"Error getting cache stats: {e}")
        return None