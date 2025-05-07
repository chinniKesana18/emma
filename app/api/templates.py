from fastapi import APIRouter, HTTPException, Depends
from bson import ObjectId
from datetime import datetime, timezone
from jinja2 import Template

from app.core.logger import logger
from app.db.client import get_db
from app.core.security import get_current_user
from app.models.schemas import TemplatePreviewRequest, TemplateCreateRequest, TemplateUpdateRequest
from app.utils.placeholder_helper import get_placeholder_sample_data

router = APIRouter(
    prefix="/templates",
    tags=["Templates"]
)


# ---------------------------
# Create Template
# ---------------------------
@router.post("/create")
def create_template(data: TemplateCreateRequest, current_user: dict = Depends(get_current_user)):
    """
    Create a new template.
    """
    db = get_db()
    template_data = data.dict()
    template_data["created_by"] = current_user["email"]
    template_data["created_at"] = datetime.now(timezone.utc)

    template_id = db.templates.insert_one(template_data).inserted_id
    return {"message": "Template created", "template_id": str(template_id)}


# ---------------------------
# List Templates (without body)
# ---------------------------
@router.get("")
def list_templates():
    """
    List all templates (without full template body).
    """
    db = get_db()
    templates = list(db.templates.find({}, {"template": 0}))
    for t in templates:
        t["_id"] = str(t["_id"])
    return {"templates": templates}


# ---------------------------
# Get Template by ID
# ---------------------------
@router.get("/{template_id}")
def get_template(template_id: str):
    """
    Get full template details by ID.
    """
    db = get_db()

    try:
        template = db.templates.find_one({"_id": ObjectId(template_id)})
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid template ID")

    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    template["_id"] = str(template["_id"])
    return template


# ---------------------------
# Update Template
# ---------------------------
@router.put("/{template_id}")
def update_template(template_id: str, update_data: TemplateUpdateRequest):
    """
    Update template fields.
    """
    db = get_db()
    updates = {k: v for k, v in update_data.dict().items() if v is not None}
    updates["updated_at"] = datetime.now(timezone.utc)

    result = db.templates.update_one({"_id": ObjectId(template_id)}, {"$set": updates})
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Template not updated")

    return {"message": "Template updated"}


# ---------------------------
# Delete Template
# ---------------------------
@router.delete("/{template_id}")
def delete_template(template_id: str):
    """
    Delete template by ID.
    """
    db = get_db()

    result = db.templates.delete_one({"_id": ObjectId(template_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Template not found or already deleted")

    return {"message": "Template deleted"}



# ---------------------------
# Preview Template (Render with Placeholder Sample Data)
# ---------------------------
@router.post("/preview")
def preview_template(data: TemplatePreviewRequest):
    """
    Preview template using sample data (dynamic placeholders).
    """
    sample_data = get_placeholder_sample_data()

    try:
        template = Template(data.template)
        preview = template.render(**sample_data)
        return {"preview": preview}
    except Exception as e:
        logger.exception("Template rendering failed.")
        raise HTTPException(status_code=400, detail=f"Template rendering error: {str(e)}")
