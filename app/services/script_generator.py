# from jinja2 import Template
# from app.utils.template_helpers import generate_greetings_section, generate_candidate_context, generate_notes_section

# def generate_script_text(candidate: dict, job: dict, template_str: str) -> str:
#      # Step 1: Inject greetings/context/notes placeholders
#     template_str = template_str \
#         .replace("{{greetings}}", generate_greetings_section()) \
#         .replace("{{candidate_context}}", generate_candidate_context(candidate, job)) \
#         .replace("{{notes}}", generate_notes_section())

#     template = Template(template_str)
    
#     return template.render(
#         candidate_id=candidate["_id"],
#         candidate_name=candidate["name"],
#         candidate_email=candidate["email"],
#         candidate_qualification=candidate.get("qualification", "Not provided"),
#         job_title=job["job_title"],
#         job_description=job["job_description"],
#         salary_range=job.get("salary_range", "To be discussed"),
#         skills_required=job["skills_required"],
#         qualification_required=job["qualification_required"],
#         certifications=job.get("certifications", "N/A"),
#         job_location=job["job_location"],
#         job_shift=job["job_shift"],
#         company_name=job["company_name"]

#     )


from jinja2 import Template
from app.utils.template_helpers import generate_greetings_section, generate_candidate_context, generate_notes_section

def generate_script_text(candidate: dict, job: dict, template_str: str) -> str:
    # Generate all dynamic sections with actual values (no Jinja placeholders left)
    greetings_content = generate_greetings_section(
        candidate_name=candidate["name"],
        company_name=job["company_name"],
        job_title=job["job_title"],
        job_location=job["job_location"]
    )
    
    candidate_context_content = generate_candidate_context(candidate, job)

    notes_content = generate_notes_section()

    # Replace all placeholders with fully rendered content
    fully_rendered_template = template_str \
        .replace("{{greetings}}", greetings_content) \
        .replace("{{candidate_context}}", candidate_context_content) \
        .replace("{{notes}}", notes_content)

    # If there are NO other Jinja variables left, just return the string
    if "{{" not in fully_rendered_template:
        return fully_rendered_template
    
    # If there are remaining Jinja variables, render them (but likely unnecessary)
    return Template(fully_rendered_template).render()