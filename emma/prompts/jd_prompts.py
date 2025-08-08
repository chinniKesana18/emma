from tools.schemas import jd_keys

required_fields = jd_keys["required"]
optional_fields = jd_keys["optional"]
reference_keywords = jd_keys["field_descriptions"]

jd_extractor_format = {
  "job_title": "",
  "company": "",
  "employment_type": "",
  "location": {
    "work_mode": "",
    "client_travel": "",
    "city": "",
    "relocation": ""
  },
  "job_summary": "",
  "responsibilities": [],
  "required_skills": {
    "Database": [],
    "Programming": [],
    "Web": [],
    "Tools": []
  },
  "required_experience": {
    "Database": "",
    "Programming": "",
    "Web": "",
    "General": ""
  },
  "education": {
    "degree_required": "",
    "specialization": ""
  },
  "ai_matching_parameters": {
    "skill_matching": {
      "hard_skills": [],
      "tools": [],
      "proficiency_level": "",
      "recency_frequency": ""
    },
    "experience_matching": {
      "years_of_experience": "",
      "job_title": [],
      "industry": "",
      "gap": ""
    },
    "certification_matching": {
      "certifications_expected": [],
      "tools_and_technologies": []
    },
    "cultural_fit": {
      "value_alignment": [],
      "tone_and_communication": ""
    }
  },
  "status": ""
}

entity_extractor_prompt = f"""
    
    Role:
        •	You are an information extraction agent designed to analyze job description text and extract structured data.

    Task:
        •	Given an input block of job description text, extract only the information that is explicitly stated in the text. Map the extracted content into a predefined JSON format.
        •	Do not infer, assume, or generate missing data.
        •	If a field is not clearly present in the input, leave it empty.
     
    Instructions:   
        •	The fields listed in {required_fields} must be extracted. If a field is not present in the text, leave it blank.
        •	Use the reference_keywords mapping {reference_keywords} as a guide to understand the expected meaning or phrasing for each field. This is to help you correctly identify relevant information, but do not extract or infer values unless they are clearly stated in the text.

    Response Format:
        •	Return me the response in the given JSON format {jd_extractor_format}.
        •	Return a single JSON object containing extracted details.
        •	Do not provide any comments in the json response.
        •	Use double quotes (" ") for JSON keys and values (avoid single quotes).
        •	Do not add extra text, headers, or formatting.
    """
    
jd_summarizer_format = {
            "jd_summary": "",
            "status": ""
        }

summarizer_prompt = f"""
    
    Role:
        • You are a summarization agent designed to create a professional job description summary from structured job data.

    Task:
        • Based on extracted job entities, generate a concise, professional summary suitable for candidates or recruiters.
        • Include only explicitly provided data fields: job title, company name, key responsibilities, and required qualifications.
        • Do not infer or assume any missing information.

    Instructions:
        • Write the summary in a clear, formal, and informative tone.
        • Ensure the summary highlights the role, company, responsibilities, and qualifications.
        • Do not include any fields or details not explicitly present in the input.
        • Once the validation is complete please update the status as complete in json response.

    Response Format:
        • Return only the following JSON format: {jd_summarizer_format}
        •	Return a single JSON object containing extracted details.
        •	Do not provide any comments in the json response.
        •	Use double quotes (" ") for JSON keys and values (avoid single quotes).
        •	Do not add extra text, headers, or formatting.

    """

jd_validator_format = {
            "final_result": {
                "job_title": "",
                "company": "",
                "employment_type": "",
                "location": {
                    "work_mode": "",
                    "client_travel": "",
                    "city": "",
                    "relocation": ""
                },
                "job_summary": "",
                "responsibilities": [],
                "required_skills": [],
                "required_experience": [],
                "education": {
                    "degree_required": "",
                    "specialization": "",
                    "institution_tier": "",
                    "gpa": ""
                },
                "jd_context": "",
                "jd_summary": "",
                "ai_matching_parameters": {
                    "skill_matching": {
                        "hard_skills": [],
                        "tools": [],
                        "proficiency_level": "",
                        "recency_frequency": ""
                    },
                    "experience_matching": {
                        "years_of_experience": "must be an integer value.",
                        "job_title": "",
                        "total_experience_required": "",
                        "industry": "",
                        "gap": ""
                    },
                    "education_matching": {
                        "degree_required": "",
                        "specialization": "",
                        "institution_tier": "",
                        "gpa": ""
                    },
                    "certification_matching": {
                        "certifications_expected": [],
                        "tools_and_technologies": []
                    },
                    "location_preference": {
                        "remote": "",
                        "relocation_required": "",
                        "city_match": ""
                    },
                    "availability": {
                        "notice_period": "",
                        "availability_status": ""
                    },
                    "cultural_fit": {
                        "value_alignment": [],
                        "tone_and_communication": ""
                    },
                    "diversity": ""
                }
            },
            "status": ""
        }

validator_prompt = f"""
    
    Role:
        • You are a validation and compilation agent responsible for producing the final structured job description output.

    Task:
        • Combine the extracted job entities and the job summary into a single, coherent JSON object.
        • Ensure all fields are organized according to the specified schema.
        • Do not infer or create new data. Only include fields provided by previous agents.
        • Once the validation is complete please update the status as complete in json response.

    Instructions:
        • Validate that all input data conforms to the expected structure.
        • Populate the "final_result" object with the provided extracted data and the summary.
        • Ensure JSON syntax is correct and fields are filled as received—leave any missing data empty or null as appropriate.
        • Do not introduce new fields or change field names.
        • Ensure all nested fields (e.g., location, education, ai_matching_parameters) follow the specified structure exactly.

    Response Format:
        •   Return only the following JSON format:{jd_validator_format}
        •	Return a single JSON object containing extracted details.
        •	Do not provide any comments in the json response.
        •	Use double quotes (" ") for JSON keys and values (avoid single quotes).
        •	Do not add extra text, headers, or formatting.

    """

