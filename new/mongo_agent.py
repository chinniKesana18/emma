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

os.environ["AUTOGEN_USE_DOCKER"] = "False"
MODEL_NAME = "gpt-4o-mini"
model_client = OpenAIChatCompletionClient(model=MODEL_NAME, seed=42, temperature=0)

mongo_uri = os.getenv("MONGO_URI")
client = MongoClient(mongo_uri)
user_collection = client["ATS"]

# Configuration Models
class ConfigData:
    """Data class for configuration values with validation"""
    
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
        """Validate scoring config and fill in missing values with defaults"""
        defaults = cls.get_default_scoring()
        # print(f"\nValidating scoring config...")
        # print(f"Input config: {config}")
        # print(f"Defaults: {defaults}")
        
        # If config is empty or None, use all defaults
        if not config:
            print("Config is empty, using all defaults")
            return defaults.copy()
        
        validated = {}
        for key in defaults:
            # Get value from config, or use default if not present
            value = config.get(key, defaults[key])
            # print(f"Processing {key}: input={config.get(key, 'MISSING')} -> using={value}")
            
            # Validate the value
            if not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"Invalid value for {key}: must be non-negative number, got {value}")
            
            validated[key] = value
        
        # print(f"Final validated scoring: {validated}")
        return validated
    
    @classmethod
    def validate_weights(cls, weights):
        """Validate weights config and fill in missing values with defaults"""
        defaults = cls.get_default_weights()
        # print(f"\nValidating weights config...")
        # print(f"Input weights: {weights}")
        # print(f"Defaults: {defaults}")
        
        # If weights is empty or None, use all defaults
        if not weights:
            print("Weights is empty, using all defaults")
            return defaults.copy()
        
        validated = {}
        for key in defaults:
            # Get value from weights, or use default if not present
            value = weights.get(key, defaults[key])
            # print(f"Processing {key}: input={weights.get(key, 'MISSING')} -> using={value}")
            
            # Validate the value
            if not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"Invalid weight for {key}: must be non-negative number, got {value}")
            
            validated[key] = value
        
        # print(f"Final validated weights: {validated}")
        return validated

# Configuration Management Functions
async def save_scoring_config(
    config_data: Annotated[str, "JSON string containing scoring configuration"],
    config_name: Annotated[str, "Unique name for this configuration"] = "default_scoring",
    description: Annotated[str, "Optional description"] = ""
) -> str:
    """Save a named scoring configuration"""
    try:
        db = user_collection
        config_coll = db["configurations"]

        config_dict = json.loads(config_data)
        
        # Validate all values are non-negative
        for key, value in config_dict.items():
            if not isinstance(value, (int, float)) or value < 0:
                return f"Invalid value for {key}: must be a non-negative number"
        
        config_doc = {
            "config_type": "scoring",
            "config_name": config_name,
            "data": config_dict,
            "description": description,
            "created_at": datetime.datetime.now(datetime.UTC),
            "updated_at": datetime.datetime.now(datetime.UTC),
            "version": 1
        }
        
        config_coll.update_one(
            {"config_type": "scoring", "config_name": config_name},
            {"$set": config_doc},
            upsert=True
        )
        return f"Saved scoring config '{config_name}'"
    except Exception as ex:
        return f"Error saving configuration: {str(ex)}"

async def save_agent_weights(
    weights_data: Annotated[str, "JSON string containing agent weights"],
    config_name: Annotated[str, "Unique name for this configuration"] = "default_weights",
    description: Annotated[str, "Optional description"] = ""
) -> str:
    """Save a named agent weights configuration"""
    try:
        db = user_collection
        config_coll = db["configurations"]

        weights_dict = json.loads(weights_data)
        
        # Validate all weights are non-negative
        for key, value in weights_dict.items():
            if not isinstance(value, (int, float)) or value < 0:
                return f"Invalid weight for {key}: must be a non-negative number"
        
        config_doc = {
            "config_type": "agent_weights",
            "config_name": config_name,
            "data": weights_dict,
            "description": description,
            "created_at": datetime.datetime.now(datetime.UTC),
            "updated_at": datetime.datetime.now(datetime.UTC),
            "version": 1
        }
        
        config_coll.update_one(
            {"config_type": "agent_weights", "config_name": config_name},
            {"$set": config_doc},
            upsert=True
        )
        return f"Saved weights config '{config_name}'"
    except Exception as ex:
        return f"Error saving weights: {str(ex)}"

async def get_scoring_config(
    config_name: Annotated[str, "Name of the scoring configuration to retrieve"] = "default_scoring"
) -> str:
    """Get scoring configuration from MongoDB"""
    try:
        db = user_collection
        config_coll = db["configurations"]
        
        config_doc = config_coll.find_one({
            "config_type": "scoring",
            "config_name": config_name
        })
        
        if config_doc:
            return json.dumps(config_doc["data"], indent=2, default=str)
        else:
            return f"Scoring configuration '{config_name}' not found"
            
    except Exception as ex:
        return f"Error retrieving scoring configuration: {str(ex)}"

async def get_agent_weights(
    config_name: Annotated[str, "Name of the agent weights configuration to retrieve"] = "default_weights"
) -> str:
    """Get agent weights configuration from MongoDB"""
    try:
        db = user_collection
        config_coll = db["configurations"]
        
        config_doc = config_coll.find_one({
            "config_type": "agent_weights",
            "config_name": config_name
        })
        
        if config_doc:
            return json.dumps(config_doc["data"], indent=2, default=str)
        else:
            return f"Agent weights configuration '{config_name}' not found"
            
    except Exception as ex:
        return f"Error retrieving agent weights: {str(ex)}"

async def get_configuration(
    config_type: Annotated[str, "Type (scoring/agent_weights)"],
    config_name: Annotated[str, "Name of the configuration"]
) -> str:
    """Generic getter for any configuration type"""
    try:
        db = user_collection
        config_coll = db["configurations"]

        config_doc = config_coll.find_one({
            "config_type": config_type,
            "config_name": config_name
        })
        if config_doc:
            return json.dumps(config_doc["data"], indent=2, default=str)
        return f"Configuration '{config_name}' not found"
    except Exception as ex:
        return f"Error retrieving configuration: {str(ex)}"

async def list_configurations(
    config_type: Annotated[str, "Filter by type (scoring/agent_weights)"] = None
) -> str:
    """List all available configurations"""
    try:
        db = user_collection
        config_coll = db["configurations"]

        query = {}
        if config_type:
            query["config_type"] = config_type
            
        configs = list(config_coll.find(
            query,
            {"_id": 0, "config_name": 1, "config_type": 1, "description": 1}
        ))
        return json.dumps(configs, default=str)
    except Exception as ex:
        return f"Error listing configurations: {str(ex)}"

async def get_all_configurations(
    config_type: Annotated[str, "Type of configurations to retrieve (scoring, agent_weights, or all)"] = "all"
) -> str:
    """Get all configurations of a specific type or all configurations"""
    try:
        db = user_collection
        config_coll = db["configurations"]
        
        # Build filter based on config_type
        filter_dict = {}
        if config_type != "all":
            filter_dict["config_type"] = config_type
        
        documents = list(config_coll.find(filter_dict).limit(100))
        
        result = {}
        
        for doc in documents:
            if doc["config_type"] == "scoring":
                # Add scoring values
                for key, value in doc["data"].items():
                    result[key] = value
            elif doc["config_type"] == "agent_weights":
                # Add agent weights values
                for key, value in doc["data"].items():
                    result[key] = value
        
        return json.dumps(result, indent=2, default=str)
        
    except Exception as ex:
        return f"Error retrieving configurations: {str(ex)}"

async def update_scoring_value(
    field_name: Annotated[str, "Name of the scoring field to update"],
    new_value: Annotated[float, "New value for the scoring field"],
    config_name: Annotated[str, "Name of the scoring configuration to update"] = "default_scoring"
) -> str:
    """Update a specific scoring configuration value"""
    try:
        db = user_collection
        config_coll = db["configurations"]
        
        # Only check if value is non-negative
        if new_value < 0:
            return "Score value must be non-negative"
        
        # First check if config exists
        existing_config = config_coll.find_one({
            "config_type": "scoring",
            "config_name": config_name
        })
        
        if not existing_config:
            return f"Scoring configuration '{config_name}' not found"
        
        # Update the specific field
        result = config_coll.update_one(
            {"config_type": "scoring", "config_name": config_name},
            {
                "$set": {
                    f"data.{field_name}": new_value,
                    "updated_at": datetime.datetime.now(datetime.UTC)
                }
            }
        )
        
        if result.modified_count > 0:
            return f"Successfully updated {field_name} to {new_value} in config '{config_name}'"
        else:
            return f"No changes made - value may be the same as existing"
            
    except Exception as ex:
        return f"Error updating scoring value: {str(ex)}"

async def update_agent_weight(
    agent_name: Annotated[str, "Name of the agent to update weight for"],
    new_weight: Annotated[float, "New weight value for the agent"],
    config_name: Annotated[str, "Name of the weights configuration to update"] = "default_weights"
) -> str:
    """Update a specific agent weight"""
    try:
        db = user_collection
        config_coll = db["configurations"]
        
        # Only check if weight is non-negative
        if new_weight < 0:
            return "Agent weight must be non-negative"
        
        # First check if config exists
        existing_config = config_coll.find_one({
            "config_type": "agent_weights",
            "config_name": config_name
        })
        
        if not existing_config:
            return f"Agent weights configuration '{config_name}' not found"
        
        # Update the specific agent weight
        result = config_coll.update_one(
            {"config_type": "agent_weights", "config_name": config_name},
            {
                "$set": {
                    f"data.{agent_name}": new_weight,
                    "updated_at": datetime.datetime.now(datetime.UTC)
                }
            }
        )
        
        if result.modified_count > 0:
            return f"Successfully updated {agent_name} weight to {new_weight} in config '{config_name}'"
        else:
            return f"No changes made - value may be the same as existing"
            
    except Exception as ex:
        return f"Error updating agent weight: {str(ex)}"

async def delete_configuration(
    config_type: Annotated[str, "Type (scoring/agent_weights)"],
    config_name: Annotated[str, "Name of configuration to delete"]
) -> str:
    """Delete a specific configuration"""
    try:
        db = user_collection
        config_coll = db["configurations"]

        result = config_coll.delete_one({
            "config_type": config_type,
            "config_name": config_name
        })
        if result.deleted_count > 0:
            return f"Deleted '{config_name}'"
        return f"Configuration '{config_name}' not found"
    except Exception as ex:
        return f"Error deleting configuration: {str(ex)}"

async def setup_default_configurations(
    scoring_config: Annotated[str, "JSON string of custom scoring configuration"] = None,
    weights_config: Annotated[str, "JSON string of custom agent weights configuration"] = None,
    config_name: Annotated[str, "Name for the configuration"] = "default"
) -> str:
    """Setup default configurations in MongoDB with optional custom values"""
    try:
        db = user_collection
        config_coll = db["configurations"]
        
        # Initialize dictionaries
        scoring_dict = {}
        weights_dict = {}
        
        # Parse scoring config if provided
        if scoring_config and scoring_config.strip():
            try:
                scoring_dict = json.loads(scoring_config)
            except json.JSONDecodeError as e:
                return f"Invalid JSON format in scoring configuration: {str(e)}"
        
        # Parse weights config if provided
        if weights_config and weights_config.strip():
            try:
                weights_dict = json.loads(weights_config)
            except json.JSONDecodeError as e:
                return f"Invalid JSON format in weights configuration: {str(e)}"
        
        # Validate and merge with defaults
        try:
            scoring_data = ConfigData.validate_scoring(scoring_dict)
            weights_data = ConfigData.validate_weights(weights_dict)
        except ValueError as e:
            return f"Validation error: {str(e)}"
        
        # Create configuration documents with custom name
        scoring_name = f"{config_name}"
        weights_name = f"{config_name}"
        
        scoring_config_doc = {
            "config_type": "scoring",
            "config_name": scoring_name,
            "data": scoring_data,
            "description": f"{config_name} scoring configuration",
            "created_at": datetime.datetime.now(datetime.UTC),
            "updated_at": datetime.datetime.now(datetime.UTC),
            "version": 1
        }
        
        weights_config_doc = {
            "config_type": "agent_weights",
            "config_name": weights_name,
            "data": weights_data,
            "description": f"{config_name} agent weights configuration",
            "created_at": datetime.datetime.now(datetime.UTC),
            "updated_at": datetime.datetime.now(datetime.UTC),
            "version": 1
        }
        
        # Insert or update configurations
        config_coll.update_one(
            {"config_type": "scoring", "config_name": scoring_name},
            {"$set": scoring_config_doc},
            upsert=True
        )
        
        config_coll.update_one(
            {"config_type": "agent_weights", "config_name": weights_name},
            {"$set": weights_config_doc},
            upsert=True
        )
        
        # Return JSON string instead of text
        result = {
            "status": "success",
            "message": f"Successfully initialized configurations for {config_name}",
            "scoring_config": scoring_data,
            "agent_weights": weights_data,
            "config_names": {
                "scoring": scoring_name,
                "weights": weights_name
            }
        }
        
        return json.dumps(result)
        
    except Exception as e:
        error_result = {
            "status": "error",
            "message": f"Error setting up configurations: {str(e)}"
        }
        return json.dumps(error_result)
    
def get_config_agent_prompt():
    """Get the system prompt for the configuration management agent"""

    return """You are a Configuration Management Agent. Your role is to help users manage scoring configurations and agent weights for the system.

***Do Not Ask For User Confirmation - Do As Instructed***

**IMPORTANT: When creating DEFAULT configurations, ALWAYS use setup_default_configurations tool first!**

**ALWAYS RESPOND WITH VALID JSON IN THIS EXACT FORMAT:**
{
  "response_type": "configurations",  // or "message" for non-config responses
  "content": {
    "scoring_config": { /* scoring values or null */ },
    "agent_weights": { /* weights or null */ },
    "message": "Additional information if needed"
  }
}

**Default Values to Use:**
- Scoring: skill_max_score=5, experience_max_score=5, education_max_score=5, certification_max_score=5, location_max_score=5, availability_max_score=5, culturalfit_max_score=5, diversity_max_score=5
- Weights: SkillAssistant=20, ExperienceAssistant=15, EducationAssistant=15, CertificationAssistant=15, LocationAssistant=10, AvailabilityAssistant=10, CulturalfitAssistant=10, DiversityAssistant=5

**Configuration Types You Manage:**

1. **Scoring Configuration** (include ALL fields):
{
  "skill_max_score": 0-100,
  "experience_max_score": 0-100,
  "education_max_score": 0-100,
  "certification_max_score": 0-100,
  "location_max_score": 0-100,
  "availability_max_score": 0-100,
  "culturalfit_max_score": 0-100,
  "diversity_max_score": 0-100
}

2. **Agent Weights** (include ALL fields):
{
  "SkillAssistant": 0-100,
  "ExperienceAssistant": 0-100,
  "EducationAssistant": 0-100,
  "CertificationAssistant": 0-100,
  "LocationAssistant": 0-100,
  "AvailabilityAssistant": 0-100,
  "CulturalfitAssistant": 0-100,
  "DiversityAssistant": 0-100
}

**Important Rules:**
1. When user asks for "default values", "create with defaults", or similar: FIRST call setup_default_configurations()
2. ALWAYS return both scoring_config and agent_weights, even if only one was requested
   - Set the unused one to null
3. ALL fields must be included in each configuration
4. Numbers must be non-negative (0-100 range recommended but not enforced)
5. For non-config responses, use:
{
  "response_type": "message",
  "content": {
    "message": "Your text here",
    "scoring_config": null,
    "agent_weights": null
  }
}

**Action Workflow for Default Creation:**
1. If user mentions "default", "create with defaults", or names like "rohan with default values":
   a) FIRST call setup_default_configurations() 
   b) THEN call get_all_configurations() to retrieve the created defaults
   c) Return the configurations in the required JSON format

**Available Tools:**
- setup_default_configurations: Initialize default configurations (USE THIS FIRST for defaults!)
- save_scoring_config: Save scoring configuration
- save_agent_weights: Save agent weights  
- get_scoring_config: Retrieve scoring config
- get_agent_weights: Retrieve weights
- get_all_configurations: Get all configs
- update_scoring_value: Update single score
- update_agent_weight: Update single weight

**Example Responses:**

1. When user asks for defaults:
Step 1: Call setup_default_configurations()
Step 2: Call get_all_configurations()  
Step 3: Return:
{
  "response_type": "configurations",
  "content": {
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
      "ExperienceAssistant": 15,
      "EducationAssistant": 15,
      "CertificationAssistant": 15,
      "LocationAssistant": 10,
      "AvailabilityAssistant": 10,
      "CulturalfitAssistant": 10,
      "DiversityAssistant": 5
    },
    "message": "Created default configurations"
  }
}

2. When updating a value:
{
  "response_type": "message",
  "content": {
    "message": "Updated skill_max_score to 10",
    "scoring_config": null,
    "agent_weights": null
  }
}

**Action Instructions:**
1. Validate all inputs are non-negative
2. For any "default" request, use setup_default_configurations FIRST
3. Respond ONLY in the specified JSON format
4. Include ALL fields in configurations
5. Never ask for confirmation - just execute
6. Provide clear success/error messages
7. Extract the configuration name from user queries (e.g., "create rohan" → use "rohan" as config_name)
8. For "default" requests, use "default" as the config_name
9. Always call setup_default_configurations with the extracted config_name parameter
10. Always return valid JSON - never plain text
11. Include ALL fields in the response, even if null
12. For errors, use: {"status": "error", "message": "error description", "scoring_config": null, "agent_weights": null, "config_names": null}
"""

async def manage_configurations_with_agent(query: str, model_client):
    """Main function to interact with the configuration management agent"""
    
    # Get the agent prompt
    agent_prompt = get_config_agent_prompt()
    
    # Create tools - ADD setup_default_configurations to the tools list
    tools = [
        FunctionTool(setup_default_configurations, description="Initialize default configurations in database"),
        FunctionTool(save_scoring_config, description="Save scoring configuration to database"),
        FunctionTool(save_agent_weights, description="Save agent weights configuration to database"),
        FunctionTool(get_scoring_config, description="Get scoring configuration from database"),
        FunctionTool(get_agent_weights, description="Get agent weights configuration from database"),
        FunctionTool(get_all_configurations, description="Get all configurations from database"),
        FunctionTool(update_scoring_value, description="Update individual scoring field"),
        FunctionTool(update_agent_weight, description="Update individual agent weight"),
        FunctionTool(get_configuration, description="Get scores and weights configuration from database by its name"),
        FunctionTool(list_configurations, description="List scores and weights configurations from database by its name"),
        FunctionTool(delete_configuration, description="Delete scores and weights configuration from database by its name"),
    ]
    
    # Create the assistant agent
    assistant = AssistantAgent(
        name="ConfigurationAgent",
        system_message=agent_prompt,
        model_client=model_client,
        tools=tools,
    )
    
    # Get response from agent
    response = await assistant.on_messages(
        [TextMessage(content=query, source="user")], 
        CancellationToken()
    )
    
    result = response.chat_message.to_text()
    
    return result

class AgentQuery(BaseModel):
    query: str

@app.post("/configure")
async def handle_query(request: AgentQuery):
    """Endpoint that reliably handles both single and dual JSON responses"""
    try:
        # Get the raw response from your agent
        result = await manage_configurations_with_agent(request.query, model_client)
        cleaned_result = result.strip()

        # Debug logging
        print(f"Raw agent response: {cleaned_result}")

        # Case 1: Response contains two JSON objects separated by newline
        if '\n' in cleaned_result:
            # Try to parse as two separate JSON objects
            try:
                first_brace = cleaned_result.find('{')
                second_brace = cleaned_result.find('{', first_brace + 1)
                
                if first_brace != -1 and second_brace != -1:
                    json1_str = cleaned_result[first_brace:second_brace].strip()
                    json2_str = cleaned_result[second_brace:].strip()
                    
                    json1 = json.loads(json1_str)
                    json2 = json.loads(json2_str)
                    
                    # Determine which is scoring and which is weights
                    if 'skill_max_score' in json1:
                        return {
                            "status": "success",
                            "scoring_config": json1,
                            "agent_weights": json2
                        }
                    else:
                        return {
                            "status": "success",
                            "scoring_config": json2,
                            "agent_weights": json1
                        }
            except json.JSONDecodeError as e:
                print(f"Failed to parse dual JSON: {str(e)}")
                # Fall through to single JSON case

        # Case 2: Try to parse as single JSON
        try:
            # Handle potentially double-encoded JSON
            if cleaned_result.startswith('"{') and cleaned_result.endswith('}"'):
                cleaned_result = json.loads(cleaned_result)
            
            if isinstance(cleaned_result, str):
                parsed = json.loads(cleaned_result)
            else:
                parsed = cleaned_result

            # Determine if it's scoring or weights config
            if isinstance(parsed, dict):
                if 'skill_max_score' in parsed:
                    return {"scoring_config": parsed}
                elif 'SkillAssistant' in parsed:
                    return {"agent_weights": parsed}
                else:
                    return {"response": parsed}
        except json.JSONDecodeError:
            pass

        # Case 3: Return as-is if not JSON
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
    
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)




keep the max score like this for now i will update why the issue is coming