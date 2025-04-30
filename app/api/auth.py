# app/api/auth.py

import os
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import OAuth2PasswordRequestForm
from app.models.schemas import UserRegisterModel
from app.core.security import create_access_token, authenticate_user, hash_password
from app.db.client import get_db

router = APIRouter()
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 60))


@router.post("/register")
def register_user(user: UserRegisterModel):
    db = get_db()

    # Check if email already exists
    if db["users"].find_one({"email": user.email}):
        raise HTTPException(status_code=400, detail="Email already registered")

    # Hash the password before storing
    hashed_password = hash_password(user.password)

    user_doc = {
        "full_name": user.full_name,
        "email": user.email,
        "company_name": user.company_name,
        "designation": user.designation,
        "role": user.role,  # "Admin", "Recruiter", or "Viewer"
        "password": hashed_password,
        "created_at": datetime.now(timezone.utc)
    }

    db["users"].insert_one(user_doc)
    return {"message": "User registered successfully"}


@router.post("/token")
def login(form_data: OAuth2PasswordRequestForm = Depends()):

    email = form_data.username
    password = form_data.password

    user = authenticate_user(email, password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    access_token = create_access_token(
        data={"sub": user["email"], "role": user["role"]},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    return {"access_token": access_token, "token_type": "bearer"}