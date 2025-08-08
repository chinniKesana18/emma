from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from datetime import datetime
from typing import List, Dict, Tuple
from pymongo import MongoClient
import asyncio
import os
import json
from datetime import datetime
from dotenv import load_dotenv
from autogen_agentchat.agents import AssistantAgent, UserProxyAgent
from autogen_agentchat.teams import RoundRobinGroupChat
from autogen_core import CancellationToken
from autogen_core.tools import FunctionTool
from autogen_ext.models.openai import OpenAIChatCompletionClient
from autogen_agentchat.messages import TextMessage
from templates import (skill_format, experience_format, education_format,certification_format, 
                       location_format, availability_format, culturalfit_format, diversity_format)
from tools import (skill_score_tool, experience_score_tool, education_score_tool, certification_score_tool, 
                   location_score_tool, availability_score_tool, cultural_fit_score_tool, diversity_score_tool)
from autogen_agentchat.conditions import TextMentionTermination
from pydantic import BaseModel, Field
from typing import Optional

# Load environment and Mongo
load_dotenv()
os.environ["AUTOGEN_USE_DOCKER"] = "False"

app = FastAPI(title="Candidate Ranking", docs_url="/docs")

mongo_uri = os.getenv("MONGO_URI")
client = MongoClient(mongo_uri)
jd_collection = client["ATS"]["parsed_jds"]
resume_collection = client["ATS"]["parsed_resumes"]

async def extract_json(content):
    try:
        if isinstance(content, dict):
            return content
        
        # Remove TERMINATE if present
        if isinstance(content, str) and content.strip().endswith("TERMINATE"):
            content = content[:-len("TERMINATE")].strip()
            
        return json.loads(content.strip())
    except Exception as e:
        print("Failed to parse JSON:\n", content)
        return None

async def setup_scorer_agents(model_client):

    skill_tool = FunctionTool(skill_score_tool, description="Used to score skill field")
    experience_tool = FunctionTool(experience_score_tool, description="Used to score experience field")
    education_tool = FunctionTool(education_score_tool, description="Used to score education field")
    certification_tool = FunctionTool(certification_score_tool, description="Used to score certification field")
    location_tool = FunctionTool(location_score_tool, description="Used to score loaction field")
    availability_tool = FunctionTool(availability_score_tool, description="Used to score availability field")
    cultural_fit_tool = FunctionTool(cultural_fit_score_tool, description="Used to score cultural fit field")
    diversity_tool = FunctionTool(diversity_score_tool, description="Used to score diversity field")

    return [
    AssistantAgent(
        name="skill_scorer",
        system_message="""
            You are the skill scoring agent.
            Only call the tool `skill_score_tool` with the input data.
            Do not explain or generate your own output.
            Return the tool output directly. TERMINATE after completion.
            """,
        model_client=model_client,
        tools=[skill_tool],
        reflect_on_tool_use=False,
        tool_call_summary_format="{result}"
    ),

    # 2. Experience Matching Agent
    AssistantAgent(
        name="experience_scorer",
        system_message=experience_format,
        model_client=model_client,
        tools=[experience_tool],
        reflect_on_tool_use=False,
        tool_call_summary_format="{result}"
    ),

    # 3. Education Matching Agent
    AssistantAgent(
        name="education_scorer",
        system_message=education_format,
        model_client=model_client,
        tools=[education_tool],
        reflect_on_tool_use=False,
        tool_call_summary_format="{result}"
    ),

    # 4. Certifications & Tools Agent
    AssistantAgent(
        name="certification_scorer",
        system_message=certification_format,
        model_client=model_client,
        tools=[certification_tool],
        reflect_on_tool_use=False,
        tool_call_summary_format="{result}"
    ),

    # 5. Location Agent
    AssistantAgent(
        name="location_scorer",
        system_message=location_format,
        model_client=model_client,
        tools=[location_tool],
        reflect_on_tool_use=False,
        tool_call_summary_format="{result}"
    ),

    # 6. Availability Agent
        AssistantAgent(
            name="Availability_scorer",
            system_message=availability_format,
            model_client=model_client,
            tools=[availability_tool],
        reflect_on_tool_use=False,
        tool_call_summary_format="{result}"
        ),

    # 7. Cultural Fit Agent
    AssistantAgent(
        name="culture_scorer",
        system_message=culturalfit_format,
        model_client=model_client,
        tools=[cultural_fit_tool],
        reflect_on_tool_use=False,
        tool_call_summary_format="{result}"
    ),

    # 8. Diversity Bonus Agent (optional)
    AssistantAgent(
        name="diversity_scorer",
        system_message=diversity_format,
        model_client=model_client,
        tools=[diversity_tool],
        reflect_on_tool_use=False,
        tool_call_summary_format="{result}"
    ),

    # 9. Results Aggregator Agent
    AssistantAgent(
        name="results_aggregator",
        system_message="""
            You are the final evaluator.

            Your task is to combine results from the scoring agents into one JSON output. You must return ONLY valid JSON, nothing else — no commentary, no explanation.

            STRICTLY follow this format:

            {
            "candidate_name": "Jane Doe",
            "score_breakdown": {
                "skills": 7,
                "experience": 6,
                "education": 9,
                "certifications": 5,
                "location": 8,
                "availability": 10,
                "cultural_fit": 6,
                "diversity": 4
            },
            "total_score": 55,
            "remarks": "Strong cultural fit and skills, but lacks experience with C#."
            }

            DO NOT use markdown. DO NOT say anything before or after the JSON.

            Always end your message with: TERMINATE
            """,
        model_client=model_client
    )
    ]

async def run_single_resume_ranking(jd_data: Dict, resume: Dict, model: str = "gpt-4o-mini") -> Dict:
    try:
        model_client = OpenAIChatCompletionClient(model=model, seed=42, temperature=0)
        cancellation_token = CancellationToken()

        admin = UserProxyAgent(
            name="Admin",
            description="Do not ask for user input"
        )

        agents = await setup_scorer_agents(model_client)
        all_agents = [admin] + agents

        termination = TextMentionTermination("TERMINATE")
        group_chat = RoundRobinGroupChat(all_agents, termination_condition=termination, max_turns=12)

        task_messages = [
            TextMessage(
                content=f"Evaluate this candidate for the job:\n\n**Job Requirements (Pre-Parsed):**\n\nJOB DESCRIPTION:\n{json.dumps(jd_data, indent=2)} **Candidate Resume:**\n\nCANDIDATE:\n{json.dumps(resume, indent=2)}",
                source="User"
            )
        ]

        # Extract final message content properly
        results = [res async for res in group_chat.run_stream(task=task_messages, cancellation_token=cancellation_token)]
        final_result = results[-1] if results else None

        if final_result and hasattr(final_result, "messages") and final_result.messages:
            result = final_result.messages[-1].content
        else:
            result = None

        # print(" Final output from agent:\n", result)

        if not result:
            raise ValueError("No response from agent.")

        parsed = await extract_json(result)

        if not parsed:
            raise ValueError("Failed to parse JSON.")

        return parsed

    except Exception as e:
        print(f"Error evaluating candidate: {str(e)}")
        return {
            "candidate_name": resume.get("name", "Unknown"),
            "total_score": 0,
            "score_breakdown": {},
            "remarks": f"Evaluation error: {str(e)}"
        }

async def run_concurrent_resume_ranking(jd_data: Dict, resumes: List[Dict], model: str = "gpt-4o-mini") -> List[Dict]:
    tasks = [run_single_resume_ranking(jd_data, resume, model) for resume in resumes]
    return await asyncio.gather(*tasks)

async def rank_candidates(jd: Dict, resumes: List[Dict]) -> Tuple[List[Dict], List[Dict]]:
    
    # Get LLM evaluations for all resumes concurrently
    llm_results = await run_concurrent_resume_ranking(jd, resumes)

    # Ranking according to score
    ranked_llm = sorted(llm_results, key=lambda x: x["total_score"], reverse=True)
    
    # Filter above threshold
    filtered_llm = [r for r in ranked_llm if r["total_score"] >= RANKING_THRESHOLD]
    
    return filtered_llm

class MaxScores(BaseModel):
    skill_max_score: float = Field(10, description="Max score for skills (default: 10)")
    experience_max_score: float = Field(10, description="Max score for experience (default: 10)")
    education_max_score: float = Field(10, description="Max score for education (default: 10)")
    certification_max_score: float = Field(10, description="Max score for certifications (default: 10)")
    location_max_score: float = Field(10, description="Max score for location (default: 10)")
    availability_max_score: float = Field(10, description="Max score for availability (default: 10)")
    culturalfit_max_score: float = Field(10, description="Max score for cultural fit (default: 10)")
    diversity_max_score: float = Field(10, description="Max score for diversity (default: 10)")

class Weights(BaseModel):
    skill_weight: float = Field(1, description="Weight for skills (default: 1)")
    experience_weight: float = Field(1, description="Weight for experience (default: 1)")
    education_weight: float = Field(1, description="Weight for education (default: 1)")
    certification_weight: float = Field(1, description="Weight for certifications (default: 1)")
    location_weight: float = Field(1, description="Weight for location (default: 1)")
    availability_weight: float = Field(1, description="Weight for availability (default: 1)")
    culturalfit_weight: float = Field(1, description="Weight for cultural fit (default: 1)")
    diversity_weight: float = Field(1, description="Weight for diversity (default: 1)")

class RankingRequest(BaseModel):
    max_scores: Optional[MaxScores] = None
    weights: Optional[Weights] = None
    ranking_threshold: Optional[float] = Field(60, description="Minimum score to consider a candidate (default: 60)")

@app.post("/rank-resumes")
async def rank_resumes(request: RankingRequest):
    try:
        max_scores = request.max_scores.dict() if request.max_scores else {
            "skill_max_score": 10,
            "experience_max_score": 10,
            "education_max_score": 10,
            "certification_max_score": 10,
            "location_max_score": 10,
            "availability_max_score": 10,
            "culturalfit_max_score": 10,
            "diversity_max_score": 10,
        }
        
        weights = request.weights.dict() if request.weights else {
            "skill_weight": 1,
            "experience_weight": 1,
            "education_weight": 1,
            "certification_weight": 1,
            "location_weight": 1,
            "availability_weight": 1,
            "culturalfit_weight": 1,
            "diversity_weight": 1
        }
        
        ranking_threshold = request.ranking_threshold or 60
        
        # Get latest JD and all resumes
        latest_jd = jd_collection.find_one(sort=[("created_at", -1)])
        resumes = list(resume_collection.find({}))
        
        if not latest_jd or not resumes:
            raise HTTPException(status_code=404, detail="Missing JD or resumes in database")
        
        # Prepare data
        jd = {k: v for k, v in latest_jd.items() if k not in ["_id", "created_at"]}
        parsed_resumes = [
            {k: v for k, v in r.items() if k not in ["_id", "created_at"]}
            for r in resumes
        ]
        
        # Update global variables with user-provided values
        global Max_Score, Weights, RANKING_THRESHOLD
        Max_Score = max_scores
        Weights = weights
        RANKING_THRESHOLD = ranking_threshold
        
        # Run ranking
        llm_ranked = await rank_candidates(jd, parsed_resumes)
        
        # Save results
        new_results = {
            "timestamp": datetime.now().isoformat(),
            "parameters": {
                "max_scores": max_scores,
                "weights": weights,
                "ranking_threshold": ranking_threshold
            },
            "llm_scoring": llm_ranked,
            "job_description": jd
        }
        
        try:
            with open("comparison_results.json", "r") as f:
                existing_results = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            existing_results = {"runs": []}
        
        existing_results["runs"].append(new_results)
        
        with open("comparison_results.json", "w") as f:
            json.dump(existing_results, f, indent=2)
        
        return JSONResponse(content={
            "status": "success",
            "results": llm_ranked,
            "parameters_used": {
                "max_scores": max_scores,
                "weights": weights,
                "ranking_threshold": ranking_threshold
            }
        })
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/latest-results")
async def get_latest_results():
    try:
        with open("comparison_results.json", "r") as f:
            results = json.load(f)
        return JSONResponse(content=results)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

