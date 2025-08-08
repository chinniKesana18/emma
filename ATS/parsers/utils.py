import json
from typing import Optional, Dict, Any
import dirtyjson
    
def extract_pdf_text_from_ocr(ocr_data: list) -> list:
    if isinstance(ocr_data, list):
        pdf_text = []
        for page in ocr_data:
            page_number = page.get('page_number', 'Unknown')
            page_text = " ".join([block.get('Text', '') for block in page.get('page_blocks', [])])
            pdf_text.append({"page_number": page_number, "page_text": page_text})
        return pdf_text
    else:
        raise HTTPException(status_code=500, detail="Invalid OCR response format")

def get_content(chat_history: list[dict[str, Any]], name: str):
    for message in reversed(chat_history):
        content = message["content"]

        if message["name"] != name or not content:
            continue

        if not isinstance(content, str):
            print("JSON Founded")
            return content

        try:
            result = json.loads(content)
        except json.JSONDecodeError:
            try:
                result = dirtyjson.loads(content)
            except Exception as e:
                continue
        except Exception as e:
            continue

        if not result:
            continue
        return result
    
def subparameter_scores(max_score: int, num_subfields: int = 4) -> list[int]:
    if max_score <= 0:
        raise ValueError("Max score must be positive.")
    if num_subfields not in {1, 2, 3, 4}:
        raise ValueError("Number of sub-fields must be between 1 and 4.")
    if max_score < num_subfields:
        raise ValueError("Max score must be at least equal to number of sub-fields to avoid zero scores.")

    sub_scores = [1] * num_subfields
    remaining_score = max_score - num_subfields

    ratios = list(range(num_subfields, 0, -1))
    total_ratio = sum(ratios)

    if remaining_score > 0:
        additional_scores = [round(remaining_score * r / total_ratio) for r in ratios]
        
        for i in range(num_subfields):
            sub_scores[i] += additional_scores[i]
        
        delta = max_score - sum(sub_scores)
        if delta != 0:
            sub_scores[0] += delta

    return sub_scores

