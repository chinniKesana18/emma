# app/api/users.py
from fastapi import APIRouter, Depends, HTTPException
from app.core.security import get_current_user, hash_password, require_role
from app.db.client import get_db
from app.constants import ROLE_ADMIN, ROLE_RECRUITER
from app.models.schemas import UserProfileResponse, UserProfileUpdateRequest, TeamMemberResponse
from bson import ObjectId
from datetime import timezone, datetime
from zoneinfo import ZoneInfo

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/admin-or-recruiter")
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

    # Convert UTC datetime to IST before returning
    created_at_utc = user["created_at"]
    created_at_ist = created_at_utc.astimezone(ZoneInfo("Asia/Kolkata"))

    print("Updated user profile:", created_at_ist)
    return UserProfileResponse(
        full_name=user["full_name"],
        email=user["email"],
        company_name=user["company_name"],
        designation=user["designation"],
        role=user["role"],
        created_at=created_at_ist
    )


# Get Team Members
# @router.get("/team", response_model=list[TeamMemberResponse])
# def get_team_members(current_user: dict = Depends(get_current_user)):
#     db = get_db()
#
#     team_members = db["users"].find({
#         "company_name": current_user["company_name"]
#     })
#
#     return [
#         TeamMemberResponse(
#             full_name=member["full_name"],
#             email=member["email"],
#             role=member["role"],
#             is_active=member.get("is_active"),  # Default to True for existing users
#             last_login_at=member.get("last_login_at"),  # Will be None if never logged in
#             created_at=member["created_at"]
#         )
#         for member in team_members
#     ]


@router.get("/team")
def get_team_members_relative_time(current_user: dict = Depends(get_current_user)):
    """Get team members with relative time descriptions"""


    db = get_db()
    current_time = datetime.now(timezone.utc)

    team_members = db["users"].find({
        "company_name": current_user["company_name"]
    })

    def get_relative_time(date_obj):
        """Convert datetime to relative time description"""
        if not date_obj:
            return "Never"

        # Ensure date_obj is timezone-aware
        if date_obj.tzinfo is None:
            date_obj = date_obj.replace(tzinfo=timezone.utc)

        diff = current_time - date_obj
        days = diff.days

        if days == 0:
            hours = diff.seconds // 3600
            if hours == 0:
                minutes = diff.seconds // 60
                return f"{minutes} minutes ago" if minutes > 1 else "Just now"
            return f"{hours} hours ago" if hours > 1 else "1 hour ago"
        elif days == 1:
            return "Yesterday"
        elif days < 7:
            return f"{days} days ago"
        elif days < 30:
            weeks = days // 7
            return f"{weeks} weeks ago" if weeks > 1 else "1 week ago"
        else:
            return date_obj.strftime("%Y-%m-%d")

    return [
        {
            "full_name": member["full_name"],
            "email": member["email"],
            "role": member["role"],
            "is_active": member.get("is_active"),
            "last_login_display": get_relative_time(member.get("last_login_at")),
            "last_login_date": member.get("last_login_at").strftime("%Y-%m-%d") if member.get(
                "last_login_at") else None,
            "created_at": member["created_at"].strftime("%Y-%m-%d"),
            "member_since": get_relative_time(member["created_at"])
        }
        for member in team_members
    ]


@router.patch("/team/{user_email}/status")
def update_team_member_status(
        user_email: str,
        is_active: bool,
        current_user: dict = Depends(require_role(["Admin"]))
):
    """Admin endpoint to activate/deactivate team members"""
    db = get_db()

    # Make sure the user being updated is from the same company
    target_user = db["users"].find_one({
        "email": user_email
    })

    if not target_user:
        raise HTTPException(status_code=404, detail="Team member not found")

    # Update the user status
    result = db["users"].update_one(
        {"email": user_email},
        {
            "$set": {
                "is_active": is_active,
                "status_updated_at": datetime.now(timezone.utc),
                "status_updated_by": current_user["email"]
            }
        }
    )

    if result.modified_count > 0:
        status = "activated" if is_active else "deactivated"
        return {"message": f"User {user_email} has been {status}"}
    else:
        raise HTTPException(status_code=400, detail="Failed to update user status")



