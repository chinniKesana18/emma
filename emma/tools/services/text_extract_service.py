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
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4

db = get_db()

FILE_OPS_URL = "https://snap.nimbleproperty.net/file_ops"

def convert_docx_to_pdf(content: bytes) -> bytes:
    """Convert DOCX to PDF using reportlab"""
    doc = Document(io.BytesIO(content))
    
    # Create PDF in memory
    pdf_buffer = io.BytesIO()
    pdf_canvas = canvas.Canvas(pdf_buffer, pagesize=A4)
    
    # Page dimensions
    width, height = A4
    y_position = height - 50  # Start from top with margin
    line_height = 20
    
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            # Handle text wrapping for long lines
            words = text.split()
            line = ""
            
            for word in words:
                test_line = line + word + " "
                if pdf_canvas.stringWidth(test_line) < width - 100:  # 50px margin each side
                    line = test_line
                else:
                    if line:
                        pdf_canvas.drawString(50, y_position, line.strip())
                        y_position -= line_height
                        line = word + " "
                    
                    # Check if we need a new page
                    if y_position < 50:
                        pdf_canvas.showPage()
                        y_position = height - 50
            
            # Draw remaining text
            if line:
                pdf_canvas.drawString(50, y_position, line.strip())
                y_position -= line_height
            
            # Check if we need a new page
            if y_position < 50:
                pdf_canvas.showPage()
                y_position = height - 50
    
    pdf_canvas.save()
    pdf_buffer.seek(0)
    return pdf_buffer.getvalue()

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

async def handle_zip_file(file: dict, file_type: str, user_id, parent_archive_id=None):
    filename = file["filename"]
    content_bytes = base64.b64decode(file["content_bytes"])
    text = get_text(filename, content_bytes)

    # Check if it's a DOCX file - convert to PDF and upload PDF instead
    if filename.lower().endswith(("doc", "docx")):
        try:
            # Convert DOCX to PDF
            pdf_content = convert_docx_to_pdf(content_bytes)
            
            # Create PDF filename (replace extension)
            pdf_filename = filename.rsplit('.', 1)[0] + '.pdf'
            
            # Upload PDF version to S3 (this becomes the s3_url)
            s3_url = upload_to_s3(pdf_filename, BytesIO(pdf_content))
            
        except Exception as e:
            print(f"Failed to convert {filename} to PDF: {e}")
            # Fall back to uploading original DOCX if conversion fails
            s3_url = upload_to_s3(filename, BytesIO(content_bytes))
    else:
        # For non-DOCX files, upload original file
        s3_url = upload_to_s3(filename, BytesIO(content_bytes))

    file_record = db["files"].insert_one({
        "file_name": filename,
        "s3_url": s3_url,  # Always contains displayable file URL
        "text": text,
        "file_type": file_type,
        "inserted_at": datetime.datetime.now(),
        "user_id": ObjectId(user_id),
        "is_archive": False,
        "parent_archive_id": parent_archive_id
    })

    return text, str(file_record.inserted_id)

async def extract_text_from_file(file: UploadFile, file_type: str, user_id) -> tuple[list, list]:
    filename: str = file.filename
    content = file.file.read()

    file_check = filename.lower().endswith
    if file_check(("zip", "rar")):
        s3_url = upload_to_s3(filename, BytesIO(content))

        archive_doc = db["files"].insert_one({
            "file_name": filename,
            "s3_url": s3_url,
            "text": "",
            "file_type": f"{file_type}_archive",
            "inserted_at": datetime.datetime.now(),
            "user_id": ObjectId(user_id),
            "is_archive": True,
            "extracted_files": []
        })
        archive_id = archive_doc.inserted_id

        res = requests.post(
            f"{FILE_OPS_URL}/unarchive", files={"file": (file.filename, content)}
        )
        res.raise_for_status()
        files = res.json()

        results = await asyncio.gather(*[
            handle_zip_file(f, file_type, user_id, parent_archive_id=archive_id)
            for f in files
        ])
        texts, file_ids = zip(*results) if results else ([], [])

        db["files"].update_one(
            {"_id": archive_id},
            {"$set": {"extracted_files": list(file_ids)}}
        )

        return list(texts), list(file_ids)

    # Non-archive file processing
    text = get_text(filename, content)
    
    # Check if it's a DOCX file - convert to PDF and upload PDF instead
    if filename.lower().endswith(("doc", "docx")):
        try:
            # Convert DOCX to PDF
            pdf_content = convert_docx_to_pdf(content)
            
            # Create PDF filename (replace extension)
            pdf_filename = filename.rsplit('.', 1)[0] + '.pdf'
            
            # Upload PDF version to S3 (this becomes the s3_url)
            s3_url = upload_to_s3(pdf_filename, BytesIO(pdf_content))
            
        except Exception as e:
            print(f"Failed to convert {filename} to PDF: {e}")
            # Fall back to uploading original DOCX if conversion fails
            s3_url = upload_to_s3(filename, BytesIO(content))
    else:
        # For non-DOCX files, upload original file
        s3_url = upload_to_s3(filename, BytesIO(content))

    file_record = db["files"].insert_one({
        "file_name": filename,
        "s3_url": s3_url,  # Always contains displayable file URL
        "text": text,
        "file_type": file_type,
        "inserted_at": datetime.datetime.now(),
        "user_id": ObjectId(user_id),
        "is_archive": False
    })

    return [text], [str(file_record.inserted_id)]