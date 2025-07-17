import base64
import requests
from docx import Document
from bson import ObjectId
import io
from fastapi import UploadFile
from parsers.utils import extract_pdf_text_from_ocr
from tools.services.mongo_service import get_db
import datetime
import asyncio
from io import BytesIO
from tools.services.s3_bucket_service import upload_to_s3

db = get_db()

FILE_OPS_URL = "https://snap.nimbleproperty.net/file_ops"


def get_text(filename: str, content: bytes) -> str:
    file_check = filename.lower().endswith

    if file_check(("doc", "docx")):
        doc = Document(io.BytesIO(content))
        text = "\n".join(para.text for para in doc.paragraphs)
        
    elif file_check(("pdf", "jpg", "png", "jpeg")):
        endpoint = "ocr_pdf" if file_check("pdf") else "ocr_image"
        
        res = requests.post(
            f"{FILE_OPS_URL}/{endpoint}",
            files={"file": (filename, content)},
        )
        res.raise_for_status()
        result = res.json()
        text = extract_pdf_text_from_ocr(result)
        
    elif file_check("txt"):
        text = content.decode("utf-8")
        
    else:
        raise ValueError(f"Can't find text extraction for this file, {filename}")

    return text


async def handle_zip_file(file: dict, file_type:str):
    text = get_text(file["filename"], base64.b64decode(file["content_bytes"]))
    db["files"].insert_one(
        {
            "file_name": file["filename"],
            "text": text,
            "file_type":file_type,
            "inserted_at": datetime.datetime.now(),
        }
    )
    return text


async def extract_text_from_file(file: UploadFile, file_type: str,user_id) -> str:
    filename: str = file.filename
    content = file.file.read()
    results = []

    file_check = filename.lower().endswith
    if file_check(("zip", "rar")):
        res = requests.post(
            f"{FILE_OPS_URL}/unarchive", files={"file": (file.filename, content)}
        )
        res.raise_for_status()
        files = res.json()
        results = await asyncio.gather(*[handle_zip_file(i, file_type) for i in files])
        return results

    text = get_text(filename, content)
    
    s3_key = upload_to_s3(filename, BytesIO(content))
    
    db["files"].insert_one(
        {"file_name": filename, "s3_key":s3_key,"text": text,"file_type":file_type,"inserted_at": datetime.datetime.now(),"user_id": ObjectId(user_id)}
    )
    results = [text]

    return results
