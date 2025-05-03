# app/api/users.py
from fastapi import APIRouter, Depends, HTTPException
from app.core.security import get_current_user, hash_password
from app.db.client import get_db
from app.constants import ROLE_ADMIN, ROLE_RECRUITER
from app.models.schemas import UserProfileResponse, UserProfileUpdateRequest, TeamMemberResponse
from bson import ObjectId

router = APIRouter(prefix="/users", tags=["Users"])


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


# Get own profile
@router.get("/me", response_model=UserProfileResponse)
def get_my_profile(current_user: dict = Depends(get_current_user)):
    return UserProfileResponse(
        full_name=current_user["full_name"],
        email=current_user["email"],
        company_name=current_user["company_name"],
        designation=current_user["designation"],
        role=current_user["role"],
        created_at=current_user["created_at"]
    )


# Update own profile
@router.put("/me", response_model=UserProfileResponse)
def update_my_profile(update: UserProfileUpdateRequest, current_user: dict = Depends(get_current_user)):
    db = get_db()

    update_data = {}
    if update.full_name:
        update_data["full_name"] = update.full_name
    if update.designation:
        update_data["designation"] = update.designation
    if update.password:
        update_data["password"] = hash_password(update.password)

    if update_data:
        db["users"].update_one({"_id": ObjectId(current_user["_id"])}, {"$set": update_data})

    # Fetch updated user
    user = db["users"].find_one({"_id": ObjectId(current_user["_id"])})

    return UserProfileResponse(
        full_name=user["full_name"],
        email=user["email"],
        company_name=user["company_name"],
        designation=user["designation"],
        role=user["role"],
        created_at=user["created_at"]
    )


# Get Team Members
@router.get("/team", response_model=list[TeamMemberResponse])
def get_team_members(current_user: dict = Depends(get_current_user)):
    db = get_db()

    team_members = db["users"].find({
        "company_name": current_user["company_name"]
    })

    return [
        TeamMemberResponse(
            full_name=member["full_name"],
            email=member["email"],
            role=member["role"],
            created_at=member["created_at"]
        )
        for member in team_members
    ]



