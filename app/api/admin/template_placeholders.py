from fastapi import APIRouter, HTTPException, Depends
from bson import ObjectId
from pydantic import BaseModel
from typing import Optional, List

from app.db.client import get_db
from app.core.security import require_role
from app.models.schemas import PlaceholderResponse, Placeholder

router = APIRouter(
    prefix="/admin/template-placeholders",
    tags=["Admin Template Placeholders"]
)

@router.get("/", response_model=List[PlaceholderResponse])
def list_placeholders(current_user: dict = Depends(require_role(["Admin"]))):
    """
    Get all placeholders (Admin Only).
    """
    db = get_db()
    placeholders = list(db.template_placeholders.find({}))

    return [
        PlaceholderResponse(
            id=str(p["_id"]),
            key=p["key"],
            description=p["description"]
        )
        for p in placeholders
    ]

# -------------------- Add Placeholder --------------------

@router.post("/", response_model=PlaceholderResponse)
def add_placeholder(data: Placeholder, current_user: dict = Depends(require_role(["Admin"]))):
    """
    Add new placeholder (Admin Only).
    """
    db = get_db()

    existing = db.template_placeholders.find_one({"key": data.key})
    if existing:
        raise HTTPException(status_code=400, detail="Placeholder key already exists")

    placeholder_data = data.dict()
    result = db.template_placeholders.insert_one(placeholder_data)

    return PlaceholderResponse(
        id=str(result.inserted_id),
        key=data.key,
        description=data.description
    )

# -------------------- Update Placeholder --------------------

@router.put("/{placeholder_id}", response_model=PlaceholderResponse)
def update_placeholder(placeholder_id: str, data: Placeholder, current_user: dict = Depends(require_role(["Admin"]))):
    """
    Update placeholder (Admin Only).
    """
    db = get_db()

    result = db.template_placeholders.update_one(
        {"_id": ObjectId(placeholder_id)},
        {"$set": data.dict()}
    )

    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Placeholder not found")

    return PlaceholderResponse(
        id=placeholder_id,
        key=data.key,
        description=data.description
    )

# -------------------- Delete Placeholder --------------------

@router.delete("/{placeholder_id}")
def delete_placeholder(placeholder_id: str, current_user: dict = Depends(require_role(["Admin"]))):
    """
    Delete placeholder (Admin Only).
    """
    db = get_db()

    result = db.template_placeholders.delete_one({"_id": ObjectId(placeholder_id)})

    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Placeholder not found or already deleted")

    return {"message": "Placeholder deleted"}
