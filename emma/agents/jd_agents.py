from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.agents import UserProxyAgent
from tools.schemas import jd_keys
from dotenv import load_dotenv
from os import getenv
from prompts.jd_prompts import *

load_dotenv()

model = getenv("MODEL")

user_proxy = UserProxyAgent(
    name="User_Proxy",
    description = "A human user"
)

entity_extractor = AssistantAgent(
    name="entity_extractor",
    system_message=entity_extractor_prompt,
    llm_config={"config_list": [{"model": model}]},
    human_input_mode="NEVER",
)

jd_summarizer = AssistantAgent(
    name="jd_summarizer",
    system_message=summarizer_prompt,
    llm_config={"config_list": [{"model":model}]},
    human_input_mode="NEVER"
)

validator = AssistantAgent(
    name="validator",
    system_message=validator_prompt,
    llm_config={"config_list": [{"model": model}]},
    human_input_mode="NEVER"
)
