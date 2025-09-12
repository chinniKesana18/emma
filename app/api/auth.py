import os
import random
import string
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, HTTPException, Depends, status, BackgroundTasks
from fastapi.security import OAuth2PasswordRequestForm

from app.models.schemas import (
    UserRegisterModel,
    PasswordResetRequest,
    PasswordResetOTP,
    UserCompleteRegistration
)
from app.core.security import (
    create_access_token,
    authenticate_user,
    hash_password,
    verify_invite_token
)
from app.db.client import get_db
from app.core.logger import logger
from app.services.connectorio import send_connectorio_email
import pytz
from pymongo.database import Database

# If using Redis instead of in-memory:
# from app.services.redis_helper import redis_client

router = APIRouter(tags=["Registration"])
ACCESS_TOKEN_EXPIRE_MINUTES = 43200  # 30 days

reset_otp_store = {}  # Use Redis or DB in production


@router.post("/register")
def register_user(user: UserRegisterModel, db: Database = Depends(get_db)):
    if db["users"].find_one({"email": user.email}):
        raise HTTPException(status_code=400, detail="Email already registered")

    hashed_password = hash_password(user.password)

    ist = pytz.timezone("Asia/Kolkata")
    now_ist = datetime.now(ist)
    created_at_str = now_ist.strftime("%Y-%m-%d %H:%M:%S %Z%z")

    user_doc = {
        "full_name": user.full_name,
        "email": user.email,
        "company_name": user.company_name,
        "designation": user.designation,
        "role": user.role,
        "password": hashed_password,
        "is_active": False,
        "created_at": created_at_str
    }

    db["users"].insert_one(user_doc)
    return {"message": "User registered successfully. Please wait for admin approval."}


@router.post("/token")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Database = Depends(get_db)):
    email = form_data.username
    password = form_data.password

    user = authenticate_user(email, password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if not user.get("is_active", False):
        raise HTTPException(status_code=403, detail="Your account is deactivated. Contact admin.")

    current_time = datetime.now(timezone.utc)
    try:
        db.users.update_one({"email": email}, {"$set": {"last_login_at": current_time}})
        logger.info(f"User {email} logged in successfully")
    except Exception as e:
        logger.error(f"Login time update failed for {email}: {str(e)}")

    access_token = create_access_token(
        data={"sub": user["email"], "role": user["role"]},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/complete-registration", status_code=201)
def complete_registration(data: UserCompleteRegistration, db: Database = Depends(get_db)):
    try:
        token_data = verify_invite_token(data.token)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid or expired token")

    if db.users.find_one({"email": token_data["email"]}):
        raise HTTPException(status_code=400, detail="User already registered")

    user_data = {
        "email": token_data["email"],
        "company_name": token_data["company_name"],
        "role": token_data["role"],
        "full_name": data.full_name,
        "designation": data.designation,
        "password": hash_password(data.password),
        "created_at": datetime.now(timezone.utc),
        "is_active": True
    }

    result = db["users"].insert_one(user_data)
    return {
        "message": "Registration complete. Please log in.",
        "user_id": str(result.inserted_id)
    }


@router.post("/forgot-password/otp")
def send_otp(request: PasswordResetRequest, background_tasks: BackgroundTasks, db: Database = Depends(get_db)):
    user = db["users"].find_one({"email": request.email})
    if not user:
        # Always respond with the same message to prevent email discovery
        return {"message": "If this email is registered, an OTP has been sent."}

    otp = ''.join(random.choices(string.digits, k=6))
    expiry = datetime.now(timezone.utc) + timedelta(minutes=10)

    reset_otp_store[request.email] = {"otp": otp, "expires_at": expiry}
    # redis_client.setex(request.email, 600, otp)  # alternative if using Redis

    background_tasks.add_task(
        send_connectorio_email,
        subject="Your OTP Code",
        body=f"Your OTP is: {otp}",
        toRecipients=[request.email]
    )

    return {"message": "If this email is registered, an OTP has been sent."}


@router.post("/reset-password/otp")
def reset_password_otp(data: PasswordResetOTP, db: Database = Depends(get_db)):
    entry = reset_otp_store.get(data.email)

    if not entry or entry["otp"] != data.otp or datetime.now(timezone.utc) > entry["expires_at"]:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")

    hashed_pw = hash_password(data.new_password)
    db["users"].update_one({"email": data.email}, {"$set": {"password": hashed_pw}})
    del reset_otp_store[data.email]
    # redis_client.delete(data.email)

    return {"message": "Password reset successful."}
