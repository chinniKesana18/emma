# db_interface.py
from config import Config

mongo_client = Config.get_mongo_client()
ats_db = mongo_client["ATS"]
resume_db = mongo_client["ResumeParser"]

jd_collection = ats_db["parsed_jds"]
resume_collection = resume_db["parsed_resumes"]

def get_latest_jd():
    """Fetch the most recently saved JD."""
    return jd_collection.find_one(sort=[("created_at", -1)])

def get_all_resumes():
    """Fetch all saved resumes."""
    return list(resume_collection.find())

def get_jd_by_id(jd_id):
    return jd_collection.find_one({"_id": jd_id})

def get_resumes_by_ids(resume_ids):
    return list(resume_collection.find({"_id": {"$in": resume_ids}}))
