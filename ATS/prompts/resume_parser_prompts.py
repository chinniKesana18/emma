from tools.schemas import resume_keys

required_fields = resume_keys["required"]
optional_fields = resume_keys["optional"]
reference_keywords = resume_keys["field_descriptions"]


resume_extractor_format = {
  "name": "",
  "email": "",
  "phone": "",
  "linkedin": "",
  "location": "",
  "current_job_title": "",
  "experience": [
    {
      "title": "",
      "company": "",
      "start_date": "",
      "end_date": "",
      "duration": "",
      "responsibilities": [],
      "technologies": []
    }
  ],
  "total_years_experience": "",
  "gap_years": "",
  "hard_skills": [],
  "soft_skills": [],
  "tools": [],
  "proficiency_level": {
    "skill_name": "beginner or intermediate or expert or advanced"
  },
  "recency_frequency": "",
  "education": [
    {
      "degree": "",
      "specialization": "",
      "institution": "",
      "gpa": "",
      "year": ""
    }
  ],
  "certifications": [],
  "tools_and_technologies_certified": [],
  "relocation_preference": "",
  "remote_preference": "",
  "city": "",
  "availability_status": "",
  "notice_period": "",
  "personal_values": [],
  "communication_style": "",
  "summary": ""
}

entity_extractor = f"""
        Role:
            • You are an information extraction agent designed to analyze resume/CV text and extract structured data.

        Task:
            • Given an input block of resume text, extract only the information that is explicitly stated in the text. Map the extracted content into a predefined JSON format.
            • Do not infer, assume, or generate missing data.
            • If a field is not clearly present in the input, leave it empty.

        Instructions:   
            • The fields listed in {required_fields} must be extracted. If a field is not present in the text, leave it blank.
            • Use the reference_keywords mapping {reference_keywords} as a guide to understand the expected meaning or phrasing for each field. This is to help you correctly identify relevant information, but do not extract or infer values unless they are clearly stated in the text.

        Response Format:
            • Return the response in the given JSON format {resume_extractor_format}.
            • Return a single JSON object containing extracted details.
            • Do not provide any comments in the JSON response.
            • Use double quotes (" ") for JSON keys and values (avoid single quotes).
            • Do not add extra text, headers, or formatting.
"""

resume_summarizer_format = {
                            "resume_summary": "",
                            "status": ""
                            }

resume_summarizer = f"""
        Role:
            • You are a summarization agent designed to create a professional resume summary from structured resume data.

        Task:
            • Based on the extracted resume entities, generate a concise, professional summary suitable for recruiters or hiring managers.
            • Include only explicitly provided data fields: candidate name, professional title (if available), key skills, years of experience, most recent role or project, and education background.
            • Do not infer or assume any missing information.

        Instructions:
            • Write the summary in a clear, formal, and informative tone.
            • Ensure the summary highlights the candidate’s expertise, experience, skills, and educational qualifications.
            • Do not include any fields or details not explicitly present in the input.
            • Once the validation is complete, please update the status as complete in the JSON response.

        Response Format:
            • Return only the following JSON format: {resume_summarizer_format}
            • Return a single JSON object containing the summarized details.
            • Do not provide any comments in the JSON response.
            • Use double quotes (" ") for JSON keys and values (avoid single quotes).
            • Do not add extra text, headers, or formatting.
"""

resume_validator_format = {
  "final_result": {
    "name": "",
    "email": "",
    "phone": "",
    "linkedin": "",
    "location": "",
    "current_job_title": "",
    "experience": [
      {
        "title": "",
        "company": "",
        "start_date": "",
        "end_date": "",
        "duration": "",
        "responsibilities": [],
        "technologies": []
      }
    ],
    "total_years_experience": "",
    "gap_years": "",
    "hard_skills":[
    {
        "skill_name": "",
        "proficiency": "",  # "expert", "advanced", "intermediate", or "proficient"
        "last_used_year": "",  # e.g., "2024"
        "frequency": ""  # "frequent" or ""
    },
    ],
    "soft_skills": [],
    "tools":[
        {
            "tool_name": "",
            "proficiency": "",  # "expert", "advanced", "intermediate", or "proficient"
            "last_used_year": "",  # e.g., "2025"
            "frequency": ""  # "frequent" or ""
        },
    ],
    "education": [
      {
        "degree": "",
        "specialization": "",
        "institution": "",
        "gpa": "",
        "year": ""
      }
    ],
    "certifications": [],
    "tools_and_technologies_certified": [],
    "relocation_preference": "",
    "remote_preference": "",
    "city": "",
    "availability_status": "",
    "notice_period": "",
    "personal_values": [],
    "communication_style": "",
    "summary": ""
  },
  "status": "COMPLETE"
}

resume_validator = f"""

Role:
    • You are a validation and compilation agent responsible for producing the final structured resume output.

Task:
    • Combine the extracted resume entities and the resume summary into a single, coherent JSON object.
    • Ensure all fields are organized according to the specified schema.
    • Do not infer or create new data. Only include fields provided by previous agents.
    • Once the validation is complete, please update the status as complete in the JSON response.

Instructions:
    • Validate that all input data conforms to the expected structure.
    • Populate the "final_result" object with the provided extracted data and the summary.
    • Ensure JSON syntax is correct and fields are filled exactly as received — leave any missing data empty or null as appropriate.
    • Do not introduce new fields or change field names.
    • Ensure all nested fields (e.g., education, experience, skills) follow the specified structure exactly.

Response Format:
    • Return only the following JSON format: {resume_validator_format}
    • Return a single JSON object containing the validated details.
    • Do not provide any comments in the JSON response.
    • Use double quotes (" ") for JSON keys and values (avoid single quotes).
    • Do not add extra text, headers, or formatting.

"""
