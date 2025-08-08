from typing import Dict
import json
import datetime
from autogen_agentchat.agents import AssistantAgent
from autogen_ext.models.openai import OpenAIChatCompletionClient
from autogen_agentchat.conditions import TextMentionTermination
from autogen_agentchat.ui import Console
from autogen_agentchat.teams import RoundRobinGroupChat
from prompts.resume_ranking import skill_format_prompt,experience_format_prompt,education_format_prompt,location_format_prompt,availability_format_prompt,certification_format_prompt,culturalfit_format_prompt,diversity_format_prompt

MODEL_NAME="gpt-4o-mini"
model_client = OpenAIChatCompletionClient(model=MODEL_NAME, seed=42, temperature=0)

async def evaluate_single_resume(jd: Dict, resume: Dict) -> Dict:
    model_client = OpenAIChatCompletionClient(model=MODEL_NAME, seed=42, temperature=0)

    try:
        agents = [
            AssistantAgent("SkillAssistant", system_message=skill_format_prompt, model_client=model_client),
            AssistantAgent("ExperienceAssistant", system_message=experience_format_prompt, model_client=model_client),
            AssistantAgent("EducationAssistant", system_message=education_format_prompt, model_client=model_client),
            AssistantAgent("LocationAssistant", system_message=location_format_prompt, model_client=model_client),
            AssistantAgent("AvailabilityAssistant", system_message=availability_format_prompt, model_client=model_client),
            AssistantAgent("CertificationAssistant", system_message=certification_format_prompt, model_client=model_client),
            AssistantAgent("CulturalfitAssistant", system_message=culturalfit_format_prompt, model_client=model_client),
            AssistantAgent("DiversityAssistant", system_message=diversity_format_prompt, model_client=model_client)
        ]
        
        termination = TextMentionTermination("TERMINATE")
        team = RoundRobinGroupChat(agents, termination_condition=termination, max_turns=8)

        result = await Console(team.run_stream(task=f"Please rank the provided resume {resume} against the given job description {jd}."))
        total_raw_score = 0
        evaluation_result = {}
        evaluation_result["agents"] = []

        for message in result.messages:
            if hasattr(message, 'source') and message.source.endswith('Assistant'):
                try:
                    content = json.loads(message.content) if isinstance(message.content, str) else message.content
                    numeric_scores = [
                        float(value) 
                        for key, value in content.items() 
                        if key != "Remarks" and str(value).replace('.', '').isdigit()
                    ]
                    agent_raw_score = sum(numeric_scores)
                    total_raw_score += agent_raw_score
                    
                    evaluation_result["agents"].append({
                        "agent_name": message.source,
                        "content": content,
                        "raw_score": agent_raw_score,
                        "remarks": content.get("Remarks", "")
                    })
                    
                except (json.JSONDecodeError, AttributeError) as e:
                    evaluation_result["agents"].append({
                        "agent_name": message.source,
                        "error": str(e)
                    })
                    raise
                    
        evaluation_result["total_raw_score"] = total_raw_score
        evaluation_result["status"] = "completed"
        evaluation_result["completed_at"] = datetime.datetime.now()
        
        return evaluation_result
        
    finally:
        try:
            await model_client.close()
        except:
            pass
