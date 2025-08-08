from fastapi import FastAPI, File, UploadFile, HTTPException, Response
from fastapi.responses import JSONResponse
import os
from pydantic import BaseModel
import boto3
from pdf2image import convert_from_bytes
from concurrent.futures import ThreadPoolExecutor, as_completed
import io
from PIL.Image import Image
from dotenv import load_dotenv
import sys
import json
from io import BytesIO
from docx import Document
from dotenv import load_dotenv


class extraction_file:
    def __init__(self):
        load_dotenv()
        self.aws_access_key_id = os.getenv("boto3_aws_access_key_id")
        self.aws_secret_access_key = os.getenv("boto3_aws_secret_access_key")
        self.region_name = os.getenv("boto3_region_name")

        self.textract_client = boto3.client(
            "textract",
            aws_access_key_id=self.aws_access_key_id,
            aws_secret_access_key=self.aws_secret_access_key,
            region_name=self.region_name,
        )

    def extract_text(self, pages):
        combined_text = []

        for page in pages:
            text = " ".join(
                block["Text"]
                for block in page["page_blocks"]
                if block["BlockType"] == "LINE" and "Text" in block
            )
            combined_text.append(text)

        return "".join(combined_text)

    def extract_text_from_image(self, file_content):
        res = self.textract_client.detect_document_text(
            Document={"Bytes": file_content}
        )
        if res["ResponseMetadata"]["HTTPStatusCode"] == 200:
            blocks = res.get("Blocks", [])
            extracted_text = " ".join(
                [block["Text"] for block in blocks if block["BlockType"] == "LINE"]
            )
            return extracted_text
        else:
            raise HTTPException(
                status_code=500, detail="Failed to extract text from image."
            )

    def extract_text_from_pdf(self, content):

        pages_threshold = 70
        import fitz

        pdf_document = fitz.open(stream=io.BytesIO(content))
        page_count = pdf_document.page_count

        if page_count > pages_threshold:
            raise HTTPException(
                status_code=400,
                detail=f"Page count exceeds the threshold of {pages_threshold}. Current page count: {page_count}.",
            )
        images = []
        try:
            images = convert_from_bytes(pdf_file=content)
        except Exception as e:
            print("Error with converting pdf to image", e)
            return Response(
                content=f"Error converting images: {str(e)}",
                status_code=500,
                media_type="text/plain",
            )

        ocr_res = []
        with ThreadPoolExecutor() as executor:
            future_to_index = {
                executor.submit(self.process_image, image, index): index
                for index, image in enumerate(images)
            }
            for future in as_completed(future_to_index):
                index, res = future.result()
                status = res["ResponseMetadata"]["HTTPStatusCode"]
                if status == 200:
                    ocr_res.append(
                        {"page_number": index + 1, "page_blocks": res["Blocks"]}
                    )
                else:
                    print("OCR response", res)

        if len(ocr_res) > 0:
            sorted_data = sorted(ocr_res, key=lambda x: x["page_number"])
            data_size = sys.getsizeof(sorted_data)

            if data_size > 15 * 1024 * 1024:
                raise HTTPException(
                    status_code=413,
                    detail=f"Error: The OCR object size exceeds the allowed limit of 16MB. The current dataset size is {data_size} bytes. Number of pages is {len(sorted_data)}",
                )
            # print(sorted_data)
            extracted_text = self.extract_text(sorted_data)
            print(extracted_text)
            return {"status_code": 200, "content": extracted_text}

        return Response(
            content="Cant extract text", status_code=500, media_type="text/plain"
        )

    def extract_text_from_document(self, file_content):
        file_like_object = BytesIO(file_content)
        document = Document(file_like_object)
        text = []
        for para in document.paragraphs:
            text.append(para.text)
        return " ".join(text)

    def process_image(self, image: Image, index: int):
        buffer = io.BytesIO()
        image.save(buffer, format="jpeg", subsampling=0, quality=90)
        img_data = buffer.getvalue()
        img_size_mb = len(img_data) / pow(10, 6)

        # Check if the image size is larger than 10MB and adjust quality if necessary
        if img_size_mb >= 10:
            buffer = io.BytesIO()
            image.save(buffer, format="jpeg", subsampling=0, quality=50)
            img_data = buffer.getvalue()

        res = self.textract_client.detect_document_text(Document={"Bytes": img_data})
        return index, res
