import json
import logging
import time
import openai
from bson import ObjectId 
from datetime import datetime
from typing import Dict
from autogen import AssistantAgent, UserProxyAgent, GroupChat, GroupChatManager
from config import Config
from templates import (
    skill_format, experience_format, education_format,
    certification_format, location_format, availability_format, cultural_format
)

logger = logging.getLogger("evaluator")

def create_evaluation_agents() -> list:
    """Create specialized evaluation agents in a specific sequence"""
    return [
        # Skill Evaluation Agent (First)
        AssistantAgent(
            name="Skill_Evaluator",
            system_message=f"""You are FIRST agent. Analyze skills match between JD and resume.
            Respond STRICTLY in this format:
            {skill_format}
            RULES:
            1. Score objectively based on exact matches
            2. Pass to Experience_Evaluator next""",
            llm_config=get_llm_config(),
            max_consecutive_auto_reply=1
        ),
        
        # Experience Evaluation Agent (Second)
        AssistantAgent(
            name="Experience_Evaluator",
            system_message=f"""You are SECOND agent. Evaluate experience alignment.
            Respond STRICTLY in this format:
            {experience_format}
            RULES:
            1. Compare years and relevance
            2. Pass to Education_Evaluator next""",
            llm_config=get_llm_config(),
            max_consecutive_auto_reply=1
        ),
        
        # Education Evaluation Agent (Third)
        AssistantAgent(
            name="Education_Evaluator",
            system_message=f"""You are THIRD agent. Evaluate education details.
            Respond STRICTLY in this format:
            {education_format}
            RULES:
            1. Check degree level and field match
            2. Pass to Certification_Evaluator next""",
            llm_config=get_llm_config(),
            max_consecutive_auto_reply=1
        ),
        
        # Certification Evaluation Agent (Fourth)
        AssistantAgent(
            name="Certification_Evaluator",
            system_message=f"""You are FOURTH agent. Score certifications.
            Respond STRICTLY in this format:
            {certification_format}
            RULES:
            1. Verify required certifications
            2. Pass to Location_Evaluator next""",
            llm_config=get_llm_config(),
            max_consecutive_auto_reply=1
        ),
        
        # Location Evaluation Agent (Fifth)
        AssistantAgent(
            name="Location_Evaluator",
            system_message=f"""You are FIFTH agent. Assess location preferences.
            Respond STRICTLY in this format:
            {location_format}
            RULES:
            1. Check remote/onsite compatibility
            2. Pass to Availability_Evaluator next""",
            llm_config=get_llm_config(),
            max_consecutive_auto_reply=1
        ),
        
        # Availability Evaluation Agent (Sixth)
        AssistantAgent(
            name="Availability_Evaluator",
            system_message=f"""You are SIXTH agent. Evaluate availability.
            Respond STRICTLY in this format:
            {availability_format}
            RULES:
            1. Check notice period alignment
            2. Pass to Cultural_Fit_Evaluator next""",
            llm_config=get_llm_config(),
            max_consecutive_auto_reply=1
        ),
        
        # Cultural Fit Evaluation Agent (Seventh)
        AssistantAgent(
            name="Cultural_Fit_Evaluator",
            system_message=f"""You are SEVENTH agent. Judge cultural fit.
            Respond STRICTLY in this format:
            {cultural_format}
            RULES:
            1. Assess soft skills and values
            2. Pass to Results_Compiler next""",
            llm_config=get_llm_config(),
            max_consecutive_auto_reply=1
        ),
        
        # Results Compiler Agent (Final)
        AssistantAgent(
            name="Results_Compiler",
            system_message=f"""You are FINAL agent. Compile all evaluation results.
            Respond STRICTLY in this format:
            {{
                "status": "COMPLETE",
                "scores": {{
                    "skill_matching": 0-100,
                    "experience_matching": 0-100,
                    "education_matching": 0-100,
                    "certification_matching": 0-100,
                    "location_preference": 0-100,
                    "availability": 0-100,
                    "cultural_fit": 0-100
                }},
                "breakdown": {{
                    "skill_matching": {{ /* detailed breakdown */ }},
                    "experience_matching": {{ /* detailed breakdown */ }},
                    /* ... other categories ... */
                }},
                "composite_score": 0-100
            }}
            RULES:
            1. MUST include all evaluation categories
            2. MUST include "status": "COMPLETE"
            3. Calculate weighted composite score""",
            llm_config=get_llm_config(),
            max_consecutive_auto_reply=1
        )
    ]

def get_llm_config():
    return {
        "config_list": [{
            "model": Config.MODEL_NAME,
            "api_key": Config.OPENAI_API_KEY,
            "base_url": None
        }],
        "timeout": Config.TIMEOUT,
        "temperature": Config.TEMPERATURE,
        "max_tokens": Config.MAX_TOKENS,
        "cache_seed": 42
    }


def safe_initiate_chat(user_proxy, manager, message, max_retries=3, delay=2):
    for attempt in range(max_retries):
        try:
            return user_proxy.initiate_chat(
                manager,
                message=message,
                clear_history=True
            )
        except (openai.error.APIConnectionError, openai.error.Timeout, ConnectionError) as e:
            logger.warning(f"[Attempt {attempt+1}] OpenAI chat initiation failed: {e}")
            time.sleep(delay * (2 ** attempt))  # exponential backoff
    raise RuntimeError("OpenAI chat initiation failed after retries.")


def score_candidate(jd: Dict, resume: Dict, MATCHING_CONFIG: Dict, candidate_id: str = None) -> Dict:
    """Enhanced candidate scoring with sequenced agents"""
    try:
        logger.info(f"Starting evaluation for candidate {candidate_id}")

        agents = create_evaluation_agents()

        group_chat = GroupChat(
            agents=agents,
            messages=[],
            max_round=len(agents) + 5,
            speaker_selection_method="round_robin",
            allow_repeat_speaker=False
        )

        manager = GroupChatManager(
            groupchat=group_chat,
            llm_config=get_llm_config(),
            is_termination_msg=lambda x: (
                isinstance(x, dict) and 
                x.get("content", "").find('"status": "COMPLETE"') != -1
            )
        )

        user_proxy = UserProxyAgent(
            "scoring_proxy",
            human_input_mode="NEVER",
            max_consecutive_auto_reply=0
        )

        def sanitize_json(obj):
            if isinstance(obj, dict):
                return {k: sanitize_json(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [sanitize_json(i) for i in obj]
            elif isinstance(obj, ObjectId):
                return str(obj)
            elif isinstance(obj, datetime):
                return obj.isoformat()
            return obj

        full_input = {
            "job_description": sanitize_json(jd),
            "resume": sanitize_json(resume),
            "config": {
                "rules": MATCHING_CONFIG.get("parameters", {}),
                "weights": MATCHING_CONFIG.get("weights", {}),
                "thresholds": MATCHING_CONFIG.get("thresholds", {})
            }
        }

        safe_initiate_chat(user_proxy, manager, json.dumps(full_input))

        final_result = {
            "scores": {},
            "breakdown": {},
            "composite_score": 0,
            "status": "ERROR"
        }

        if not group_chat.messages:
            logger.warning(f"No messages returned from group chat for candidate {candidate_id}")
            return final_result

        for msg in reversed(group_chat.messages):
            if msg.get("name") == "Results_Compiler":
                try:
                    content = msg.get("content", "")
                    if '"status": "COMPLETE"' in content:
                        json_str = ""
                        if "```json" in content:
                            json_str = content.split("```json")[1].split("```")[0].strip()
                        elif "```" in content:
                            json_str = content.split("```")[1].split("```")[0].strip()
                        else:
                            json_str = content.strip()

                        if json_str:
                            result = json.loads(json_str)
                            if isinstance(result, dict):
                                final_result.update({
                                    "scores": result.get("scores", {}),
                                    "breakdown": result.get("breakdown", {}),
                                    "composite_score": result.get("composite_score", 0),
                                    "status": "COMPLETE"
                                })
                                break
                except (json.JSONDecodeError, IndexError, KeyError, AttributeError) as e:
                    logger.error(f"Error parsing results for candidate {candidate_id}: {str(e)}")
                    continue

        # Fallback composite score calculation
        if final_result["status"] == "COMPLETE" and not final_result.get("composite_score"):
            weights = MATCHING_CONFIG.get("weights", {})
            scores = final_result.get("scores", {})
            final_result["composite_score"] = sum(
                scores.get(k, 0) * weights.get(k, 0)
                for k in scores
            )

        logger.info(f"Completed evaluation for candidate {candidate_id}")
        return final_result

    except Exception as e:
        import traceback
        logger.error(f"Critical error evaluating candidate {candidate_id}: {str(e)}\n{traceback.format_exc()}")
        return {
            "scores": {},
            "breakdown": {},
            "composite_score": 0,
            "status": "ERROR",
            "error": str(e)
        }

def calculate_weighted_score(scores: Dict, MATCHING_CONFIG: Dict) -> float:
    """Calculate weighted composite score"""
    return sum(
        scores.get(k, 0) * MATCHING_CONFIG["weights"].get(k, 0)
        for k in scores
    )

def save_match_results(jd_id: str, rankings: list, matches_collection) -> str:
    """Save matching results to database"""
    from datetime import datetime
    import numpy as np

    result = matches_collection.insert_one({
        "jd_id": jd_id,
        "rankings": rankings,
        "created_at": datetime.now(),
        "stats": {
            "top_score": rankings[0]["composite_score"] if rankings else 0,
            "average_score": np.mean([r["composite_score"] for r in rankings]) if rankings else 0,
            "candidate_count": len(rankings)
        }
    })
    return str(result.inserted_id)