import uuid
from fastapi import FastAPI, Request, Body, APIRouter, Response
from fastapi.middleware.cors import CORSMiddleware

# from utils import write_message
from agent import generate_response
from utils import utils
import json
from dotenv import load_dotenv
import os
from neo4j import GraphDatabase
from tools.calls import Caller
from twilio.twiml.voice_response import VoiceResponse
from tools.mail import send_email_ticket
from datetime import datetime
from pymongo import MongoClient

load_dotenv()

# neo4jdriver = GraphDatabase.driver(
#     os.getenv("NEO4J_URI"),
#     auth=(os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD")),
# )

app = FastAPI(docs_url="/rag/docs", openapi_url="/rag/openapi.json")
rag = APIRouter(prefix="/rag")

db_url = os.getenv("db_url")
db_name = os.getenv("db_name")
db_client = MongoClient(db_url)
db = db_client[db_name]

origins = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# todo: use jwt but for now using static


def is_valid_uuid(uuid_str, v=4):
    try:
        # check for validity of uuid
        uuid_obj = uuid.UUID(uuid_str, version=v)
    except ValueError:
        return False
    return True


@rag.post("/emma")
async def emma(body: dict = Body(...)):
    query = body.get("query")
    rid = body.get(
        "roomid"
    )  # to generate uuid4 in javascript refer to https://www.uuidgenerator.net/dev-corner/javascript
    if query.strip() == "":
        return "missing query"
    if rid != None:
        if is_valid_uuid(rid) == False:
            return "invalid uuid"

    utils.get_session_id(rid)  # it sets session_id
    response = generate_response(query)
    return response


def get_data(sess, query):
    result = sess.run(query)
    record = result.data()
    return record


# @rag.get("/send_mail")
# async def send_email(request: Request, email: str):
#     if email.strip() == "":
#         return "missing email"

#     query = f"""MATCH (p:Person {{email:"{email}"}}) RETURN p.name as name,p.email as email"""
#     squery = (
#         f"""MATCH (p:Person {{email:"{email}"}})-[:HAS_SKILL]-(s:Skill) RETURN s.name"""
#     )

#     data = []
#     result = {}
#     with neo4jdriver.session() as session:
#         data = get_data(sess=session, query=query)
#         sdata = get_data(sess=session, query=squery)

#     if len(data) == 0 or "email" not in data[0]:
#         return "No email found"
#     result = data[0]

#     interview_doc ={
#         "email":email,
#         "timestamp":datetime.now(),
#         "status":False
#     }
   
    # interview_id = db["interviews"].insert_one(interview_doc).inserted_id
    # send_email_ticket(
    #     subject="Invitation from Emma Bot",
    #     receiver_email=result['email'],
    #     name=result['name'],
    #     comments=f"Hi, Greetings! <br/> You are invited to take <a href='https://agent.nimbleio.ai/interview?i={str(interview_id)}'>Technical Test</a> ",
    # )
    # return f"sent mail to {result['name']}"



# @rag.get("/call_person")
# async def call_person(request: Request, email: str):
#     if email.strip() == "":
#         return "missing email"

#     query = f"""MATCH (p:Person {{email:"{email}"}}) RETURN p.name as name, p.email as email, p.contact_number as contact"""

#     result = {}
#     with neo4jdriver.session() as session:
#         data = get_data(sess=session, query=query)
#         # print(data)
#     if len(data) == 0 or "contact" not in data[0]:
#         return "No contact information found"
#     result = data[0]
#     # if not result["contact"].startswith("91"):
#     #     result["contact"] = result["contact"] + "+91"
#     # elif not result["contact"].startswith("+91"):
#     #     result["contact"] = result["contact"] + "+91"
#     res = Caller.create_client(
#         "+91" + result["contact"], result["name"], result["email"]
#     )
#     return res


# @rag.post("/twilio-voice")
# def twilio_voice(request: Request):
#     """
#     TwiML instructions for the call.
#     """
#     name = request.query_params.get("name", "")
#     email = request.query_params.get("name", "")
#     # Create TwiML response with a customized message

#     response = VoiceResponse()
#     conversation = f"Hello {name}, this is a message from emma the recruiter bot. Congratulations! We found your profile matches our requirements. Please check your email {email} for further steps. Have a great day!"
#     response.say(conversation, voice="alice")
#     return Response(content=str(response), media_type="application/xml")


# @rag.get("/resume")
# async def get_resume(request: Request, email: str):
#     if email.strip() == "":
#         return "missing email"

#     queries = {
#         "personal": f"""MATCH (p:Person {{email:"{email}"}}) RETURN p.name as name,p.email as email,p.address as address,p.contact_number as contact, p.summary as summary""",
#         "skills": f"""MATCH (p:Person {{email:"{email}"}})-[r:HAS_SKILL]-(s:Skill) RETURN s.name as name""",
#         "education": f"""MATCH (p:Person {{email:"{email}"}})-[r:HAS_EDUCATION]-(e:Education) RETURN e.name as name""",
#         "company": f"""MATCH (p:Person {{email:"{email}"}})-[r:WORKED_AT]-(c:Company) RETURN c.name as name""",
#         "position": f"""MATCH (p:Person {{email:"{email}"}})-[r:HELD_POSITION]-(pos:Position) RETURN pos.title as name""",
#         "technologies": f"""MATCH (p:Person {{email:"{email}"}})-[r:KNOWS_TECHNOLOGY]-(t:Technology) RETURN t.name as name""",
#         "experience": f"""MATCH (p:Person {{email:"{email}"}})-[r:HAS_EXPERIENCE]-(x:Experience) RETURN x.duration as name""",
#         "projects": f"""MATCH (p:Person {{email:"{email}"}})-[r:INVOLVED_IN]-(pr:Project) RETURN pr.name as name""",
#     }

#     result = {}
#     with neo4jdriver.session() as session:
#         for key, query in queries.items():
#             data = get_data(sess=session, query=query)
#             if key == "personal":
#                 if len(data) == 0:
#                     return {}
#                 result[key] = data[0]
#             else:
#                 result[key] = [d["name"] for d in data]

#     return result


@rag.get("/ask")
async def ask(request: Request, q=None):
    return "please use emma endpoint"


app.include_router(rag)
