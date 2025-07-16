from datetime import datetime, timezone, timedelta

from fastapi import HTTPException

from app.db.client import get_db
from app.models.hirewand_model import HireWandPayload
from typing import Annotated
from fastapi import APIRouter, Depends
from app.models.schemas import User
from app.core.security import create_access_token,get_current_user
from app.core.logger import logger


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
    

@router.post("/generate_api_key")
def generate_api_key(current_user: dict = Depends(get_current_user)):
    try:
        access_token_expires = timedelta(days=1)
        access_token = create_access_token(
            data={
                "sub": current_user["email"],
                "type": "api_key"
            },
            expires_delta=access_token_expires
        )
        return {"api_key": access_token}
    except Exception as e:
        logger.error(f"Error in generate_api_key: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to generate API key")


