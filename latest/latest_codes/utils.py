from io import BytesIO
from docx import Document
import fitz  # PyMuPDF
from fastapi import UploadFile, HTTPException
import json
import re

def extract_text_from_file(file: UploadFile) -> str:
    """
    Extracts raw text from a PDF or Word document.
    Raises HTTPException if the file format is unsupported.
    """
    content = file.file.read()

    if file.content_type == "application/pdf":
        try:
            with fitz.open(stream=content, filetype="pdf") as doc:
                return "\n".join([page.get_text("text") for page in doc])
        except Exception as e:
            raise HTTPException(500, f"PDF parsing error: {str(e)}")

    elif "wordprocessingml" in file.content_type:
        try:
            doc = Document(BytesIO(content))
            paragraphs = [para.text for para in doc.paragraphs]
            tables = [cell.text for table in doc.tables for row in table.rows for cell in row.cells]
            return "\n".join(paragraphs + tables)
        except Exception as e:
            raise HTTPException(500, f"DOCX parsing error: {str(e)}")

    else:
        raise HTTPException(400, "Unsupported file format. Only PDF and DOCX are allowed.")

def extract_json(text: str) -> dict:
    """
    Extract a JSON object from text with multiple fallback patterns.
    Supports code blocks and inline JSON.
    """
    patterns = [
        r'```json\n({.*?})\n```',  # code block format
        r'```\n({.*?})\n```',      # generic block
        r'({.*})'                    # loose JSON
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                continue

    raise ValueError(f"No valid JSON found in content: {text[:300]}")