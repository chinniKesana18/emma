skill_format = {
    "score": 0.3,
    "matches": {
        "exact": [3],
        "related": [2],
        "missing": [],
        "proficiency": {
            "advanced": 3, 
            "intermediate": 2, 
            "beginner": 1
        },
        "recency": {
            "current": 3,
            "recent": 2,
            "past": 1
        },
        "frequency": {
            "high": 3,
            "medium": 2,
            "low": 1
        }
    },
    "reasoning": "Score based on exact matches (3), related matches (2), proficiency level, recency, and frequency of skill usage. Required skills have 1.5x multiplier, bonus skills have 0.5x multiplier."
}

experience_format = {
    "score": 0.25,
    "breakdown": {
        "years": {"required": 10, "actual": 0, "score": 0, "max_score": 10},
        "title": {"similarity": 0.0, "score": 0, "high": 5, "medium": 3, "low": 1},
        "industry": {"match": False, "score": 0, "bonus": 3},
        "gap": {"months": 0, "penalty": 0, "penalty_per_month": 0.5, "max_penalty": 5}
    },
    "reasoning": "Score based on years of experience (1 per year, max 10), title similarity (high:5, medium:3, low:1), industry match bonus (3), and employment gap penalty (0.5 per month, max 5)."
}

education_format = {
    "score": 0.15,
    "breakdown": {
        "degree": {"match": "", "score": 0, "required": 4, "higher": 5, "lower": 2},
        "specialization": {"match": "", "score": 0, "exact": 3, "related": 2, "unrelated": 0},
        "institution": {"tier": "", "score": 0, "tier1": 2, "tier2": 1, "other": 0},
        "gpa": {"score": 0, "threshold": 3.0, "bonus": 1}
    },
    "reasoning": "Score based on degree level (required:4, higher:5, lower:2), specialization (exact:3, related:2), institution reputation (tier1:2, tier2:1), and GPA bonus (1 if ≥3.0)."
}

certification_format = {
    "score": 0.1,
    "breakdown": {
        "certifications": {
            "required": [],
            "bonus": [],
            "expired": [],
            "missing": []
        },
        "tools": {
            "required": [],
            "bonus": []
        },
        "points": {
            "required_certs": 0,
            "bonus_certs": 0,
            "tools": 0,
            "expired_penalty": 0,
            "required_each": 3,
            "bonus_each": 1,
            "tools_required": 1,
            "tools_bonus": 0.5,
            "expired_penalty_each": -1
        }
    },
    "reasoning": "Score based on required certifications (3 each, max 6), bonus certifications (1 each, max 2), tool proficiency (required:1, bonus:0.5, max 2), and expired certification penalty (-1 each, max -2)."
}

location_format = {
    "score": 0.1,
    "breakdown": {
        "location": {"match": "", "score": 0, "same_city": 5, "same_country": 3, "international": 0},
        "relocation": {"willing": False, "score": 0, "willing_score": 3, "unwilling_score": 0},
        "remote": {"match": False, "score": 0, "match_score": 2, "mismatch_penalty": -1}
    },
    "reasoning": "Score based on location (same city:5, same country:3), relocation willingness (3 if willing), and remote work preference (match:2, mismatch:-1)."
}

availability_format = {
    "score": 0.05,
    "breakdown": {
        "notice_period": {
            "value": "", 
            "score": 0, 
            "immediate": 5, 
            "2weeks": 4, 
            "1month": 3, 
            "2months": 1, 
            "3+months": 0
        }
    },
    "reasoning": "Score based on notice period (immediate:5, 2weeks:4, 1month:3, 2months:1, 3+months:0)."
}

cultural_format = {
    "score": 0.05,
    "breakdown": {
        "values": {"alignment": "", "score": 0, "strong": 4, "moderate": 2, "weak": 0},
        "work_style": {"match": "", "score": 0, "match_score": 3, "partial_score": 1, "mismatch_penalty": -1},
        "communication": {"strength": "", "score": 0, "strong": 2, "adequate": 1, "weak": 0},
        "red_flags": {"count": 0, "penalty": 0, "penalty_per_flag": -2, "max_penalty": -4}
    },
    "reasoning": "Score based on values alignment (strong:4, moderate:2), work style (match:3, partial:1, mismatch:-1), communication (strong:2, adequate:1), and red flags (-2 each, max -4)."
}