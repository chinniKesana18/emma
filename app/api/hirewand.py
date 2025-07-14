from datetime import datetime, timezone

from fastapi import HTTPException, APIRouter

from app.db.client import get_db
from app.models.hirewand_model import HireWandPayload


router = APIRouter(
    prefix="/ats",
    tags=["hirewand"]
)


@router.post("/hirewand")
async def ats_hirewand(payload: HireWandPayload):
    try:
        db = get_db()
        data_to_insert = payload.model_dump()
        data_to_insert["created_at"] = datetime.now(timezone.utc)

        result =db.hirewand_data.insert_one(data_to_insert)

        return {
            "message": "Candidate data saved successfully",
            "id": str(result.inserted_id)
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
