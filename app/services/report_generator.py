# app/services/report_generator.py

from openai import OpenAI
from datetime import datetime
from app.db.client import get_db
from bson import ObjectId



client = OpenAI(api_key="sk-xxx")  # Use env var in production

def generate_screening_report(call_sid: str):
    db = get_db()

    # Fetch call log
    call = db.call_logs.find_one({"call_sid": call_sid})
    if not call:
        raise Exception("Call log not found")

    # Fetch job details
    job = {}
    if call.get("job_id"):
        job = db.jobs.find_one({"_id": ObjectId(call.get("job_id"))})

    # Fetch candidate details (optional, for fallback)
    candidate = {}
    if call.get("candidate_id"):
        candidate = db.candidates.find_one({"_id": ObjectId(call.get("candidate_id"))})

    # Fetch transcript
    transcripts = call.get("transcripts", [])
    if not transcripts:
        raise Exception("No transcript available")

    transcript_text = "\n".join(
        f"{t.get('role', 'agent').capitalize()}: {t.get('text')}" for t in transcripts
    )

    # Prepare Prompt
    prompt = f"""
You are Emma AI, a recruitment assistant.

You will receive a transcript of a conversation between you and a candidate.

Generate a full **Candidate Screening Report** with following structure:

Candidate Full Name: Extract from transcript
Job Role: Extract from transcript
Job ID: {job.get("_id", "Unknown")}
Company: {job.get("company_name", "Unknown")}
Date of Conversation: {call.get("created_at")}

### 1. Initial Response & Engagement

### 2. Interest in Job Role

### 3. Communication Skills Breakdown
| Aspect | Score (Out of 5) | Remarks |
|--------|-----------------|---------|
| Fluency & Flow | | |
| Clarity & Coherence | | |
| Response Relevance | | |
| Articulation | | |
| Engagement | | |

### 4. Experience
 Overall Experience → Total professional experience (in years) → Extract from transcript  
 Relevant Experience → Direct experience related to this job role (in years) → Extract from transcript  
 Mention both clearly and separately.

### 5. Role Suitability & Technical Skills
 Strong, Basic, Missing skills → Extract from transcript

### 6. Work Experience
 Current role, key responsibilities → Extract from transcript

### 7. Compensation Expectations
 Mention candidate expectation or if they asked for range

### 8. Notice Period & Availability
 Extract from transcript

### 9. Final Questions & Concerns
 Extract from transcript

### 10. Final Hiring Recommendation & Next Steps
 Mention if candidate should proceed or not

Excel Summary (For Recruiter)

| Candidate Name | Overall Exp (Years) | Relevant Exp (Years) | Key Strengths | Risks | Communication Score | Recommended Next Step |
|----------------|--------------------|---------------------|---------------|-------|---------------------|-----------------------|
| | | | | | | |

Transcript:
{transcript_text}

Please generate in Markdown format. Make sure to infer politely if some information is missing.
"""

    # Call OpenAI GPT-4o
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3
    )

    report_text = response.choices[0].message.content

    # Save report in MongoDB
    report_doc = {
        "call_sid": call_sid,
        "candidate_id": call.get("candidate_id"),
        "job_id": call.get("job_id"),
        "report_markdown": report_text,
        "generated_at": datetime.now()
    }

    db.call_reports.insert_one(report_doc)

    return report_doc
