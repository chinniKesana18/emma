import requests,os
from datetime import datetime, timezone
from dotenv import load_dotenv
from app.core.logger import logger

load_dotenv()

JD_PARSER_URL = os.getenv("JD_PARSER_URL")
def parse_and_create_job(payload, db, project_id):
    jd_parser_payload = {
        "jd": payload.jd,
    }

    try:
        jd_response = requests.post(JD_PARSER_URL, json=jd_parser_payload)
        jd_response.raise_for_status()
        jd_data = jd_response.json().get("data", {})
        print(f"JD parsing response: {jd_data}")
    except Exception as e:
        logger.warning(f"JD parsing failed: {str(e)}")
        jd_data = {}

    experience_years = payload.experience / 12 if payload.experience else 0
    experience_required = f"{experience_years:.1f} years" if experience_years > 0 else "Fresher"

    job_doc = {
        "job_title": jd_data.get("job_title", f"Pipeline {payload.pipelineid} Position"),
        "job_description": jd_data.get("job_description", payload.jd),
        "roles_and_responsibilities": "\n".join(jd_data.get("responsibilities", [])) or payload.jd,
        "experience_required": jd_data.get("required_experience", experience_required),
        "skills_required": ", ".join(jd_data.get("required_skills", payload.skills)) if jd_data.get("required_skills") else "As per JD",
        #"skills_required": ", ".join(payload.skills) if payload.skills else "As per JD",
        "qualification_required": (", ".join(jd_data["qualification_required"])if isinstance(jd_data.get("qualification_required"), list)else jd_data.get("qualification_required", "As per requirement")),
        "certifications": None,
        "job_location": jd_data.get("location", "To be discussed"),
        "job_shift": jd_data.get("job_shift", "To be discussed"),
        "work_mode": jd_data.get("work_mode", "To be discussed"),
        "company_name": "Hirewand Client",
        "company_description": "Client company via Hirewand ATS",
        "company_website": None,
        "interview_process": "Pre-screening via Emma AI",
        "why_join_us": "Great opportunity via Hirewand",
        "project_id": project_id,
        "created_at": datetime.now(timezone.utc),
        "integration_source": "hirewand",
        "hirewand_pipeline_id": payload.pipelineid,
        "ats_jobid": payload.jobid,
    }

    logger.info(f"Creating job for new project {project_id}")
    job_id = db.jobs.insert_one(job_doc).inserted_id
    return job_id
