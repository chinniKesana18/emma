# app/api/scripts.py

from fastapi import APIRouter, HTTPException, Depends
from bson import ObjectId
import datetime
from app.models.schemas import ScriptUpdateRequest


from app.core.security import get_current_user
from app.db.client import get_db

router = APIRouter()



@router.get("/scripts/{script_id}")
def get_script(script_id: str, current_user: dict = Depends(get_current_user)):
    db = get_db()
    script = db.scripts.find_one({"_id": ObjectId(script_id)})
    if not script:
        raise HTTPException(status_code=404, detail="Script not found")
    return {
        "script_id": str(script["_id"]),
        "job_id": script.get("job_id"),
        "script": script.get("script"),
        "edited_by": script.get("edited_by"),
        "updated_at": script.get("updated_at")
    }

@router.put("/scripts/{script_id}")
def update_script(script_id: str, data: ScriptUpdateRequest, current_user: dict = Depends(get_current_user)):
    db = get_db()
    script = db.scripts.find_one({"_id": ObjectId(script_id)})
    if not script:
        raise HTTPException(status_code=404, detail="Script not found")

    # Save current version to history
    history_entry = {
        "script": script["script"],
        "tag": script.get("tag"),
        "edited_by": script.get("edited_by"),
        "timestamp": script.get("updated_at", datetime.datetime.now(datetime.UTC)),
        "comment": script.get("comment")
    }
    db.scripts.update_one(
        {"_id": ObjectId(script_id)},
        {"$push": {"history": history_entry}}
    )

    # Update script
    db.scripts.update_one(
        {"_id": ObjectId(script_id)},
        {"$set": {
            "script": data.script,
            "tag": data.tag or "latest",
            "edited_by": current_user["username"],
            "updated_at": datetime.datetime.now(datetime.UTC),
            "comment": data.comment
        }}
    )
    return {"message": "Script updated successfully."}

@router.get("/scripts/{script_id}/versions")
def list_versions(script_id: str, current_user: dict = Depends(get_current_user)):
    db = get_db()
    script = db.scripts.find_one({"_id": ObjectId(script_id)}, {"history": 1})
    if not script:
        raise HTTPException(status_code=404, detail="Script not found")
    return script.get("history", [])

@router.post("/scripts/{script_id}/rollback/{version_index}")
def rollback_script(script_id: str, version_index: int, current_user: dict = Depends(get_current_user)):
    db = get_db()
    script = db.scripts.find_one({"_id": ObjectId(script_id)})
    if not script or "history" not in script or version_index >= len(script["history"]):
        raise HTTPException(status_code=404, detail="Invalid version index")

    previous = script["history"][version_index]

    db.scripts.update_one(
        {"_id": ObjectId(script_id)},
        {"$set": {
            "script": previous["script"],
            "tag": previous.get("tag", f"v{version_index}"),
            "edited_by": current_user["username"],
            "updated_at": datetime.datetime.now(datetime.UTC),
            "comment": f"Rolled back to version {version_index}"
        }}
    )

    return {"message": f"Rolled back to version {version_index}"}
