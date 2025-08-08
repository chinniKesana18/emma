from fastapi import FastAPI, HTTPException, APIRouter, Response, Depends
from pydantic import BaseModel
import os, uvicorn, requests
from fastapi.middleware.cors import CORSMiddleware
from pymongo import MongoClient
from neo4j import GraphDatabase
from dotenv import load_dotenv
from fastapi.responses import PlainTextResponse, JSONResponse
from bson import ObjectId
import uuid


load_dotenv()

app = FastAPI(docs_url="/interview_api/docs", openapi_url="/interview_api/openapi.json")
interview_api = APIRouter(prefix="/interview_api")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

openai_api_key = os.getenv("OPENAI_API_KEY")

db_url = os.getenv("db_url")
db_name = os.getenv("db_name")
db_client = MongoClient(db_url)
db = db_client[db_name]

sessions_collection = db.sessions
interview_collection = db.interviews

neo4jdriver = GraphDatabase.driver(
    os.getenv("NEO4J_URI"),
    auth=(os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD")),
)


def ask_to_gpt(skills: list[str], prev_questions: list[str]):
    response = requests.post(
        url="https://api.openai.com/v1/chat/completions",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {openai_api_key}",
        },
        json={
            "model": "gpt-4o-mini",
            "messages": [
                {
                    "role": "system",
                    "content": f"""You are a professional interview bot. 
                                    Ask a single, clear technical rapid fire question based on the person's skills: {skills}. 
                                    Avoid asking related questions which are previously asked {prev_questions}.
                                    Avoid informal language like 'Sure' or 'Okay'. Do not add any additional comments.
                                """,
                },
                {
                    "role": "assistant",
                    "content": "Please ask a new interview question. Do not repeat previous questions.",
                },
            ],
            "temperature": 0.8,
        },
    )
    response.raise_for_status()
    api_response = response.json()
    question = api_response["choices"][0]["message"]["content"]

    return question


def validate_answer(question: str, answer: str):
    response = requests.post(
        url="https://api.openai.com/v1/chat/completions",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {openai_api_key}",
        },
        json={
            "model": "gpt-4o-mini",
            "messages": [
                {
                    "role": "system",
                    "content": "You are a helpful assistant that evaluates answers to interview questions.",
                },
                {
                    "role": "user",
                    "content": f"Interviewer_Question: {question}\n"
                    f"Candidate_Answer: {answer}\n"
                    "Is the Candidate_Answer correct? Please reply with 'Yes' or 'No'.",
                },
            ],
            "temperature": 0.2,
        },
    )
    response.raise_for_status()
    api_response = response.json()

    evaluation = api_response["choices"][0]["message"]["content"].strip().lower()
    correct = "yes" in evaluation
    return correct


def get_skills(email: str):
    try:
        email = email.strip(' "')
        if not email:
            return {"error": "Missing Data"}

        # Create a session with Neo4j
        neo4j_session = neo4jdriver.session()
        query = f"""MATCH (p:Person {{email: "{email}"}})-[:HAS_SKILL]-(s:Skill) RETURN s.name"""
        result = neo4j_session.run(query)
        skills = [record["s.name"] for record in result]
        return skills

    except Exception as e:
        return {"error": str(e)}


def validate_id(id):
    try:
        ObjectId(id)
        return id
    except Exception as e:
        print("Error with interview id", e)
        raise HTTPException(status_code=401, detail="Invalid ID")


def validate_interview_id(interview_id):
    return validate_id(interview_id)


def validate_session_id(session_id):
    return validate_id(session_id)


def get_email(interview_id) -> str:
    result: dict = interview_collection.find_one({"_id": ObjectId(interview_id)})
    if result is None:
        raise HTTPException(status_code=401, detail="Interview is not found")
    return result.get("email")


def get_session_from_db(email):
    return sessions_collection.find_one({"email": email})


def add_qa_record_to_session(session_id: str, qa_record: dict):
    existing_record = sessions_collection.find_one(
        {"_id": ObjectId(session_id), "qa_records.id": qa_record["id"]}
    )

    if existing_record:
        sessions_collection.update_one(
            {"_id": ObjectId(session_id), "qa_records.id": qa_record["id"]},
            {
                "$set": {
                    "qa_records.$.answer": qa_record["answer"],
                    "qa_records.$.correct": qa_record["correct"],
                }
            },
        )
    else:
        sessions_collection.update_one(
            {"_id": ObjectId(session_id)}, {"$push": {"qa_records": qa_record}}
        )


@interview_api.get("/get_session")
def get_session(interview_id: str = Depends(validate_interview_id)):
    email = get_email(interview_id)
    user_progress: dict = get_session_from_db(email)

    print(user_progress)

    if user_progress:
        qa_records: list = user_progress.get("qa_records", [])
        prev_questions = [
            {"question": i["question"], "id": i["id"]} for i in qa_records
        ]

        return JSONResponse(
            content={
                "session_id": str(user_progress["_id"]),
                "prev_questions": prev_questions,
                "email": user_progress.get("email"),
            },
            status_code=200,
        )

    skills = get_skills(email)

    user_progress = {
        "email": email,
        "skills": skills,
        "total_questions": 10,
        "interview_id": interview_id,
    }
    session_id = sessions_collection.insert_one(user_progress).inserted_id

    return JSONResponse(
        content={"session_id": str(session_id), "email": email}, status_code=201
    )


@interview_api.get("/generate_question")
async def generate_question(email: str):
    user_progress: dict = get_session_from_db(email)
    skills = user_progress.get("skills", [])
    qa_records = user_progress.get("qa_records", [])
    prev_questions = [i["question"] for i in qa_records]
    question = ask_to_gpt(skills=skills, prev_questions=prev_questions)
    return JSONResponse(content={"id": str(uuid.uuid4()), "question": question})


@interview_api.post("/submit_answer")
async def submit_answer(payload: dict, session_id: str = Depends(validate_session_id)):
    question = payload.get("question")
    answer = payload.get("answer")

    is_correct = validate_answer(question=question, answer=answer)

    payload.update(
        {
            "correct": is_correct,
        }
    )
    add_qa_record_to_session(session_id=session_id, qa_record=payload)

    return Response(status_code=204)


@interview_api.get("/final_submit")
async def submit_answer(session_id: str = Depends(validate_session_id)):
    user_progress: dict = sessions_collection.find_one({"_id": ObjectId(session_id)})
    qa_records = user_progress.get("qa_records", [])
    interview_id = user_progress.get("interview_id", [])

    interview_collection.update_one(
        {"_id": ObjectId(interview_id)},
        {"$set": {"qa_records": qa_records, "status": True}},
    )

    return JSONResponse(content=qa_records)


app.include_router(interview_api)
