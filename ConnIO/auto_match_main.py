# from autogen import AssistantAgent, UserProxyAgent, GroupChat, GroupChatManager
# from pymongo import MongoClient
# import requests
# import os
# from dotenv import load_dotenv

# load_dotenv()

# # --- Constants ---
# MONGO_URI = "mongodb://localhost:27017/"  # Update with your MongoDB URI
# DB_NAME = "automation_db"
# COLLECTION_NAME = "webhook_flows"
# FLOW_ID = "68105af4febe298ee46fe253"
# OPENAI_CONFIG = {"model": "gpt-4", "api_key": os.getenv("OPENAI_API_KEY")}  

# # --- Step 1: Fetch API URL from MongoDB ---
# def get_api_url_from_mongodb():
#     client = MongoClient(MONGO_URI)
#     db = client[DB_NAME]
#     collection = db[COLLECTION_NAME]
#     document = collection.find_one()  # Get first document
#     return document["link"] if document else None  # Changed from "api_url" to "link"

# # --- Step 2: Fetch LIVE Data from API ---
# def fetch_live_data(api_url):
#     try:
#         response = requests.get(api_url)
#         response.raise_for_status()
#         return response.json()
#     except Exception as e:
#         print(f"Failed to fetch data from API: {e}")
#         return None

# # --- Step 3: Initialize GroupChat Agents ---
# def initialize_agents():
#     # Agent 1: Matcher (Proposes matches)
#     matcher = AssistantAgent(
#         name="Matcher",
#         system_message="""
#         You match candidates to interviewers based on:
#         1. Skill overlap (at least one common skill).
#         2. Timezone alignment.
#         3. Interviewer availability ('available': true).
#         Format proposals as:
#         "MATCH: [Candidate Name] → [Interviewer Name] (Skills: [X, Y], Timezone: [Z])"
#         """,
#         llm_config={"config_list": [OPENAI_CONFIG]}
#     )

#     # Agent 2: Validator (Checks conflicts)
#     validator = AssistantAgent(
#         name="Validator",
#         system_message="""
#         You validate matches proposed by Matcher. Check:
#         1. Timezone mismatch.
#         2. Interviewer availability.
#         Reply "VALID" or "INVALID" with a reason.
#         """,
#         llm_config={"config_list": [OPENAI_CONFIG]}
#     )

#     # Agent 3: HR (Human approval)
#     hr = UserProxyAgent(
#         name="HR",
#         human_input_mode="ALWAYS",  # Requires manual input
#         code_execution_config=False
#     )

#     # GroupChat Setup
#     groupchat = GroupChat(
#         agents=[matcher, validator, hr],
#         messages=[],
#         max_round=12  # Limit conversation rounds
#     )
#     manager = GroupChatManager(groupchat=groupchat)
#     return manager, hr

# # --- Step 4: Run Workflow ---
# def run_interview_matching():
#     # 1. Get API URL from MongoDB
#     api_url = get_api_url_from_mongodb()
#     print(f"Using API URL: {api_url}")  # Debug output
#     if not api_url:
#         print("Error: No link found in MongoDB.")
#         return

#     # 2. Fetch LIVE data from API
#     data = fetch_live_data(api_url)
#     if not data:
#         return

#     # Transform reqres.in data to our expected format
#     candidates = [{"name": user["first_name"] + " " + user["last_name"], 
#                   "skills": ["Python"],  # Mock skills
#                   "timezone": "UTC"} for user in data["data"]]
    
#     interviewers = [{"name": "Interviewer " + str(i), 
#                     "skills": ["Python", "JavaScript"],
#                     "available": True,
#                     "timezone": "UTC"} for i in range(1, 4)]

#     # 3. Initialize GroupChat
#     manager, hr = initialize_agents()

#     # 4. Start matching process
#     hr.initiate_chat(
#         manager,
#         message=f"""
#         **Candidate Matching Session**
        
#         Candidates: {candidates}
#         Interviewers: {interviewers}
        
#         Begin proposing matches one by one.
#         """
#     )

# if __name__ == "__main__":
#     run_interview_matching()

from autogen import AssistantAgent, UserProxyAgent, GroupChat, GroupChatManager
from pymongo import MongoClient
import requests
import os
from dotenv import load_dotenv

load_dotenv()

# --- Constants ---
MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "automation_db"
COLLECTION_NAME = "webhook_flows"
OPENAI_CONFIG = {"model": "gpt-4", "api_key": os.getenv("OPENAI_API_KEY")}

# --- Fetch API URL from MongoDB ---
def get_api_url_from_mongodb():
    client = MongoClient(MONGO_URI)
    db = client[DB_NAME]
    collection = db[COLLECTION_NAME]
    document = collection.find_one()
    return document["link"] if document else None

# --- Fetch and Transform API Data ---
def fetch_and_transform_data(api_url):
    try:
        response = requests.get(api_url)
        response.raise_for_status()
        api_data = response.json()
        
        # Transform candidates from API data
        candidates = [{
            "id": user["id"],
            "name": f"{user['first_name']} {user['last_name']}",
            "email": user["email"],
            "skills": ["Python", "JavaScript"],  # Mock skills for testing
            "timezone": "UTC",  # Mock timezone
            "role": "Developer"  # Mock role
        } for user in api_data["data"]]
        
        # Create mock interviewers
        interviewers = [{
            "id": i,
            "name": f"Interviewer {i}",
            "skills": ["Python", "JavaScript", "Cloud"],
            "available": True,
            "timezone": "UTC",
            "max_interviews": 3
        } for i in range(1, 5)]
        
        return {
            "candidates": candidates,
            "interviewers": interviewers,
            "api_metadata": {  # Preserve original API metadata
                "page": api_data.get("page"),
                "total": api_data.get("total")
            }
        }
    except Exception as e:
        print(f"API Error: {e}")
        return None

# --- Initialize Agents ---
def initialize_agents():
    # Agent 1: Matcher
    matcher = AssistantAgent(
        name="Matcher",
        system_message="""
        Match candidates to interviewers using:
        1. At least 2 common skills
        2. Matching timezone
        3. Interviewer availability
        Format: "MATCH: [Candidate Name] → [Interviewer Name] (Common Skills: [X, Y])"
        Include email addresses for contact.
        """,
        llm_config={"config_list": [OPENAI_CONFIG]}
    )

    # Agent 2: Validator
    validator = AssistantAgent(
        name="Validator",
        system_message="""
        Validate matches by checking:
        1. Minimum 2 shared skills
        2. Timezone alignment
        3. Interviewer availability
        Reply "VALID: [Reason]" or "INVALID: [Reason]"
        """,
        llm_config={"config_list": [OPENAI_CONFIG]}
    )

    # Agent 3: HR
    hr = UserProxyAgent(
        name="HR",
        human_input_mode="ALWAYS",
        code_execution_config=False
    )

    # GroupChat Setup
    groupchat = GroupChat(
        agents=[matcher, validator, hr],
        messages=[],
        max_round=12
    )
    manager = GroupChatManager(
        groupchat=groupchat,
        llm_config=OPENAI_CONFIG  # This fixes the error
    )
    
    return manager, hr


# --- Main Workflow ---
def run_interview_matching():
    # 1. Get API URL
    api_url = get_api_url_from_mongodb()
    print(f"Using API endpoint: {api_url}")
    
    if not api_url:
        print("Error: No API link found in MongoDB")
        return

    # 2. Fetch and transform data
    data = fetch_and_transform_data(api_url)
    if not data:
        return

    print(f"Found {len(data['candidates'])} candidates from API")
    print(f"Using {len(data['interviewers'])} interviewers")

    # 3. Initialize agents
    manager, hr = initialize_agents()

    # 4. Start matching process
    hr.initiate_chat(
        manager,
        message=f"""
        **Interview Matching Session**
        
        Candidates: {data['candidates']}
        Interviewers: {data['interviewers']}
        
        Begin matching candidates to interviewers.
        """
    )

if __name__ == "__main__":
    run_interview_matching()