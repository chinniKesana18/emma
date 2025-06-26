import os
from fastapi import APIRouter, Depends, HTTPException
from app.core.security import require_role, hash_password
from app.db.client import get_db
from app.models.schemas import (
    UserProfileResponse,
    AdminUserUpdateRequest,
    UserInviteRequest,
    TeamMemberResponse
)
from bson import ObjectId
from datetime import datetime, timezone, timedelta
from fastapi import status
from fastapi import BackgroundTasks
from app.services.connectorio import send_connectorio_email
from app.core.security import generate_invite_token
from typing import List, Dict
from dotenv import load_dotenv

load_dotenv()

router = APIRouter(prefix="/admin/users", tags=["Admin Users"])


# Get all users (across companies) → Admin Only
@router.get("/", response_model=list[UserProfileResponse])
def get_all_users(current_user: dict = Depends(require_role(["Admin"]))):
    db = get_db()
    users = db["users"].find()
    return [
        UserProfileResponse(
            full_name=user.get("full_name", "Unknown"),
            email=user.get("email", ""),
            company_name=user.get("company_name", "Unspecified"),
            designation=user.get("designation", "Unspecified"),
            role=user.get("role", "Viewer"),  # Default to lowest privilege
            created_at=user.get("created_at", datetime.now(timezone.utc))
        )
        for user in users
    ]


@router.get("/all-users-raw", response_model=List[Dict])  # Returns raw MongoDB documents
def get_all_users_raw():
    db = get_db()
    users = list(db["users"].find({}, {"_id": 0}))  # Exclude MongoDB's `_id` by default
    return users


@router.post("/fix-missing-fields")
def fix_missing_fields(current_user: dict = Depends(require_role(["Admin"]))):
    db = get_db()

    # Update all documents missing any required fields
    result = db["users"].update_many(
        {},
        [{
            "$set": {
                "full_name": {"$ifNull": ["$full_name", "Unknown"]},
                "company_name": {"$ifNull": ["$company_name", "Unspecified"]},
                "designation": {"$ifNull": ["$designation", "Unspecified"]},
                "created_at": {"$ifNull": ["$created_at", datetime.now(timezone.utc)]},
                "is_active": {"$ifNull": ["$is_active", True]}
            }
        }]
    )

    # Get stats about what was fixed
    stats = {
        "total_modified": result.modified_count,
        "details": {
            "fixed_full_name": db["users"].count_documents({"full_name": "Unknown"}),
            "fixed_company_name": db["users"].count_documents({"company_name": "Unspecified"}),
            "fixed_created_at": db["users"].count_documents({
                "created_at": {"$gte": datetime.now(timezone.utc) - timedelta(minutes=1)}
            })
        }
    }

    return {
        "message": "Missing fields fixed successfully",
        "stats": stats
    }


# Invite a new user → Admin Only
@router.post("/invite", status_code=201)
async def invite_user(
        invite_data: UserInviteRequest,
        background_tasks: BackgroundTasks,
        current_user: dict = Depends(require_role(["Admin"]))
):
    db = get_db()

    # Check if user exists
    if db.users.find_one({"email": invite_data.email}):
        raise HTTPException(status_code=400, detail="User already exists")

    # Generate token
    token = generate_invite_token(
        email=invite_data.email,
        company_name=invite_data.company_name,
        role=invite_data.role
    )

    URL = os.getenv("FRONTEND_URL")

    print(URL)

    invitation_link = f"{URL}/register?token={token}"

    # Prepare email content
    email_body = f"""
    <p>You have been invited to join {invite_data.company_name} as {invite_data.role}.</p>
    <p>Please click the link below to complete your registration:</p>
    <p><a href="{invitation_link}">Complete Registration</a></p>
    <p>This link will expire in 24 hours.</p>
    """

    # Send email via ConnectorIO
    background_tasks.add_task(
        send_connectorio_email,
        subject=f"Invitation to join {invite_data.company_name}",
        body=email_body,
        toRecieptents=[invite_data.email]
    )

    return {
        "message": "Invitation sent successfully",
        "invitation_link": invitation_link,  # Optional for frontend
        "token": token,  # Explicitly return token for testing,
        "user_email": invite_data.email
    }


# Get all users from a specific company → Admin Only
@router.get("/company/{company_name}", response_model=list[TeamMemberResponse])
def get_company_users(
        company_name: str,
        current_user: dict = Depends(require_role(["Admin"]))
):
    db = get_db()
    users = db["users"].find({"company_name": company_name})
    return [
        TeamMemberResponse(
            full_name=user["full_name"],
            email=user["email"],
            role=user["role"],
            created_at=user["created_at"]
        )
        for user in users
    ]


# Update user role → Admin Only
@router.patch("/{user_id}/role")
def update_user_role(
        user_id: str,
        role_update: dict,  # Expecting {"role": "new_role"}
        current_user: dict = Depends(require_role(["Admin"]))
):
    db = get_db()

    valid_roles = ["Admin", "Recruiter", "Viewer"]
    if "role" not in role_update or role_update["role"] not in valid_roles:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role. Must be one of: {', '.join(valid_roles)}"
        )

    result = db["users"].update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"role": role_update["role"]}}
    )

    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")

    return {"message": "User role updated successfully"}


# Delete a user by user ID → Admin Only
@router.delete("/{user_id}")
def delete_user(user_id: str, current_user: dict = Depends(require_role(["Admin"]))):
    db = get_db()
    result = db["users"].delete_one({"_id": ObjectId(user_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": "User deleted successfully"}


@router.put("/{user_id}", response_model=UserProfileResponse)
def admin_update_user(
        user_id: str,
        update: AdminUserUpdateRequest,
        current_user: dict = Depends(require_role(["Admin"]))
):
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