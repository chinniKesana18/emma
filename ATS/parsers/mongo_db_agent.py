import json
import datetime
from autogen_ext.models.openai import OpenAIChatCompletionClient
from autogen_agentchat.agents import AssistantAgent
from autogen_core import CancellationToken
from autogen_agentchat.messages import TextMessage
from autogen_core.tools import FunctionTool
from typing_extensions import Annotated
import os
from pymongo import MongoClient
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()

load_dotenv()

MODEL_NAME = "gpt-4o-mini"
model_client = OpenAIChatCompletionClient(model=MODEL_NAME, seed=42, temperature=0)

mongo_uri = os.getenv("MONGO_URI")
client = MongoClient(mongo_uri)
user_collection = client["ATS"]

class ConfigData:
    @classmethod
    def get_default_scoring(cls):
        return {
            "skill_max_score": 5,
            "experience_max_score": 5,
            "education_max_score": 5,
            "certification_max_score": 5,
            "location_max_score": 5,
            "availability_max_score": 5,
            "culturalfit_max_score": 5,
            "diversity_max_score": 5
        }

    @classmethod
    def get_default_weights(cls):
        return {
            "SkillAssistant": 20,
            "ExperienceAssistant": 15,
            "EducationAssistant": 15,
            "CertificationAssistant": 15,
            "LocationAssistant": 10,
            "AvailabilityAssistant": 10,
            "CulturalfitAssistant": 10,
            "DiversityAssistant": 5
        }

    @classmethod
    def validate_scoring(cls, config):
        defaults = cls.get_default_scoring()
        if not config:
            return defaults.copy()
        validated = {}
        for key in defaults:
            value = config.get(key, defaults[key])
            if not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"Invalid value for {key}: must be non-negative number, got {value}")
            validated[key] = value
        return validated

    @classmethod
    def validate_weights(cls, weights):
        defaults = cls.get_default_weights()
        if not weights:
            return defaults.copy()
        validated = {}
        for key in defaults:
            value = weights.get(key, defaults[key])
            if not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"Invalid weight for {key}: must be non-negative number, got {value}")
            validated[key] = value
        return validated

# ====================== MongoDB Logic (per-user) ==============================

async def save_full_config(
    scoring_data: Annotated[str, "JSON string for scoring configuration"],
    weights_data: Annotated[str, "JSON string for agent weights configuration"],
    config_name: Annotated[str, "Unique name for this configuration"] = "default",
    user_id: Annotated[str, "User ID (required)"] = "",
    description: Annotated[str, "Optional description"] = ""
) -> str:
    """Save or update a full configuration (scoring_config and agent_weights in one record, per user)"""
    try:
        db = user_collection
        config_coll = db["configurations"]

        if not user_id:
            return "user_id is required"

        scoring_dict = json.loads(scoring_data)
        weights_dict = json.loads(weights_data)
        scoring_dict = ConfigData.validate_scoring(scoring_dict)
        weights_dict = ConfigData.validate_weights(weights_dict)

        config_doc = {
            "config_type": "full_configuration",
            "user_id": user_id,
            "config_name": config_name,
            "data": {
                "scoring_config": scoring_dict,
                "agent_weights": weights_dict
            },
            "description": description,
            "created_at": datetime.datetime.now(datetime.UTC),
            "updated_at": datetime.datetime.now(datetime.UTC),
            "version": 1
        }
        config_coll.update_one(
            {"config_type": "full_configuration", "config_name": config_name, "user_id": user_id},
            {"$set": config_doc},
            upsert=True
        )
        return f"Saved configuration '{config_name}' for user '{user_id}'"
    except Exception as ex:
        return f"Error saving configuration: {str(ex)}"

async def get_full_config(
    config_name: Annotated[str, "Name of configuration to retrieve"] = "default",
    user_id: Annotated[str, "User ID (required)"] = ""
) -> str:
    """Retrieve a full configuration (scoring and weights) by config_name for the user"""
    try:
        db = user_collection
        config_coll = db["configurations"]
        config_doc = config_coll.find_one({
            "config_type": "full_configuration",
            "config_name": config_name,
            "user_id": user_id
        })
        if config_doc:
            return json.dumps(config_doc["data"], indent=2, default=str)
        else:
            return f"Configuration '{config_name}' for user '{user_id}' not found"
    except Exception as ex:
        return f"Error retrieving configuration: {str(ex)}"

async def update_scoring_field(
    field_name: Annotated[str, "Scoring config field to update"],
    new_value: Annotated[float, "New value for scoring field"],
    config_name: Annotated[str, "Config name"] = "default",
    user_id: Annotated[str, "User ID (required)"] = ""
) -> str:
    """Update a scoring config field for this user/config_name"""
    try:
        if not user_id:
            return "user_id is required"
        if new_value < 0:
            return "Score value must be non-negative"
        db = user_collection
        config_coll = db["configurations"]
        config_doc = config_coll.find_one({
            "config_type": "full_configuration",
            "config_name": config_name,
            "user_id": user_id
        })
        if not config_doc:
            return f"Configuration '{config_name}' for user '{user_id}' not found"
        result = config_coll.update_one(
            {"config_type": "full_configuration", "config_name": config_name, "user_id": user_id},
            {
                "$set": {
                    f"data.scoring_config.{field_name}": new_value,
                    "updated_at": datetime.datetime.now(datetime.UTC)
                }
            }
        )
        if result.modified_count > 0:
            return f"Successfully updated {field_name} to {new_value} in config '{config_name}' for user '{user_id}'"
        else:
            return f"No changes made - value may be the same as existing"
    except Exception as ex:
        return f"Error updating scoring value: {str(ex)}"

async def update_agent_weight_field(
    agent_name: Annotated[str, "Agent to update weight for"],
    new_weight: Annotated[float, "New weight"],
    config_name: Annotated[str, "Config name"] = "default",
    user_id: Annotated[str, "User ID (required)"] = ""
) -> str:
    """Update an agent weight (for user, config_name)"""
    try:
        if not user_id:
            return "user_id is required"
        if new_weight < 0:
            return "Agent weight must be non-negative"
        db = user_collection
        config_coll = db["configurations"]
        config_doc = config_coll.find_one({
            "config_type": "full_configuration",
            "config_name": config_name,
            "user_id": user_id
        })
        if not config_doc:
            return f"Configuration '{config_name}' for user '{user_id}' not found"
        result = config_coll.update_one(
            {"config_type": "full_configuration", "config_name": config_name, "user_id": user_id},
            {
                "$set": {
                    f"data.agent_weights.{agent_name}": new_weight,
                    "updated_at": datetime.datetime.now(datetime.UTC)
                }
            }
        )
        if result.modified_count > 0:
            return f"Successfully updated {agent_name} weight to {new_weight} in config '{config_name}' for user '{user_id}'"
        else:
            return f"No changes made - value may be the same as existing"
    except Exception as ex:
        return f"Error updating agent weight: {str(ex)}"

async def list_configs(
    user_id: Annotated[str, "User ID (required)"] = ""
) -> str:
    """List all available configurations (full configs only) for this user"""
    try:
        db = user_collection
        config_coll = db["configurations"]
        configs = list(config_coll.find(
            {"config_type": "full_configuration", "user_id": user_id},
            {"_id": 0, "config_name": 1, "description": 1}
        ))
        return json.dumps(configs, default=str)
    except Exception as ex:
        return f"Error listing configurations: {str(ex)}"

async def delete_config(
    config_name: Annotated[str, "Configuration name to delete"],
    user_id: Annotated[str, "User ID (required)"] = ""
) -> str:
    """Delete a configuration for a user by config_name"""
    try:
        db = user_collection
        config_coll = db["configurations"]
        result = config_coll.delete_one({
            "config_type": "full_configuration",
            "config_name": config_name,
            "user_id": user_id
        })
        if result.deleted_count > 0:
            return f"Deleted '{config_name}' for user '{user_id}'"
        return f"Configuration '{config_name}' for user '{user_id}' not found"
    except Exception as ex:
        return f"Error deleting configuration: {str(ex)}"

async def setup_default_configurations(
    scoring_config: Annotated[str, "JSON string of custom scoring configuration"] = None,
    weights_config: Annotated[str, "JSON string of custom agent weights configuration"] = None,
    config_name: Annotated[str, "Name for the configuration"] = "default",
    user_id: Annotated[str, "User ID (required)"] = ""
) -> str:
    """Setup default configuration in MongoDB with optional custom values, per user"""
    try:
        if not user_id:
            return "user_id is required"

        scoring_dict = {}
        weights_dict = {}

        if scoring_config and scoring_config.strip():
            try:
                scoring_dict = json.loads(scoring_config)
            except Exception as e:
                return f"Invalid JSON format in scoring configuration: {str(e)}"
        if weights_config and weights_config.strip():
            try:
                weights_dict = json.loads(weights_config)
            except Exception as e:
                return f"Invalid JSON format in weights configuration: {str(e)}"

        scoring_data = ConfigData.validate_scoring(scoring_dict)
        weights_data = ConfigData.validate_weights(weights_dict)

        config_doc = {
            "config_type": "full_configuration",
            "user_id": user_id,
            "config_name": config_name,
            "data": {
                "scoring_config": scoring_data,
                "agent_weights": weights_data
            },
            "description": f"{config_name} full configuration",
            "created_at": datetime.datetime.now(datetime.UTC),
            "updated_at": datetime.datetime.now(datetime.UTC),
            "version": 1
        }

        db = user_collection
        config_coll = db["configurations"]

        config_coll.update_one(
            {"config_type": "full_configuration", "config_name": config_name, "user_id": user_id},
            {"$set": config_doc},
            upsert=True
        )

        result = {
            "status": "success",
            "message": f"Successfully initialized configuration for {config_name} (user {user_id})",
            "scoring_config": scoring_data,
            "agent_weights": weights_data,
            "config_name": config_name,
            "user_id": user_id
        }

        return json.dumps(result)
    except Exception as e:
        return json.dumps({
            "status": "error",
            "message": f"Error setting up configurations: {str(e)}"
        })

async def get_all_configurations(
    config_name: Annotated[str, "Name of configuration to retrieve"] = "default",
    user_id: Annotated[str, "User ID (required)"] = ""
) -> str:
    """Return a compact JSON with both scoring/weights for a given config_name and user"""
    try:
        db = user_collection
        config_coll = db["configurations"]
        config_doc = config_coll.find_one({
            "config_type": "full_configuration",
            "config_name": config_name,
            "user_id": user_id
        })
        if config_doc:
            return json.dumps(config_doc["data"], indent=2, default=str)
        else:
            return f"Configuration '{config_name}' for user '{user_id}' not found"
    except Exception as ex:
        return f"Error retrieving configuration: {str(ex)}"

# ===================== Agent Prompt (unchanged except user_id note) ==========================

def get_config_agent_prompt():
    return """
You are a Configuration Management Agent. You manage job/scoring configuration and agent weights as a SINGLE configuration record, not two separate ones.
All operations are always on behalf of a user and `user_id` must be present and used in all tool calls.

[...]

**Available Tools:**
- setup_default_configurations: CREATE a configuration for a specific user (MUST pass user_id)
- save_full_config: Save a configuration for a specific user (MUST pass user_id)
- get_full_config: Get a configuration by name for a user (pass user_id)
- get_all_configurations: Get a configuration by name and user (pass user_id)
- update_scoring_field: Update a single scoring value for a user
- update_agent_weight_field: Update a single agent weight for a user
- list_configs: List configuration names for a user
- delete_config: Delete a configuration by config_name and user

...
"""  # (remainder unchanged for brevity)

# ==================== AGENT & FASTAPI LOGIC with user_id support =======================

from functools import partial

async def manage_configurations_with_agent(query: str, user_id: str, model_client):
    agent_prompt = get_config_agent_prompt()
    # Wrappers to inject user_id at the end of every call (for all tools)
    from functools import wraps

    def inject_user_id(tool_func):
        @wraps(tool_func)
        async def wrapper(*args, **kwargs):
            if "user_id" not in kwargs:
                kwargs["user_id"] = user_id
            return await tool_func(*args, **kwargs)
        return wrapper


    # All agent tools wrapped to ensure user_id is always passed
    tools = [
        FunctionTool(inject_user_id(setup_default_configurations), description="Initialize default configuration (single record, per user)."),
        FunctionTool(inject_user_id(save_full_config), description="Save or update a configuration (single record, per user)."),
        FunctionTool(inject_user_id(get_full_config), description="Retrieve full configuration by name, per user."),
        FunctionTool(inject_user_id(get_all_configurations), description="Retrieve full configuration by name, compact, per user."),
        FunctionTool(inject_user_id(update_scoring_field), description="Update a single scoring field for a user."),
        FunctionTool(inject_user_id(update_agent_weight_field), description="Update a single agent weight for a user."),
        FunctionTool(inject_user_id(list_configs), description="List all named configurations for a user."),
        FunctionTool(inject_user_id(delete_config), description="Delete a configuration by config_name for a user."),
    ]
    assistant = AssistantAgent(
        name="ConfigurationAgent",
        system_message=agent_prompt,
        model_client=model_client,
        tools=tools,
    )
    response = await assistant.on_messages(
        [TextMessage(content=query, source="user")],
        CancellationToken()
    )
    result = response.chat_message.to_text()
    return result

class AgentQuery(BaseModel):
    query: str
    user_id: str

async def handle_query(query: str, user_id: str):
    if not user_id:
        raise HTTPException(status_code=422, detail="user_id is required")
    print("query",query)
    print("user_id",user_id)
    
    try:
        result = await manage_configurations_with_agent(query, user_id, model_client)
        print("result",result)
        cleaned_result = result.strip()

        try:
            if cleaned_result.startswith('"{') and cleaned_result.endswith('}"'):
                cleaned_result = json.loads(cleaned_result)
            if isinstance(cleaned_result, str):
                parsed = json.loads(cleaned_result)
            else:
                parsed = cleaned_result
            if isinstance(parsed, dict) and "response_type" in parsed:
                return parsed
        except Exception:
            pass  # fallback
        return {"response": cleaned_result}
    except Exception as e:
        print(f"Error in handle_query: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail={
                "error": str(e),
                "type": type(e).__name__,
                "status": "error"
            }
        )
