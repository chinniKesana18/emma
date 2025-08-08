from typing import Dict
import autogen
import datetime
from fastapi import Response
from autogen import Agent, GroupChat, GroupChatManager
from parsers.utils import get_content
from agents.resume_parser_agents import entity_extractor,summarizer,validator,user_proxy
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict
import asyncio
from tools.services.text_extract_service import extract_text_from_file
from tools.services.mongo_service import get_db
from tools.tools import get_embeddings,preprocess_summary
# import nltk

# nltk.download('stopwords')

db = get_db()

config_list_gpt4 = autogen.config_list_from_dotenv(
    ".env", {"gpt-4o-mini": "OPENAI_API_KEY"}
)

llmconfig = {
    "cache_seed": 50,
    "config_list": config_list_gpt4,
    "temperature": 0,
}

def chunked(iterable, size):
    for i in range(0, len(iterable), size):
        yield iterable[i:i + size]

def process_batch(batch: List[str]) -> List[Dict]:
    results = []
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = [executor.submit(resume_parsing, resume_text) for resume_text in batch]
        for future in as_completed(futures):
            try:
                results.append(future.result())
            except Exception as e:
                print(f"Error parsing resume: {e}")
    return results

def process_all_resumes(resume_texts: List[str], batch_size) -> List[Dict]:
    all_results = []
    batches = list(chunked(resume_texts, batch_size))
    for i, batch in enumerate(batches):
        batch_results = process_batch(batch)
        all_results.extend(batch_results)

    return all_results

def resume_parsing(resume_text: str) -> Dict:
    
    def custom_speaker_selection_func(last_speaker: Agent, groupchat: autogen.GroupChat):
        messages = groupchat.messages
        if len(messages) <= 1:
            return entity_extractor
        
        if last_speaker is entity_extractor:
            return summarizer
        
        if last_speaker is summarizer:
            return validator
        
        if last_speaker is validator:
            if """ "status": "complete" """ or  """ "status": "COMPLETE" """ in messages[-1]["content"] :
                return None
            else:
                return entity_extractor

    group_chat = GroupChat(
        agents=[entity_extractor, summarizer, validator,user_proxy],
        messages=[],
        max_round=6,
        speaker_selection_method=custom_speaker_selection_func
    )

    manager = GroupChatManager(
        groupchat=group_chat,
        llm_config=llmconfig,
    )
    
    chat_result = user_proxy.initiate_chat(
        manager,
        message=f"You will be given a resume file in text format. You have to parse it through multiple agents and provide me the final JSON response as output. Here is the resume text --> {resume_text}."
    )
    
    chat_history = chat_result.chat_history
    response = get_content(chat_history, name="validator")
    
    if response:
        collection = db["resumes"]
        flat_response = response["final_result"]
        summary = preprocess_summary(flat_response['summary'])
        flat_response['embeddings'] = get_embeddings(summary)
        flat_response["status"] = response.get("status", "UNKNOWN")
        flat_response["timestamp"] = datetime.datetime.now()
        result = collection.insert_one(flat_response)
        return str(result.inserted_id)

    if response is None:
        return Response(status_code=500, content="Resume Parsing Failed.")
