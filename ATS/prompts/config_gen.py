import requests
import json
import os
from dotenv import load_dotenv

api_key = os.getenv("OPENAI_API_KEY")

load_dotenv()

default_values = {
  "scoring_config": {
    "skill_max_score": 5,
    "experience_max_score": 5,
    "education_max_score": 5,
    "certification_max_score": 5,
    "location_max_score": 5,
    "availability_max_score": 5,
    "culturalfit_max_score": 5,
    "diversity_max_score": 5
  },
  "agent_weights": {
    "SkillAssistant": 20,
    "ExperienceAssistant": 20,
    "EducationAssistant": 10,
    "CertificationAssistant": 10,
    "LocationAssistant": 10,
    "AvailabilityAssistant": 10,
    "CulturalfitAssistant": 10,
    "DiversityAssistant": 10
  }
}

response_format = {
  "scoring_config": {
    "skill_max_score": "",
    "experience_max_score": "",
    "education_max_score":"" ,
    "certification_max_score": "",
    "location_max_score": "",
    "availability_max_score":"" ,
    "culturalfit_max_score": "",
    "diversity_max_score": ""
  },
  "agent_weights": {
    "SkillAssistant":"" ,
    "ExperienceAssistant": "",
    "EducationAssistant": "",
    "CertificationAssistant": "",
    "LocationAssistant": "",
    "AvailabilityAssistant": "",
    "CulturalfitAssistant": "",
    "DiversityAssistant": ""
  }
}

def llm_calling(query):
    prompt = f"""
You are a configuration generator.

Based on the user's natural language prompt, generate two configuration sections in JSON:

scoring_config — a dictionary where each key represents a criterion with a max_score from 1 to 10. Keys:

"skill_max_score"

"experience_max_score"

"education_max_score"

"certification_max_score"

"location_max_score"

"availability_max_score"

"culturalfit_max_score"

"diversity_max_score"

agent_weights — a dictionary assigning integer weights to the following agents. These values must add up to 100:

"SkillAssistant"

"ExperienceAssistant"

"EducationAssistant"

"CertificationAssistant"

"LocationAssistant"

"AvailabilityAssistant"

"CulturalfitAssistant"

"DiversityAssistant"

Use the user's priorities to adjust scores and weights accordingly.

Rules:
If the user says "default", return the default configuration (shown below).

If the user emphasizes some criteria or agents (e.g., cultural fit, hands-on experience), assign higher max scores and/or weights to those and lower to less prioritized ones.

You may use the range 1–10 for max scores, and adjust weights as whole numbers so that their sum is exactly 100.

Strictly return only a single JSON object with two keys: scoring_config and agent_weights.

the format for the default weights will be as {default_values}

Provide me the response in the json format like this {response_format} do not include any other keys or words or '''json like these.

Do not include single quotes (') in the provided response use only double quotes (").

here is the user query{query}
"""
    response = requests.post(
    url="https://api.openai.com/v1/chat/completions",
    headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    },
    json={
        "model": "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    },
    )
    if response.status_code == 200:
        print(response)
        try:
            result_text = response.json()["choices"][0]["message"]["content"].strip()
            print(f"LLM Response: {result_text}")
            return result_text
        
        except Exception as ex:
            print(f"Exception during extraction {ex}")
            return ""
    else:
        print(f"Request failed with status code {response.status_code}: {response.text}")
        return ""