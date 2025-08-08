from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.agents import UserProxyAgent
from dotenv import load_dotenv
from os import getenv
from prompts.resume_parser_prompts import *

load_dotenv()

model = getenv("MODEL")
silent_msg = False


user_proxy = UserProxyAgent(
    name="User_Proxy",
    description = "A human user"
)

entity_extractor = AssistantAgent(
    name="entity_extractor",
    system_message=entity_extractor_prompt,
    llm_config={"config_list": [{"model": model}]},
    human_input_mode="NEVER",
    silent=silent_msg
)

summarizer = AssistantAgent(
    name="jd_summarizer",
    system_message=resume_summarizer,
    llm_config={"config_list": [{"model":model}]},
    human_input_mode="NEVER",
    silent=silent_msg
)

validator = AssistantAgent(
    name="validator",
    system_message=resume_validator,
    llm_config={"config_list": [{"model": model}]},
    human_input_mode="NEVER",
    silent=silent_msg
)

