from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pymongo import MongoClient
from typing import Optional, List
from datetime import datetime, time
import json
import re

app = FastAPI()

# MongoDB connection
client = MongoClient("mongodb://localhost:27017/")
db = client["employee_time_db"]
collection = db["employee_schedules"]

# Set up templates
templates = Jinja2Templates(directory="templates")

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.post("/api/save")
async def save_data(
    request: Request,
    name: str = Form(...),
    email: str = Form(...),
    working_hours: str = Form(...),
    break_hours: str = Form(...),
    leave_dates: str = Form(""),
    skills: str = Form(...),
    phone: str = Form(...),
    phone_code: Optional[str] = Form(""),
    comments: Optional[str] = Form(None)
):
    try:
        # Parse JSON strings for time ranges
        working_hours_list = json.loads(working_hours)
        break_hours_list = json.loads(break_hours)
        
        # Parse leave dates (comma-separated)
        leave_dates_list = [d.strip() for d in leave_dates.split(",") if d.strip()]
        
        # Process phone number (remove all non-digit characters except +)
        cleaned_phone = re.sub(r'[^\d+]', '', phone)
        if phone_code:
            full_phone = f"{phone_code}{cleaned_phone}"
        else:
            full_phone = cleaned_phone
        
        # Prepare data for MongoDB
        data = {
            "name": name,
            "email": email,
            "working_hours": working_hours_list,
            "break_hours": break_hours_list,
            "leave_dates": leave_dates_list,
            "skills": [s.strip() for s in skills.split(",")],
            "phone": full_phone,
            "comments": comments,
            "created_at": datetime.now()
        }
        
        # Insert into MongoDB
        result = collection.insert_one(data)
        
        return JSONResponse({
            "status": "success",
            "message": "Employee schedule saved successfully",
            "inserted_id": str(result.inserted_id)
        }, status_code=201)
    
    except Exception as e:
        return JSONResponse({
            "status": "error",
            "message": str(e)
        }, status_code=500)

@app.get("/api/data")
async def get_data():
    try:
        # Format data for response
        records = []
        for record in collection.find({}, {"_id": 0}):
            # Convert datetime objects to strings
            if "created_at" in record:
                record["created_at"] = record["created_at"].strftime("%Y-%m-%d %H:%M:%S")
            records.append(record)
        
        return JSONResponse({
            "status": "success",
            "data": records
        })
    except Exception as e:
        return JSONResponse({
            "status": "error",
            "message": str(e)
        }, status_code=500)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)