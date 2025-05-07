from fastapi import APIRouter, Depends, HTTPException
from app.core.security import get_current_user, require_role, hash_password
from app.db.client import get_db
from app.models.schemas import UserProfileResponse, AdminUserUpdateRequest
from bson import ObjectId

router = APIRouter(prefix="/admin/users", tags=["Admin Users"])


# Get all users (across companies) → Admin Only
@router.get("/", response_model=list[UserProfileResponse])
def get_all_users(current_user: dict = Depends(require_role(["Admin"]))):
    db = get_db()

    users = db["users"].find()

    return [
        UserProfileResponse(
            full_name=user["full_name"],
            email=user["email"],
            company_name=user["company_name"],
            designation=user["designation"],
            role=user["role"],
            created_at=user["created_at"]
        )
        for user in users
    ]


# Delete a user by user ID → Admin Only
@router.delete("/{user_id}")
def delete_user(user_id: str, current_user: dict = Depends(require_role(["Admin"]))):
    db = get_db()

    result = db["users"].delete_one({"_id": ObjectId(user_id)})

    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="User not found")

    return {"message": "User deleted successfully"}





@router.put("/{user_id}", response_model=UserProfileResponse)
def admin_update_user(user_id: str, update: AdminUserUpdateRequest, current_user: dict = Depends(require_role(["Admin"]))):
    db = get_db()

    update_data = {}
    if update.full_name:
        update_data["full_name"] = update.full_name
    if update.designation:
        update_data["designation"] = update.designation
    if update.role:
        update_data["role"] = update.role
    if update.password:
        update_data["password"] = hash_password(update.password)

    if update_data:
        db["users"].update_one({"_id": ObjectId(user_id)}, {"$set": update_data})

    user = db["users"].find_one({"_id": ObjectId(user_id)})

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return UserProfileResponse(
        full_name=user["full_name"],
        email=user["email"],
        company_name=user["company_name"],
        designation=user["designation"],
        role=user["role"],
        created_at=user["created_at"]
    )
