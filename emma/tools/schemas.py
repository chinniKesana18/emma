jd_keys = {
    "required": [
        "job_title",
        "company",
        "employment_type",
        "location",
        "job_summary",
        "responsibilities",
        "required_skills",
        "required_experience",
        "Context"
    ],
    "optional": [
        "company_intro",
        "working_hours",
        "working_conditions",
        "essential_functions",
        "education",
        "preferred_qualifications",
        "benefits",
        "bonuses",
        "testing_requirements"
    ],
    "field_descriptions": {
        "job_title": "Official position name",
        "location": "Location value",
        "company": "Legal employer name",
        "employment_type": "Full-time/Part-time/Contract/Temporary",
        "job_summary": "1-2 paragraph overview",
        "responsibilities": "List of core duties"
    }
}

resume_keys = Keys = {
    "required": [
        "name",
        "contact_information",
        "professional_summary",
        "work_experience",
        "skills",
        "education",
        "certifications"
    ],
    "optional": [
        "projects",
        "languages",
        "volunteer_experience",
        "publications",
        "awards",
        "references"
    ],
    "field_descriptions": {
        "name": "Full name of the candidate",
        "contact_information": {
            "email": "Primary email address",
            "phone": "Contact phone number",
            "address": "Physical address (optional)",
            "linkedin": "LinkedIn profile URL (optional)",
            "portfolio": "Portfolio website (optional)"
        },
        "professional_summary": "2-3 sentence professional summary",
        "work_experience": [
            {
                "job_title": "Position held",
                "company": "Employer name",
                "location": "Work location",
                "dates": {
                    "start": "Start date",
                    "end": "End date or 'Present'"
                },
                "responsibilities": "Bullet points of key responsibilities and achievements"
            }
        ],
        "skills": {
            "technical": "List of technical/hard skills",
            "soft": "List of soft skills"
        },
        "education": [
            {
                "degree": "Degree obtained",
                "institution": "School/university name",
                "year": "Graduation year",
                "gpa": "GPA if included (optional)"
            }
        ],
        "certifications": [
            {
                "name": "Certification name",
                "issuer": "Certifying organization",
                "year": "Year obtained",
                "expiration": "Expiration date if applicable"
            }
        ]
    }
}
