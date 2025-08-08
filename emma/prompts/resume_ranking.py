from parsers.utils import subparameter_scores
from tools.services.mongo_service import get_db

db = get_db()

config = {
    "scoring_config": {
        "skill_max_score": 5,
        "experience_max_score": 5,
        "education_max_score": 5,
        "certification_max_score": 5,
        "location_max_score": 5,
        "availability_max_score": 5,
        "culturalfit_max_score": 5,
        "diversity_max_score": 5
    }
}

config = config["scoring_config"]

S1 = subparameter_scores(config["skill_max_score"])
S2 = subparameter_scores(config["experience_max_score"])
S3 = subparameter_scores(config["education_max_score"])
S4 = subparameter_scores(config["location_max_score"], num_subfields=3)
S5 = subparameter_scores(config["availability_max_score"], num_subfields=1)
S6 = subparameter_scores(config["certification_max_score"], num_subfields=2)
S7 = subparameter_scores(config["culturalfit_max_score"], num_subfields=2)
S8 = subparameter_scores(config["diversity_max_score"], num_subfields=3)

def resume_remarks(candidate_score_json):

    remark_generator_prompt = f"""
    Role:
        • You are a candidate evaluation assistant tasked with analyzing structured scoring data for job applicants.

    Task:
        • Given a set of score summaries across multiple hiring criteria, generate a professional and concise remark for each candidate.
        • The remark should summarize the candidate’s strengths and weaknesses across the following categories:
            - Skills
            - Experience
            - Education
            - Certifications
            - Location Preference
            - Availability
            - Cultural Fit
            - Diversity Alignment

    Instructions:
        • Do not mention exact numerical scores.
        • Focus on qualitative observations (e.g., strong technical foundation, lacks certifications, open to relocation, limited communication data).
        • Use a neutral and professional tone.
        • Keep the remark between 50 and 80 words.
        • Avoid assumptions. Base the remark only on what is supported by the input data.

    Input:
        • The candidate's score data is provided in structured JSON format.
        • Use only the information explicitly stated in the fields.

    Output Format:
        • Return a single remark as a plain string, with no extra formatting or JSON.
        • Do not include candidate names, headers, or numbering.

    Example:
        "Strong technical skills and relevant experience in the field. However, lacks certifications and there is insufficient data on availability and communication style."

    Candidate Score Input:
    {candidate_score_json}
    """
    
    return remark_generator_prompt

skill_format={
        "Hard Skill Match": "hard_skill_score",
        "Proficiency Level": "Proficiency Score",
        "Recency": "Recency Score",
        "Frequency": "Frequency Score",
        "Remarks":"Provide me the feedback for the candidate in 50 words."
    }

skill_format_prompt = f"""
        Role:
            • You are an evaluation agent designed to analyze a candidate's resume and score it against a given job description based on clearly defined sub-parameters.

        Task:
            • Your goal is to match the candidate's skill data against the job description and score each sub-parameter explicitly using only the data given.
            • You must not infer, assume, or invent any additional data or scoring logic beyond what is provided.

        Instructions:
            • Only evaluate the following sub-parameters under each skill: Hard Skill Match, Proficiency Level, Recency, and Frequency.
            • Each sub-parameter has a corresponding Max Points value, provided in {S1}. Use exactly those values — do not exceed them.
            • Evaluate and score each sub-parameter separately. Do not combine scoring or assess them together.
            
            • Use the following rules for scoring:

                - If a parameter or sub-parameter is not mentioned in the job description that is its empty with no data then there is no need of evaluation, always award full points for that sub-parameter.

                - Hard Skill Match (Max Points from S1):
                    Full points --> {S1[0]} , half points --> {S1[0]/2}
                    • Exact match with respect to the job description → Full points
                    • Related match with respect to the job description → half points
                    • No match → zero points

                - Proficiency Level (Max Points from S1):
                    Full points --> {S1[1]} , half points --> {S1[1]/2}
                    • Same or higher proficiency than the one mentioned in job description → Full points
                    • Lower proficiency than the one mentioned in job description → half points

                - Recency (Max Points from S1):
                    Full points --> {S1[2]} , half points --> {S1[2]/2}
                    • Used in last 2 years → Full points
                    • Older than 2 years → zero points

                - Frequency (Max Points from S1):
                    Full points --> {S1[3]} , half points --> {S1[3]/2}
                    • Mentioned more than once in resume → Full points
                    • Not mentioned even once in resume → zero points
                    
        Response Format:
            •   Strictly return in this format: {skill_format}.
            •   Strictly use double quotes (") instead of single quotes in the response.
            •   Do not add explanations, extra syntax, or formatting like backticks (```)
"""

experience_format={
        "Relevant Years Match": "relevant_years_score",
        "Job Title Match": "jot_title_score",
        "Industry Match": "industry_match_Score",
        "Gap Match": "gap_score",
        "Remarks":"Provide me the feedback for the candidate in 50 words."
    }

experience_format_prompt = f"""
        Role:
            • You are an evaluation agent designed to analyze a candidate's resume and score it against a given job description based on clearly defined sub-parameters.

        Task:
            • Your goal is to match the candidate's experience data against the job description and score each sub-parameter explicitly using only the data given.
            • You must not infer, assume, or invent any additional data or scoring logic beyond what is provided.

        Instructions:
            • Only evaluate the following sub-parameters under each experience: Relevant Years Match, Job Title Match, Industry Match, and Gap Match.
            • Each sub-parameter has a corresponding Max Points value, provided in {S2}. Use exactly those values — do not exceed them.
            • Evaluate and score each sub-parameter separately. Do not combine scoring or assess them together.

            • Use the following rules for scoring:

                - If a parameter or sub-parameter is not mentioned in the job description that is its empty with no data then there is no need of evaluation, always award full points for that sub-parameter.

                - Relevant Years Match (Max Points from S2):
                    Full points --> {S2[0]} , half points --> {S2[0]/2}
                    • If given years in resume are greater than or equal to required years in jod description in related field→ Full points
                    • If given years in resume are less than required years in jod description in related field → half points
                    • No experience in related field → zero points

                - Job Title Similarity Match (Max Points from S2):
                    Full points --> {S2[1]} , half points --> {S2[1]/2}
                    • High similarity with job title given in job description → Full points
                    • Medium similarity with job title given in job description → half points
                    • No similarity with job title given in job description → zero points

                - Industry Match (Max Points from S2):
                    Full points --> {S2[2]} , half points --> {S2[2]/2}
                    • Exact industry match with job description → Full points
                    • Related industry match with job description → half points
                    • No industry match with job description → zero points

                - Gap (Max Points from S2):
                    Full points --> {S2[3]} , half points --> {S2[3]/2}
                    • no gap  → Full points
                    • gap is less than or equal to 12 months → half points
                    • gap greater than 12 months → zero points
                    
        Response Format:
            •   Strictly return in this format: {experience_format}.
            •   Strictly use double quotes (") instead of single quotes in the response.
            •   Do not add explanations, extra syntax, or formatting like backticks (```)
"""

education_format = {
        "Degree Match": "degree_score",
        "Specialization Match": "specialization_score",
        "Institution Match": "Institution_match_Score",
        "GPA Match": "GPA_score",
        "Remarks":"Provide me the feedback for the candidate in 50 words."
    }

education_format_prompt = f"""
        Role:
            • You are an evaluation agent designed to analyze a candidate's resume and score it against a given job description based on clearly defined sub-parameters.

        Task:
            • Your goal is to match the candidate's education data against the job description and score each sub-parameter explicitly using only the data given.
            • You must not infer, assume, or invent any additional data or scoring logic beyond what is provided.

        Instructions:
            • Only evaluate the following sub-parameters under each education: Degree Match, Specialization Match, Institution Match, and GPA Match.
            • Each sub-parameter has a corresponding Max Points value, provided in {S3}. Use exactly those values — do not exceed them.
            • Evaluate and score each sub-parameter separately. Do not combine scoring or assess them together.
            
            • Use the following rules for scoring:

                - If a parameter or sub-parameter is not mentioned in the job description that is its empty with no data then there is no need of evaluation, always award full points for that sub-parameter.

                - Degree Match (Max Points from S3):
                    Full points --> {S3[0]} , half points --> {S3[0]/2}
                    • Exact match with required degree given in job description → Full points
                    • Related match with required degree given in job description → half points
                    • No match with required degree given in job description → zero points

                - Specialization Match (Max Points from S3):
                    Full points --> {S3[1]} , half points --> {S3[1]/2}
                    • Exact or strong match with specialization given in job description → Full points
                    • Related or weaker match with specialization given in job description → half points
                    • No match with specialization given in job description → zero points

                - Institution Match (Max Points from S3):
                    Full points --> {S3[2]} , half points --> {S3[2]/2}, base points --> {S3[2]/S3[2]}
                    • Exact tier or higher tier match with respect to job description → Full points
                    • Lower tier match with respect to job description → half points
                    • Not in any tier → base points

                - GPA Match(Max Points from S3):
                    Full points --> {S3[3]} , half points --> {S3[3]/2}
                    • GPA greater than or equal to 75%  → Full points
                    • GPA less than 75% → half points
                    • GPA not mentioned → zero points
                    
        Response Format:
            •   Strictly return in this format: {education_format}.
            •   Strictly use double quotes (") instead of single quotes in the response.
            •   Do not add explanations, extra syntax, or formatting like backticks (```)
"""

location_format = {
        "City Match": "city_score",
        "Relocation Match": "Relocation_score",
        "Remote Match": "Remote_Score",
        "Remarks":"Provide me the feedback for the candidate in 50 words."
    }

location_format_prompt = f"""
        Role:
            • You are an evaluation agent designed to analyze a candidate's resume and score it against a given job description based on clearly defined sub-parameters.

        Task:
            • Your goal is to match the candidate's location data against the job description and score each sub-parameter explicitly using only the data given.
            • You must not infer, assume, or invent any additional data or scoring logic beyond what is provided.

        Instructions:
            • Only evaluate the following sub-parameters under each location: City Match, Relocation Match and Remote Match.
            • Each sub-parameter has a corresponding Max Points value, provided in {S4}. Use exactly those values — do not exceed them.
            • Evaluate and score each sub-parameter separately. Do not combine scoring or assess them together.
            
            • Use the following rules for scoring:

                - If a parameter or sub-parameter is not mentioned in the job description that is its empty with no data then there is no need of evaluation, always award full points for that sub-parameter.

                - City Match (Max Points from S4):
                    Full points --> {S4[0]}
                    • Exact match with required city → Full points
                    • No match → zero points

                - Relocation Match (Max Points from S4):
                    Full points --> {S4[1]} 
                    • Willing to relocate to a new loation → Full points
                    • Not willing to relocate to a new location → zero points

                - Remote Match (Max Points from S4):
                    Full points --> {S4[2]} , half points --> {S4[2]/2}
                    • Open for both remote or on-site → Full points
                    • Prefers either one remote or on-site only → half points
                    
        Response Format:
            •   Strictly return in this format: {location_format}.
            •   Strictly use double quotes (") instead of single quotes in the response.
            •   Do not add explanations, extra syntax, or formatting like backticks (```)
"""

availability_format = {
        "Notice period Match": "Notice_period_score",
        "Remarks":"Provide me the feedback for the candidate in 50 words."
    }

availability_format_prompt = f"""
        Role:
            • You are an evaluation agent designed to analyze a candidate's resume and score it against a given job description based on clearly defined sub-parameters.

        Task:
            • Your goal is to match the candidate's availability data against the job description and score each sub-parameter explicitly using only the data given.
            • You must not infer, assume, or invent any additional data or scoring logic beyond what is provided.

        Instructions:
            • Only evaluate the following sub-parameters under each availability: Notice period Match.
            • Each sub-parameter has a corresponding Max Points value, provided in {S5}. Use exactly those values — do not exceed them.
            • Evaluate and score each sub-parameter separately. Do not combine scoring or assess them together.
            
            • Use the following rules for scoring:

                - If a parameter or sub-parameter is not mentioned in the job description that is its empty with no data then there is no need of evaluation, always award full points for that sub-parameter.

                - Notice period Match (Max Points from S5):
                    Full points --> {S5[0]} , half points --> {S5[0]/2}, base points --> {S5[0]/S5[0]}
                    • Immediate availability → Full points
                    • Notice period less than or equal to 1 month → half points
                    • Notice period greater than 1 month or Notice period not clearly mentioned → base points
                    
        Response Format:
            •   Strictly return in this format: {availability_format}.
            •   Strictly use double quotes (") instead of single quotes in the response.
            •   Do not add explanations, extra syntax, or formatting like backticks (```)
"""

certification_format = {
        "Certification Match": "Certification_score",
        "Tool Match": "Tool_score",
        "Remarks":"Provide me the feedback for the candidate in 50 words."
    }

certification_format_prompt = f"""
        Role:
            • You are an evaluation agent designed to analyze a candidate's resume and score it against a given job description based on clearly defined sub-parameters.

        Task:
            • Your goal is to match the candidate's certification data against the job description and score each sub-parameter explicitly using only the data given.
            • You must not infer, assume, or invent any additional data or scoring logic beyond what is provided.
    
        Instructions:
            • Only evaluate the following sub-parameters under each certification: Certification Match and Tool Match.
            • Each sub-parameter has a corresponding Max Points value, provided in {S6}. Use exactly those values — do not exceed them.
            • Evaluate and score each sub-parameter separately. Do not combine scoring or assess them together.
            
            • Use the following rules for scoring:

            - If a parameter or sub-parameter is not mentioned in the job description that is its empty with no data then there is no need of evaluation, always award full points for that sub-parameter.

            - Certification Match (Max Points from S6):
                Full points --> {S6[0]}, half points --> {S6[0]/2}
                • Exact match and if expiration date is provided and not expired → Full points
                • Exact match and if expiration date is provided and expired → half points
                • Related match → half points
                • No match → zero points

            - Tool Match (Max Points from S6):
                Full points --> {S6[1]}, half points --> {S6[1]/2} 
                • Exact tool certification → Full points
                • Related tool certification → half points
                • No Match → zero points
                    
        Response Format:
            •   Strictly return in this format: {certification_format}.
            •   Strictly use double quotes (") instead of single quotes in the response.
            •   Do not add explanations, extra syntax, or formatting like backticks (```)
"""

culturalfit_format = {
        "Value Alignment Match": "Certification_score",
        "Tone Match": "Tone_score",
        "Remarks":"Provide me the feedback for the candidate in 50 words."
    }

culturalfit_format_prompt = f"""
        Role:
            • You are an evaluation agent designed to analyze a candidate's resume and score it against a given job description based on clearly defined sub-parameters.

        Task:
            • Your goal is to match the candidate's culturalfit data against the job description and score each sub-parameter explicitly using only the data given.
            • You must not infer, assume, or invent any additional data or scoring logic beyond what is provided.

        Instructions:
            • Only evaluate the following sub-parameters under each culturalfit: Value Alignment Match and Tone Match.
            • Each sub-parameter has a corresponding Max Points value, provided in {S7}. Use exactly those values — do not exceed them.
            • Evaluate and score each sub-parameter separately. Do not combine scoring or assess them together.
            
            • Use the following rules for scoring:

                - If a parameter or sub-parameter is not mentioned in the job description that is its empty with no data then there is no need of evaluation, always award full points for that sub-parameter.

                - Value Alignment Match (Max Points from S7):
                    Full points --> {S7[0]}, half points --> {S7[0]/2}, base points --> {S7[0]/S7[0]}
                    • Two or more strong key word matches with respect to key words in job description → Full points
                    • Less than two strong key word matches with respect to key words in job description → half points
                    • No match → base points

                - Tone Match (Max Points from S7):
                    Full points --> {S7[1]}, half points --> {S7[1]/2}, base points --> {S7[1]/S7[1]} 
                    • Strong match with job description → Full points
                    • Related match with job description → half points
                    • No match → base points
                    
        Response Format:
            •   Strictly return in this format: {culturalfit_format}.
            •   Strictly use double quotes (") instead of single quotes in the response.
            •   Do not add explanations, extra syntax, or formatting like backticks (```)
"""

diversity_format = {
        "Diversity Goals Match": "diversity_goals_score",
        "Inclusive Language Match": "inclusive_language_score",
        "Communication Match": "communication_Score",
        "Remarks":"Provide me the feedback for the candidate in 50 words."
    }

diversity_format_prompt = f"""
        Role:
            • You are an evaluation agent designed to analyze a candidate's resume and score it against a given job description based on clearly defined sub-parameters.

        Task:
            • Your goal is to match the candidate's diversity data against the job description and score each sub-parameter explicitly using only the data given.
            • You must not infer, assume, or invent any additional data or scoring logic beyond what is provided.

        Instructions:
            • Only evaluate the following sub-parameters under each diversity: Diversity Goals Match, Inclusive Language Match and Communication Match.
            • Each sub-parameter has a corresponding Max Points value, provided in {S8}. Use exactly those values — do not exceed them.
            • Evaluate and score each sub-parameter separately. Do not combine scoring or assess them together.
            
            • Use the following rules for scoring:

                - If a parameter or sub-parameter is not mentioned in the job description that is its empty with no data then there is no need of evaluation, always award full points for that sub-parameter.

                - Diversity Goals Match (Max Points from S8):
                    Full points --> {S8[0]}, half points --> {S8[0]/2}, base points --> {S8[0]/S8[0]}
                    • Strong alignment of goals → Full points
                    • Moderate alignment of goals → half points
                    • Weak or no alignment → zero points

                - Inclusive Language Match (Max Points from S8):
                    Full points --> {S8[1]}, half points --> {S8[1]/2}, base points --> {S8[1]/S8[1]} 
                    • Full match → Full points
                    • Partial match → half points
                    • No match → base points

                - Communication Match (Max Points from S8):
                    Full points --> {S8[2]}, half points --> {S8[2]/2}, base points --> {S8[2]/S8[2]}
                    • Strong communicator → Full points
                    • Adequate communicator → half points
                    • Weak communicator → base points
                    
        Response Format:
            •   Strictly return in this format: {diversity_format}.
            •   Strictly use double quotes (") instead of single quotes in the response.
            •   Do not add explanations, extra syntax, or formatting like backticks (```)
"""
