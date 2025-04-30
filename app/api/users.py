# app/api/users.py
from fastapi import APIRouter, Depends, HTTPException
from app.core.security import get_current_user
from app.db.client import get_db
from app.constants import ROLE_ADMIN, ROLE_RECRUITER

router = APIRouter()


@router.get("/users/admin-or-recruiter")
def get_admin_or_recruiter_users(current_user: dict = Depends(get_current_user)):
    db = get_db()
    query = {"role": {"$in": [ROLE_ADMIN, ROLE_RECRUITER]}}
    projection = {"full_name": 1, "_id": 0}
    users = list(db["users"].find(query, projection))
    names = [user["full_name"] for user in users]

    if not names:
        raise HTTPException(status_code=404, detail="No Admin or Recruiter users found")

    return {"names": names}
