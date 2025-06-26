from jinja2 import Template

def generate_script_text(candidate: dict, job: dict, template_str: str) -> str:
    template = Template(template_str)
    return template.render(
        candidate_id=candidate["_id"],
        candidate_name=candidate["name"],
        candidate_email=candidate["email"],
        candidate_qualification=candidate.get("qualification", "Not provided"),
        job_title=job["job_title"],
        job_description=job["job_description"],
        salary_range=job.get("salary_range", "To be discussed"),
        skills_required=job["skills_required"],
        qualification_required=job["qualification_required"],
        certifications=job.get("certifications", "N/A"),
        job_location=job["job_location"],
        job_shift=job["job_shift"],
        company_name=job["company_name"],
        company_description=job["company_description"],
        company_website=job["company_website"],
        why_join_us=job["why_join_us"]
    )
