from typing import Dict
import datetime
import asyncio
import json
import hashlib
from fastapi import Response
from autogen_agentchat.agents import AssistantAgent
from autogen_ext.models.openai import OpenAIChatCompletionClient
from autogen_ext.models.cache import ChatCompletionCache, CHAT_CACHE_VALUE_TYPE
from autogen_ext.cache_store.diskcache import DiskCacheStore
from autogen_agentchat.conditions import TextMentionTermination
from autogen_agentchat.ui import Console
from autogen_agentchat.teams import RoundRobinGroupChat
from parsers.utils import get_content
from prompts.jd_prompts import (
    entity_extractor_prompt,
    summarizer_prompt,
    validator_prompt
)
from diskcache import Cache
import os
from dotenv import load_dotenv

load_dotenv()

MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini")
CACHE_DIR = os.getenv("CACHE_DIR", "./cache")
os.makedirs(CACHE_DIR, exist_ok=True)

# Initialize global cache store
cache_store = DiskCacheStore[CHAT_CACHE_VALUE_TYPE](Cache(CACHE_DIR))

def create_cached_model_client():
    """Create a cached model client"""
    base_client = OpenAIChatCompletionClient(model=MODEL_NAME, seed=50, temperature=0)
    return ChatCompletionCache(base_client, cache_store)

def generate_cache_key(jd_text: str) -> str:
    """Generate a unique cache key for the job description text"""
    combined_data = {
        "jd_text": jd_text,
        "model": MODEL_NAME
    }
    combined_str = json.dumps(combined_data, sort_keys=True, default=str)
    return hashlib.md5(combined_str.encode()).hexdigest()

async def agentic_parser(text: str, use_cache: bool = True) -> Dict:
    """Async version of agentic parser with caching"""
    
    # Generate cache key for this specific JD text
    cache_key = generate_cache_key(text)
    
    # Check if we have cached results for this specific parsing
    if use_cache:
        try:
            cached_result = cache_store.get(cache_key)
            if cached_result is not None:
                print(f"Cache hit for JD parsing: {cache_key[:8]}...")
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
        
        jd_summarizer = AssistantAgent(
            "JDSummarizer", 
            system_message=summarizer_prompt, 
            model_client=model_client
        )
        
        validator = AssistantAgent(
            "Validator", 
            system_message=validator_prompt, 
            model_client=model_client
        )
        
        agents = [entity_extractor, jd_summarizer, validator]
        
        # Create termination condition - looking for complete status
        termination = TextMentionTermination('"status": "complete"')
        
        # Create team with RoundRobinGroupChat (maintains original flow)
        team = RoundRobinGroupChat(
            agents, 
            termination_condition=termination, 
            max_turns=6
        )
        
        # Run the chat
        result = await Console(team.run_stream(
            task=f"You will be given a job description file in text format you have to parse it through multiple agents and provide me the final json response as output, here is the job description text --> {text}."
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
            parsing_result = {
                "result": response,
                "completed_at": datetime.datetime.now(),
                "cache_key": cache_key
            }
            # print(parsing_result)
            # print(response)
            # print(result)
            # Cache the result for future use
            if use_cache:
                try:
                    cache_store.set(cache_key, parsing_result)
                    print(f"Cached JD parsing result: {cache_key[:8]}...")
                except Exception as e:
                    print(f"Cache write error: {e}")
            
            return parsing_result
        
        return {"error": "JD Parsing Failed"}
        
    except Exception as e:
        print(f"Error in JD parsing: {e}")
        return {"error": str(e)}
        
    finally:
        try:
            if hasattr(model_client, 'close'):
                await model_client.close()
        except:
            pass

async def jd_parsing(jd_text: str, use_cache: bool = True) -> Dict:
    """Async version of JD parsing with caching"""
    
    try:
        response = await agentic_parser(jd_text, use_cache)
        
        if "error" in response:
            return {"error": response["error"]}
        
        return response
        
    except Exception as e:
        print(f"Error in JD parsing: {e}")
        return {"error": str(e)}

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
