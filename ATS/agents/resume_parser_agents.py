from autogen import AssistantAgent,ConversableAgent
from tools.schemas import resume_keys
from dotenv import load_dotenv
from os import getenv
from prompts.resume_parser_prompts import *

load_dotenv()

model = getenv("MODEL")
silent_msg = False


user_proxy = ConversableAgent(
    name="User_Proxy",
    llm_config=False,
    human_input_mode="NEVER",
    code_execution_config={
        "work_dir": "coding",
        "use_docker": False,
    },
    silent=silent_msg
)

entity_extractor = AssistantAgent(
    name="entity_extractor",
    system_message=entity_extractor,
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

