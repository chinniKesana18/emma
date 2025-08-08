import string
import openai
import requests
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer
from nltk.tokenize import word_tokenize
import numpy as np
from sklearn.cluster import DBSCAN
from dotenv import load_dotenv
from os import getenv

load_dotenv()

api_key = getenv("OPENAI_API_KEY")

import nltk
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

def match_resumes(embeddings,db):
    collection = db["resumes"]
    cursor = collection.find(
        {"embeddings": {"$exists": True}},
        {"_id": 1, "embeddings": 1}
    )

    documents = list(cursor)
    db_embeddings = [doc["embeddings"] for doc in documents]
    db_ids = [doc["_id"] for doc in documents]
    jd_embeddings = embeddings
    
    all_embeddings = db_embeddings + [jd_embeddings]

    X = np.array(all_embeddings)

    dbscan = DBSCAN(eps=0.5, min_samples=2, metric='euclidean')
    labels = dbscan.fit_predict(X)

    your_label = labels[-1]
    print(f"Your embedding is in cluster: {your_label}")

    if your_label != -1:
        similar_ids = [db_ids[i] for i, label in enumerate(labels[:-1]) if label == your_label]
        print(f"Found {len(similar_ids)} resumes in the same cluster:")
        for resume_id in similar_ids:
            print(f" - Resume ID: {resume_id}")
        return similar_ids
    else:
        print("Your embedding was marked as noise (not in any cluster).")
        resume_ids = get_all_resume_ids(db)
        return resume_ids
        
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