import json
from typing_extensions import Annotated
import os
from pymongo import MongoClient
from dotenv import load_dotenv
import json

load_dotenv()

mongo_uri = os.getenv("MONGO_URI")
client = MongoClient(mongo_uri)
user_collection = client["ATS"]

def subparameter_scores(max_score: int, num_subfields: int = 4) -> list[int]:
    if max_score <= 0:
        raise ValueError("Max score must be positive.")
    if num_subfields not in {1, 2, 3, 4}:
        raise ValueError("Number of sub-fields must be between 1 and 4.")
    if max_score < num_subfields:
        raise ValueError("Max score must be at least equal to number of sub-fields to avoid zero scores.")

    # Start by giving each subfield a minimum score of 1
    sub_scores = [1] * num_subfields
    remaining_score = max_score - num_subfields

    # Create descending ratios for distributing the remaining score
    ratios = list(range(num_subfields, 0, -1))
    total_ratio = sum(ratios)

    # Distribute remaining score proportionally based on ratios
    if remaining_score > 0:
        additional_scores = [round(remaining_score * r / total_ratio) for r in ratios]
        
        # Add the additional scores to base scores
        for i in range(num_subfields):
            sub_scores[i] += additional_scores[i]
        
        # Adjust for rounding errors by modifying the largest component
        delta = max_score - sum(sub_scores)
        if delta != 0:
            sub_scores[0] += delta  # Prioritize the first (highest weighted) sub-field

    return sub_scores

async def get_configuration(
    config_type: Annotated[str, "Type (scoring/agent_weights)"],
    config_name: Annotated[str, "Name of the configuration"]
) -> str:
    """Generic getter for any configuration type"""
    try:
        db = user_collection
        config_coll = db["configurations"]

        config_doc = config_coll.find_one({
            "config_type": config_type,
            "config_name": config_name
        })
        if config_doc:
            config_doc.pop("_id", None)
            return json.dumps(config_doc, default=str)
        return f"Configuration '{config_name}' not found"
    except Exception as ex:
        return f"Error retrieving configuration: {str(ex)}"