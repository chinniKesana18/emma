from fastapi import FastAPI, File, UploadFile, HTTPException, Response, APIRouter
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware
import requests
import os
from pydantic import BaseModel
from dotenv import load_dotenv
from typing import Union

from pymongo import MongoClient
from neo4j import GraphDatabase
from utils.neo_conversion import neo_conversion
from utils.extraction import extraction_file

neo = neo_conversion()
extraction_service = extraction_file()
load_dotenv()


db_url = os.getenv("db_url")
db_name = os.getenv("db_name")
db_client = MongoClient(db_url)
db = db_client[db_name]

key = os.getenv("OPENAI_API_KEY")


app = FastAPI(docs_url="/resume_parser/docs", openapi_url="/resume_parser/openapi.json")
resume_parser = APIRouter(prefix="/resume_parser")

origins = ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class DocumentResponse(BaseModel):
    status: str
    message: Union[str, dict]


@resume_parser.post("/process_document/")
async def process_document(file: UploadFile = File(...)):

    file_content = await file.read()
    file_name = file.filename
    file_extension = file.filename.split(".")[-1].lower()

    if file_extension == "txt":
        file_content = file_content.decode("utf-8")

    elif file_extension == "pdf":
        res = requests.post(
            "https://snap.nimbleproperty.net/extraction/get_ocr_response",
            files={"file": (file_name, file_content)},
        )
        if res.status_code != 200:
            return res
        ocr_data = res.json()
        file_content = "".join(
            " ".join(
                block["Text"]
                for block in page["page_blocks"]
                if block["BlockType"] == "LINE"
            )
            for page in ocr_data
        )

    elif file_extension in ["jpg", "jpeg", "png"]:
        file_content = extraction_service.extract_text_from_image(file_content)

    elif file_extension in ["docx"]:
        try:
            file_content = extraction_service.extract_text_from_document(file_content)
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
    else:
        raise HTTPException(
            status_code=400,
            detail="Only PDF, JPG, JPEG, PNG, and DOCX files are supported. Please upload a valid file.",
        )

    try:
        llm_response = query_llm(file_content)

        document = {"filename": file_name, "text": file_content, "result": llm_response}
        db["resume_data"].insert_one(document)
        # Function to insert the data into Neo4j DB

        neo.start_import([document])
        print(llm_response)
        return PlainTextResponse(status_code=200, content="Successfully uploaded.")

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def send_to_gpt(prompt):
    key = os.environ.get("key")
    response = requests.post(
        url="https://api.openai.com/v1/chat/completions",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        json={
            "model": "gpt-4o-mini",
            "messages": [
                {
                    "role": "system",
                    "content": "You are a helpful assistant and accountant.",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
        },
    )

    status = response.status_code

    if status == 200:
        json_response = response.json()
        choices = json_response.get("choices", [None])[0]
        message = choices.get("message") if choices else None
        content = message.get("content") if message else None
    return content


def query_llm(file_content):

    format = {
        "ADDRESS": ["Full Address found here"],
        "SKILLS": ["Skills or proficiencies listed here"],
        "GRADUATION": ["Degree details or graduation dates found here"],
        "EXTRA_CURRICULAR": ["Extracurricular activities listed here"],
        "PROJECTS": ["Projects mentioned here"],
        "ACHIEVEMENTS": ["Achievements listed here"],
        "EMAIL": ["List me the emails here"],
        "CERTIFICATIONS": ["Certifications found here"],
        "WORK_EXPERIENCE": ["Work experience details here"],
        "YEARS_OF_EXPERIENCE": [
            "Calculate total work experience in years considering different roles and work areas"
        ],
        "NAME": ["Extract the full name"],
        "PHONE": ["Phone number will be found here"],
        "TECHNOLOGIES": ["Technologies used or known listed here"],
        "POSITION": ["Provide me the current working position"],
        "DESCRIPTION": [
            "A brief 50-word summary highlighting the candidate's technical expertise, focusing on relevant skills and experience, without including personal information."
        ],
    }

    prompt = (
        f"You are tasked with extracting specific data from a resume text-->{file_content}.\n"
        f"Please extract the following categories and return them in a structured json format {format}.\n "
        "Do not return any entity in json format just give me as a string"
        "If the category is not found in the document, leave it as an empty list.\n"
        "Do not add any extra words or comments in the response just give me the format only."
    )

    parsed_data = send_to_gpt(prompt)

    # print("-------------parsed data ------------\n", parsed_data)
    return parsed_data


# if __name__ == "__main__":
#     import uvicorn
#     uvicorn.run(app, port=8000)

app.include_router(resume_parser)
