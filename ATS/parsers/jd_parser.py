from typing import Dict
import autogen
from fastapi import Response
from autogen import Agent, GroupChat, GroupChatManager
from parsers.utils import get_content
from agents.jd_agents import jd_summarizer,validator,entity_extractor,user_proxy

from autogen_agentchat.ui import Console

config_list_gpt4 = autogen.config_list_from_dotenv(
    ".env", {"gpt-4o-mini": "OPENAI_API_KEY"}
)

llmconfig = {
    "cache_seed": 50,
    "config_list": config_list_gpt4,
    "temperature": 0,
}

def agentic_parser(text):
    def custom_speaker_selection_func(last_speaker: Agent, groupchat: autogen.GroupChat):
        messages = group_chat.messages
        if len(messages) <= 1:
            return entity_extractor
        
        if last_speaker is entity_extractor:
            return jd_summarizer
        
        if last_speaker is jd_summarizer:
            return validator
        
        if last_speaker is validator:
            if """ "status": "complete" """ in messages[-1]["content"] :
                return None
            else:
                return entity_extractor
    
    group_chat = GroupChat(
        agents=[entity_extractor, jd_summarizer, validator,user_proxy],
        messages=[],
        max_round=6,
        speaker_selection_method=custom_speaker_selection_func
    )

    manager = GroupChatManager(
        groupchat=group_chat,
        llm_config=llmconfig,
    )
    
    return user_proxy.initiate_chat(
        manager,
        message=f"You will be given a job description file in text format you have to parse it through multiple agents and provide me the final json response as output, here is the job description text --> {text}.",
    )

def jd_parsing(jd_text: str) -> Dict:
    
    chat_result = agentic_parser(jd_text)
    
    chat_history = chat_result.chat_history
    response = get_content(chat_history, name="validator")
    
    if response is None:
        return Response(status_code=500, content="JD Parsing Failed.")
    
    return response
