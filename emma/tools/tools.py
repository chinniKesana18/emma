import string
import openai
import requests
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer
from nltk.tokenize import word_tokenize
import numpy as np
from dotenv import load_dotenv
from os import getenv
from sklearn.metrics.pairwise import cosine_similarity

load_dotenv()

api_key = getenv("OPENAI_API_KEY")

import nltk
nltk.download('stopwords')
nltk.download('punkt_tab')
nltk.download('wordnet')

def preprocess_summary(text):
    lemmatizer = WordNetLemmatizer()
    stop_words = set(stopwords.words('english'))

    text = text.lower()

    tokens = word_tokenize(text)

    cleaned_tokens = [
        lemmatizer.lemmatize(word)
        for word in tokens
        if word not in stop_words and word not in string.punctuation
    ]

    return ' '.join(cleaned_tokens)

def get_embeddings(essay_text, model="text-embedding-3-large"):
    try:
        response = openai.embeddings.create(
            input=essay_text,
            model=model
        )
        return response.data[0].embedding
    except Exception as e:
        print("Error generating embedding:", e)
        return None

def get_all_resume_ids(db):
    collection = db["resumes"]
    cursor = collection.find({}, {"_id": 1})
    all_ids = [doc["_id"] for doc in cursor]
    return all_ids

def match_resumes(embedding, db, top_k=5):
    resumes = list(db["resumes"].find({"embeddings": {"$exists": True}}, {"_id": 1, "embeddings": 1}))
    if not resumes:
        return []

    db_embeddings = np.array([r["embeddings"] for r in resumes])
    scores = cosine_similarity([embedding], db_embeddings)[0]
    
    top_indices = scores.argsort()[-top_k:][::-1]
    return [resumes[i]["_id"] for i in top_indices]
        
def calculate_overall_score(candidate_score_json: dict) -> dict:
    try:
        component_scores = {
            "skills": candidate_score_json["skill_score"].get("score_summary", {}).get("total_skill_score", 0),
            "experience": candidate_score_json["experience_score"].get("score_summary", {}).get("total_experience_score", 0),
            "certifications": candidate_score_json["certification_score"].get("score_summary", {}).get("total_certification_score", 0),
            "location": candidate_score_json["location_score"].get("Total_location_score", 0),
            "availability": candidate_score_json["availability_score"].get("Total_availability_score", 0),
            "cultural_fit": candidate_score_json["cultural_fit_score"].get("Total_culturalfit_score", 0),
            "diversity": candidate_score_json["diversity_score"].get("Total_diversity_score", 0)
        }

        total = sum(component_scores.values())

        return {
            "overall_score": total,
            "component_scores": component_scores
        }

    except Exception as e:
        print(f"⚠️ Error calculating overall score: {e}")
        return {
            "overall_score": 0,
            "component_scores": {}
        }

def llm_calling(prompt):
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
        try:
            resjson = response.json()
            return resjson["choices"][0]["message"]["content"]
        except Exception as ex:
            print(f"Exception during extraction {ex}")
            return ""
    else:
        print(f"Request failed with status code {response.status_code}: {response.text}")
        return ""