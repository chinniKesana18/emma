from autogen import AssistantAgent,ConversableAgent
from tools.schemas import jd_keys
from dotenv import load_dotenv
from os import getenv
from prompts.jd_prompts import *

load_dotenv()

model = getenv("MODEL")

required_fields = jd_keys["required"]
optional_fields = jd_keys["optional"]
reference_keywords = jd_keys["field_descriptions"]

user_proxy = ConversableAgent(
    name="User_Proxy",
    llm_config=False,
    human_input_mode="NEVER",
    code_execution_config={
        "work_dir": "coding",
        "use_docker": False,
    },
)

entity_extractor = AssistantAgent(
    name="entity_extractor",
    system_message=entity_extractor,
    llm_config={"config_list": [{"model": model}]},
    human_input_mode="NEVER",
)

jd_summarizer = AssistantAgent(
    name="jd_summarizer",
    system_message=summarizer,
    llm_config={"config_list": [{"model":model}]},
    human_input_mode="NEVER"
)

validator = AssistantAgent(
    name="validator",
    system_message=validator,
    llm_config={"config_list": [{"model": model}]},
    human_input_mode="NEVER"
)
