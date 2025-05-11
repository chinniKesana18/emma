from typing import List, Optional
import openai
from bson import ObjectId
from app.models.report_model import CandidateReport

# ---------------------------------------------------------------------------
# LLM prompt + function spec
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = (
    "You are an expert recruitment assistant. "
    "Given the transcript of a prescreening phone call, extract a JSON report "
    "with the keys defined in the schema you will receive. If information is "
    "missing, output null or an empty string. Use short phrases for values, "
    "not full sentences. You must follow the JSON schema exactly."
)

REPORT_FUNC = {
    "name": "generate_candidate_report",
    "description": "Creates a structured prescreening report from the transcript.",
    "parameters": {
        "type": "object",
        "properties": {
            "interest_level": {"type": "string"},
            "education_background": {"type": ["string", "null"]},
            "professional_experience": {"type": "string"},
            "years_experience": {"type": ["number", "null"]},
            "current_ctc_lpa": {"type": ["number", "null"]},
            "expected_ctc_lpa": {"type": ["number", "null"]},
            "shift_willingness": {"type": ["string", "null"]},
            "work_preference": {"type": ["string", "null"]},
            "avg_communication_score": {"type": "number"},
            "score_justification": {"type": "string"},
        },
        "required": [
            "interest_level",
            "professional_experience",
            "avg_communication_score",
            "score_justification",
        ],
    },
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fetch_user_segments(call_id: ObjectId, db):
    """Return text of user/candidate utterances ordered by ordinal."""
    cursor = db.call_transcripts.find(
        {"call_id": call_id, "role": {"$in": ["user", "candidate"]}},
        sort=[("ordinal", 1)],
        projection={"text": 1},
    )
    return [seg["text"] for seg in cursor]


def _generate_report(segments: List[str]) -> CandidateReport:
    """Generate structured report via OpenAI function calling."""
    transcript_text = "\n".join(segments)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": transcript_text},
    ]

    response = openai.chat.completions.create(
        model="gpt-4o-mini",
        messages=messages,
        tools=[{"type": "function", "function": REPORT_FUNC}],
        tool_choice={"type": "function", "function": {"name": REPORT_FUNC["name"]}},
        temperature=0.2,
    )

    tool_call = response.choices[0].message.tool_calls[0]
    report_dict = tool_call.function.arguments
    return CandidateReport(**report_dict)



def _find_call_id_by_uuid(uuid: str, db) -> Optional[ObjectId]:
    """Fallback lookup: search call_transcripts if call_logs row is missing."""
    doc = db.call_transcripts.find_one({"ultravox_call_id": uuid}, {"call_id": 1})
    return doc["call_id"] if doc else None
