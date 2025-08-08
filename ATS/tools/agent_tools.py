from typing import Dict
from difflib import SequenceMatcher

async def similar(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()

async def normalize_score(score: float, weight: int) -> float:
    """Normalize score to be out of the weight value"""
    return min(score, weight)

async def skill_score_tool(
    jd_requirements: Dict,
    resume_data: Dict,
    skill_max_score: float = 100,
    skill_weight: float = 0.4
) -> Dict:
    """
    Evaluate skill matching and return a status message + summary.
    """

    jd_skills = jd_requirements.get("ai_matching_parameters", {}).get("skill_matching", {}).get("hard_skills", [])
    jd_tools = jd_requirements.get("ai_matching_parameters", {}).get("skill_matching", {}).get("tools", [])

    resume_skills = resume_data.get("ai_matching_parameters", {}).get("skill_matching", {})
    resume_skill_items = []

    if "hard_skills" in resume_skills:
        resume_skill_items.extend([
            {
                "skill": skill,
                "proficiency": resume_skills.get("proficiency_level", ""),
                "last_used": resume_skills.get("recency_frequency", ""),
                "frequency": 3 if "frequent" in str(resume_skills.get("recency_frequency", "")) else 1
            }
            for skill in resume_skills["hard_skills"]
        ])

    if "tools" in resume_skills:
        resume_skill_items.extend([
            {
                "skill": tool,
                "proficiency": resume_skills.get("proficiency_level", ""),
                "last_used": resume_skills.get("recency_frequency", ""),
                "frequency": 2
            }
            for tool in resume_skills["tools"]
        ])

    base_weights = [4, 3, 2, 1]
    total_base = sum(base_weights)
    j, k, l, m = [skill_weight * w / total_base for w in base_weights]
    X = round(skill_max_score * j)
    Y = round(skill_max_score * k)
    Z = round(skill_max_score * l)
    W = round(skill_max_score * m)

    scoring = {
        'hard_skills': {'score': 0, 'matches': []},
        'tools': {'score': 0, 'matches': []},
        'proficiency': {'score': 0, 'details': []},
        'recency': {'score': 0, 'details': []},
        'frequency': {'score': 0, 'details': []}
    }

    def evaluate_skill_match(jd_item, skill_type):
        nonlocal scoring
        best_match = None
        best_sim = 0

        for resume_skill in resume_skill_items:
            current_sim = similar(jd_item, resume_skill["skill"])
            if current_sim > best_sim:
                best_sim = current_sim
                best_match = resume_skill

        if best_match and best_sim > 0.6:
            match_score = X if best_sim >= 0.9 else X // 2
            scoring[skill_type]['score'] += match_score
            scoring[skill_type]['matches'].append(
                f"{jd_item} → {'Exact' if best_sim >= 0.9 else 'Related'} match with {best_match['skill']} (+{match_score})"
            )

            # Scoring components
            proficiency = best_match.get("proficiency", "").lower()
            if 'expert' in proficiency or 'advanced' in proficiency:
                scoring['proficiency']['score'] += Y
                scoring['proficiency']['details'].append(f"{best_match['skill']} → High proficiency (+{Y})")
            elif 'intermediate' in proficiency or 'proficient' in proficiency:
                scoring['proficiency']['score'] += Y // 2
                scoring['proficiency']['details'].append(f"{best_match['skill']} → Moderate proficiency (+{Y//2})")

            last_used = str(best_match.get("last_used", ""))
            if any(year in last_used for year in ['2023', '2024', '2025']):
                scoring['recency']['score'] += Z
                scoring['recency']['details'].append(f"{best_match['skill']} → Recently used (+{Z})")

            frequency = int(best_match.get("frequency", 1))
            if frequency >= 3:
                scoring['frequency']['score'] += W
                scoring['frequency']['details'].append(f"{best_match['skill']} → Frequent mention (+{W})")
        else:
            scoring[skill_type]['matches'].append(f"{jd_item} → No match found (+0)")

    for skill in jd_skills:
        evaluate_skill_match(skill, "hard_skills")
    for tool in jd_tools:
        evaluate_skill_match(tool, "tools")

    total_score = sum([
        scoring['hard_skills']['score'],
        scoring['tools']['score'],
        scoring['proficiency']['score'],
        scoring['recency']['score'],
        scoring['frequency']['score']
    ])

    summary = {
        "total_skill_score": total_score,
        "component_scores": {
            "hard_skills": scoring['hard_skills']['score'],
            "tools": scoring['tools']['score'],
            "proficiency": scoring['proficiency']['score'],
            "recency": scoring['recency']['score'],
            "frequency": scoring['frequency']['score']
        },
        "match_details": {
            "hard_skills": scoring['hard_skills']['matches'],
            "tools": scoring['tools']['matches'],
            "proficiency": scoring['proficiency']['details'],
            "recency": scoring['recency']['details'],
            "frequency": scoring['frequency']['details']
        }
    }

    return {
        "success": True,
        "message": "Skill scoring completed.",
        "score_summary": summary
    }

async def experience_score_tool(
    jd_requirements: Dict,
    resume_data: Dict,
    experience_max_score: float = 100,
    experience_weight: float = 0.3
) -> Dict:
    """
    Evaluate experience matching and return a status message + summary.
    """
    jd_exp = jd_requirements.get("ai_matching_parameters", {}).get("experience_matching", {})
    resume_exp = resume_data.get("ai_matching_parameters", {}).get("experience_matching", {})
    
    base_weights = [4, 3, 2, 1]
    total_base = sum(base_weights)
    j, k, l, m = [experience_weight * w / total_base for w in base_weights]
    
    A = round(experience_max_score * j)
    B = round(experience_max_score * k)
    C = round(experience_max_score * l)
    D = round(experience_max_score * m)

    scoring = {
        'years_exp': {'score': 0, 'reason': ""},
        'title_sim': {'score': 0, 'reasons': []},
        'industry': {'score': 0, 'reason': ""},
        'gap': {'score': D, 'penalty': 0, 'reason': ""}
    }

    # Years of Experience
    required_years = float(jd_exp.get("total_experience_required", 0))
    actual_years = float(resume_exp.get("years_of_experience", 0))
    
    if actual_years >= required_years:
        scoring['years_exp']['score'] = A
        scoring['years_exp']['reason'] = f"Actual experience ({actual_years}y) ≥ required ({required_years}y) → +{A}"
    else:
        prorated_score = round((actual_years / required_years) * A) if required_years else 0
        scoring['years_exp']['score'] = prorated_score
        scoring['years_exp']['reason'] = (
            f"Actual experience ({actual_years}y) < required ({required_years}y) → "
            f"Prorated score: +{prorated_score}/{A}"
        )

    # Job Title Similarity
    jd_titles = jd_exp.get("job_title", "").split("|")
    resume_titles = resume_exp.get("job_title", "").split("|")
    
    best_title_score = 0
    for jd_title in jd_titles:
        for resume_title in resume_titles:
            sim_score = await similar(jd_title.strip(), resume_title.strip())
            if sim_score > 0.8:
                current_score = B
                scoring['title_sim']['reasons'].append(
                    f"High similarity: '{jd_title}' vs '{resume_title}' → +{current_score}"
                )
            elif sim_score > 0.6:
                current_score = B // 2
                scoring['title_sim']['reasons'].append(
                    f"Medium similarity: '{jd_title}' vs '{resume_title}' → +{current_score}"
                )
            elif sim_score > 0.4:
                current_score = B // 4
                scoring['title_sim']['reasons'].append(
                    f"Low similarity: '{jd_title}' vs '{resume_title}' → +{current_score}"
                )
            else:
                current_score = 0
                scoring['title_sim']['reasons'].append(
                    f"No match: '{jd_title}' vs '{resume_title}' → +0"
                )

            best_title_score = max(best_title_score, current_score)
    
    scoring['title_sim']['score'] = best_title_score

    # Industry Match
    jd_industry = jd_exp.get("industry", "").lower()
    resume_industry = resume_exp.get("industry", "").lower()
    
    if jd_industry and resume_industry and jd_industry in resume_industry:
        scoring['industry']['score'] = C
        scoring['industry']['reason'] = f"Industry match: '{resume_industry}' → +{C}"
    else:
        scoring['industry']['reason'] = f"No industry match: '{jd_industry}' vs '{resume_industry}' → +0"

    # Gap Penalty
    gap_months = int(resume_exp.get("gap", 0))
    if gap_months > 12:
        penalty = min((gap_months - 12) * (D / 10), D)
        scoring['gap']['penalty'] = penalty
        scoring['gap']['score'] = D - penalty
        scoring['gap']['reason'] = (
            f"Gap of {gap_months} months → Penalty: -{penalty:.1f} → Final: +{scoring['gap']['score']:.1f}/{D}"
        )
    else:
        scoring['gap']['reason'] = f"Gap of {gap_months} months (≤12) → No penalty → +{D}"

    total_score = sum([
        scoring['years_exp']['score'],
        scoring['title_sim']['score'],
        scoring['industry']['score'],
        scoring['gap']['score']
    ])

    summary = {
        "total_experience_score": round(total_score, 1),
        "component_scores": {
            "years_experience": scoring['years_exp']['score'],
            "title_similarity": scoring['title_sim']['score'],
            "industry_match": scoring['industry']['score'],
            "gap_adjustment": round(scoring['gap']['score'], 1)
        },
        "match_details": {
            "years_experience": [scoring['years_exp']['reason']],
            "title_similarity": scoring['title_sim']['reasons'],
            "industry_match": [scoring['industry']['reason']],
            "gap_adjustment": [scoring['gap']['reason']]
        }
    }

    return {
        "success": True,
        "message": "Experience scoring completed.",
        "score_summary": summary,
        "TERMINATE": True
    }

async def education_score_tool(
    jd_requirements: Dict,
    resume_data: Dict,
    Univ_tier: Dict,
    Tier_score: Dict,
    education_max_score: float = 100,
    education_weight: float = 0.2
) -> Dict:
    """
    Evaluate education alignment between JD and resume based on 4 components:
    Degree match, Specialization match, Institution Tier, and GPA.
    Returns structured output with component-wise scoring and a summary.
    """
    from difflib import SequenceMatcher

    def similar(a, b):
        return SequenceMatcher(None, a.lower(), b.lower()).ratio()

    jd_edu = jd_requirements.get("ai_matching_parameters", {}).get("education_matching", {})
    resume_edu = resume_data.get("ai_matching_parameters", {}).get("education_matching", {})

    base_weights = [4, 3, 2, 1]
    total_base = sum(base_weights)
    j, k, l, m = [education_weight * w / total_base for w in base_weights]

    M = round(education_max_score * j)  # Degree
    N = round(education_max_score * k)  # Specialization
    O = round(education_max_score * l)  # Institution Tier
    P = round(education_max_score * m)  # GPA

    scoring = {
        'degree': {'score': 0, 'details': []},
        'specialization': {'score': 0, 'details': []},
        'institution': {'score': 0, 'details': []},
        'gpa': {'score': 0, 'details': []}
    }

    # 1. Degree Match
    deg_required = jd_edu.get("degree_required", "").lower()
    deg_actual = resume_edu.get("degree_required", "").lower()
    if deg_required and deg_actual:
        match = similar(deg_required, deg_actual)
        if match >= 0.9:
            scoring['degree']['score'] = M
            reason = f"Exact degree match: '{deg_actual}' (+{M})"
        elif match >= 0.6:
            scoring['degree']['score'] = M // 2
            reason = f"Related degree: '{deg_actual}' (+{M//2})"
        else:
            reason = f"Degree mismatch: '{deg_actual}' vs '{deg_required}' (+0)"
    else:
        reason = f"Degree not provided or missing in JD (+0)"
    scoring['degree']['details'].append(reason)

    # 2. Specialization Match
    spec_required = jd_edu.get("specialization", "").lower()
    spec_actual = resume_edu.get("specialization", "").lower()
    if spec_required and spec_actual:
        match = similar(spec_required, spec_actual)
        if match >= 0.8:
            scoring['specialization']['score'] = N
            reason = f"Exact specialization: '{spec_actual}' (+{N})"
        elif match >= 0.5:
            scoring['specialization']['score'] = N // 2
            reason = f"Related specialization: '{spec_actual}' (+{N//2})"
        else:
            reason = f"Specialization mismatch: '{spec_actual}' vs '{spec_required}' (+0)"
    else:
        reason = f"Specialization not provided or missing in JD (+0)"
    scoring['specialization']['details'].append(reason)

    # 3. Institution Tier Match
    institution_name = resume_edu.get("institution_tier", "")
    tier_score = 0
    matched_tier = "Not Found"
    if institution_name:
        for tier, univs in Univ_tier.items():
            if any(univ.lower() in institution_name.lower() for univ in univs):
                raw = Tier_score.get(tier, 1)
                tier_score = round((raw / 5) * O)
                matched_tier = tier
                reason = f"Matched '{institution_name}' to {tier} (Raw: {raw}/5) (+{tier_score})"
                break
        else:
            tier_score = round((1 / 5) * O)
            reason = f"Institution '{institution_name}' not matched. Default score used (+{tier_score})"
    else:
        reason = "Institution not provided in resume (+0)"
    scoring['institution']['score'] = tier_score
    scoring['institution']['details'].append(reason)

    # 4. GPA Score
    gpa = resume_edu.get("gpa", 0)
    gpa_score = 0
    try:
        gpa_val = float(gpa)
        if gpa_val >= 75:
            gpa_score = P
            reason = f"GPA {gpa_val}% ≥ 75% (+{P})"
        else:
            reason = f"GPA {gpa_val}% < 75% (+0)"
    except Exception:
        reason = "Invalid or missing GPA (+0)"
    scoring['gpa']['score'] = gpa_score
    scoring['gpa']['details'].append(reason)

    # Final total
    total_score = sum([
        scoring['degree']['score'],
        scoring['specialization']['score'],
        scoring['institution']['score'],
        scoring['gpa']['score']
    ])

    summary = {
        "total_education_score": total_score,
        "component_scores": {
            "degree": scoring['degree']['score'],
            "specialization": scoring['specialization']['score'],
            "institution": scoring['institution']['score'],
            "gpa": scoring['gpa']['score']
        },
        "match_details": {
            "degree": scoring['degree']['details'],
            "specialization": scoring['specialization']['details'],
            "institution": scoring['institution']['details'],
            "gpa": scoring['gpa']['details']
        }
    }

    return {
        "success": True,
        "message": "Education scoring completed.",
        "score_summary": summary,
        "TERMINATE": True
    }

async def certification_score_tool(
    jd_requirements: Dict,
    resume_data: Dict,
    certification_max_score: float = 100,
    certification_weight: float = 0.15
) -> Dict:
    """
    Evaluate certification matching based on core and tool-related certifications.
    Return structure is standardized like skill_score_tool.
    """
    jd_cert = jd_requirements.get("ai_matching_parameters", {}).get("certification_matching", {})
    resume_cert = resume_data.get("ai_matching_parameters", {}).get("certification_matching", {})

    j = 0.6 * certification_weight  # Core Certification (60%)
    k = 0.4 * certification_weight  # Tool Certification (40%)

    Q = round(certification_max_score * j)  # Core Certification
    R = round(certification_max_score * k)  # Tool Certification

    scoring = {
        'core': {'score': 0, 'matches': []},
        'tool': {'score': 0, 'matches': []}
    }

    jd_core_certs = jd_cert.get("certifications_expected", [])
    jd_tool_certs = jd_cert.get("tools_and_technologies", [])
    resume_certs = resume_cert.get("certifications_expected", [])

    # Core Certification Matching
    core_match_count = 0
    for jd_cert_req in jd_core_certs:
        for resume_cert in resume_certs:
            if similar(jd_cert_req, resume_cert.get("name", "")) >= 0.9:
                status = resume_cert.get("status", "").lower()
                if "active" in status or "valid" in status:
                    core_match_count += 1
                    scoring['core']['matches'].append(
                        f"{jd_cert_req} → Matched with active: {resume_cert.get('name')} (+1)"
                    )
                else:
                    core_match_count += 0.5
                    scoring['core']['matches'].append(
                        f"{jd_cert_req} → Matched but expired: {resume_cert.get('name')} (+0.5)"
                    )
                break
        else:
            scoring['core']['matches'].append(f"{jd_cert_req} → No match found (+0)")

    scoring['core']['score'] = round((core_match_count / len(jd_core_certs)) * Q) if jd_core_certs else 0

    # Tool Certification Matching
    tool_match_count = 0
    for jd_tool_req in jd_tool_certs:
        for resume_cert in resume_certs:
            if similar(jd_tool_req, resume_cert.get("name", "")) >= 0.8:
                tool_match_count += 1
                scoring['tool']['matches'].append(
                    f"{jd_tool_req} → Matched with: {resume_cert.get('name')} (+1)"
                )
                break
        else:
            scoring['tool']['matches'].append(f"{jd_tool_req} → No match found (+0)")

    scoring['tool']['score'] = round((tool_match_count / len(jd_tool_certs)) * R) if jd_tool_certs else 0

    total_score = scoring['core']['score'] + scoring['tool']['score']

    summary = {
            "total_certification_score": total_score,
            "component_scores": {
                "core_certifications": scoring['core']['score'],
                "tool_certifications": scoring['tool']['score']
            },
            "match_details": {
                "core_certifications": scoring['core']['matches'],
                "tool_certifications": scoring['tool']['matches']
            }
        }

    return {
        "success": True,
        "message": "Certification scoring completed.",
        "score_summary": summary,
        "TERMINATE": True
    }

async def location_score_tool(
    jd_requirements: Dict,
    resume_data: Dict,
    location_max_score: float = 100,
    location_weight: float = 0.1
) -> Dict:
    """
    Evaluate location matching based on city match and relocation willingness.
    
    Args:
        jd_requirements: Job description with 'ai_matching_parameters' structure
        resume_data: Candidate resume with matching structure
        location_max_score: Maximum possible score for location section
        location_weight: Weight of location section in total evaluation
        
    Returns:
        Dict with Total_location_score, reasoning, and TERMINATE flag
    """
    # Extract location parameters
    jd_loc = jd_requirements.get("ai_matching_parameters", {}).get("location_preference", {})
    resume_loc = resume_data.get("ai_matching_parameters", {}).get("location_preference", {})
    
    # Component weights (j > k) summing to location_weight
    j = 0.7 * location_weight  # City Match (70% of weight)
    k = 0.3 * location_weight  # Relocation (30% of weight)
    
    # Max points per component
    S = round(location_max_score * j)  # City Match
    T = round(location_max_score * k)  # Relocation
    
    # Initialize scoring
    scoring = {
        'city': {'score': 0, 'reason': ""},
        'relocation': {'score': 0, 'reason': ""}
    }
    
    # 1. City Match
    required_city = jd_loc.get("city_match", "").lower().strip()
    candidate_city = resume_loc.get("city_match", "").lower().strip()
    
    if required_city and candidate_city and required_city == candidate_city:
        scoring['city']['score'] = S
        scoring['city']['reason'] = f"Exact city match: '{candidate_city}' → +{S}"
    else:
        scoring['city']['reason'] = f"City mismatch: Expected '{required_city}' → +0"
    
    # 2. Relocation Willingness (only considered if city doesn't match)
    if scoring['city']['score'] == 0:
        willing_to_relocate = resume_loc.get("relocation_required", False)
        if willing_to_relocate:
            scoring['relocation']['score'] = T
            scoring['relocation']['reason'] = "Candidate willing to relocate → +{T}"
        else:
            scoring['relocation']['reason'] = "Candidate not willing to relocate → +0"
    else:
        scoring['relocation']['reason'] = "City already matches (relocation irrelevant) → +0"
    
    # Calculate total score
    total_score = scoring['city']['score'] + scoring['relocation']['score']
    
    # Build detailed reasoning
    reasoning = f"""
LOCATION MATCHING ANALYSIS:

City Match (Max {S}):
{scoring['city']['reason']}

Relocation Willingness (Max {T}):
{scoring['relocation']['reason']}

→ TOTAL LOCATION SCORE: {total_score}/{location_max_score}
"""
    
    return {
        "Total_location_score": total_score,
        "reasoning": reasoning.strip(),
        "component_scores": {
            "city_match": scoring['city']['score'],
            "relocation": scoring['relocation']['score']
        },
        "TERMINATE": True
    }

async def availability_score_tool(
    jd_requirements: Dict,
    resume_data: Dict,
    availability_max_score: float = 100,
    # availability_weight: float = 0.05
) -> Dict:
    """
    Evaluate candidate availability against job requirements.
    
    Args:
        jd_requirements: Job description with 'ai_matching_parameters' structure
        resume_data: Candidate resume with matching structure
        availability_max_score: Maximum possible score for availability section
        availability_weight: Weight of availability section in total evaluation
        
    Returns:
        Dict with Total_availability_score, reasoning, and TERMINATE flag
    """
    # Extract parameters from both JD and resume
    jd_avail = jd_requirements.get("ai_matching_parameters", {}).get("availability", {})
    resume_avail = resume_data.get("ai_matching_parameters", {}).get("availability", {})
    
    # Get requirements and candidate status
    jd_notice_max = str(jd_avail.get("max_notice_period", "immediate")).lower()
    candidate_notice = str(resume_avail.get("notice_period", "")).lower().strip()
    
    # Initialize scoring
    scoring = {
        'score': 0,
        'reason': "",
        'jd_requirement': f"JD requires: {jd_notice_max} notice",
        'candidate_status': f"Candidate notice: {candidate_notice if candidate_notice else 'Not specified'}"
    }
    
    # Convert all notice periods to days for comparison
    def parse_notice(notice: str) -> int:
        notice = notice.lower()
        if "immediate" in notice or "0" in notice:
            return 0
        elif "1 month" in notice or "30 days" in notice:
            return 30
        elif "2 months" in notice:
            return 60
        elif "3 months" in notice:
            return 90
        return -1  # Unparseable
    
    jd_max_days = parse_notice(jd_notice_max)
    candidate_days = parse_notice(candidate_notice)
    
    # Score calculation
    if candidate_days == -1:  # Unclear notice period
        scoring['reason'] = "Notice period not clearly specified → 0"
    elif candidate_days <= jd_max_days:
        if candidate_days == 0:
            scoring['score'] = availability_max_score
            scoring['reason'] = "Immediate availability → Full score"
        else:
            scoring['score'] = availability_max_score // 2
            scoring['reason'] = f"Notice period ({candidate_notice}) within JD limit ({jd_notice_max}) → Half score"
    else:
        scoring['reason'] = f"Notice period ({candidate_notice}) exceeds JD limit ({jd_notice_max}) → 0"
    
    # Build detailed reasoning
    reasoning = f"""
AVAILABILITY ANALYSIS:

{scoring['jd_requirement']}
{scoring['candidate_status']}
{scoring['reason']}

→ TOTAL AVAILABILITY SCORE: {scoring['score']}/{availability_max_score}
"""
    
    return {
        "Total_availability_score": scoring['score'],
        "reasoning": reasoning.strip(),
        "component_scores": {
            "notice_period_match": scoring['score']
        },
        "TERMINATE": True
    }

async def cultural_fit_score_tool(
    jd_requirements: Dict,
    resume_data: Dict,
    culturalfit_max_score: float = 100,
    culturalfit_weight: float = 0.1
) -> Dict:
    """
    Evaluate cultural fit based on value alignment and tone match.
    
    Args:
        jd_requirements: Job description with 'ai_matching_parameters' structure
        resume_data: Candidate resume with matching structure
        culturalfit_max_score: Maximum possible score for cultural fit section
        culturalfit_weight: Weight of cultural fit section in total evaluation
        
    Returns:
        Dict with Total_culturalfit_score, reasoning, and TERMINATE flag
    """
    # Extract cultural fit parameters
    jd_culture = jd_requirements.get("ai_matching_parameters", {}).get("cultural_fit", {})
    resume_culture = resume_data.get("ai_matching_parameters", {}).get("cultural_fit", {})
    
    # Component weights (j = k) summing to culturalfit_weight
    j = 0.5 * culturalfit_weight  # Value Alignment (50% of weight)
    k = 0.5 * culturalfit_weight  # Tone Match (50% of weight)
    
    # Max points per component
    A = round(culturalfit_max_score * j)  # Value Alignment
    B = round(culturalfit_max_score * k)  # Tone Match
    
    # Initialize scoring
    scoring = {
        'values': {'score': 0, 'matches': [], 'jd_values': [], 'candidate_values': []},
        'tone': {'score': 0, 'assessment': ""}
    }
    
    # 1. Value Alignment Matching
    jd_values = jd_culture.get("value_alignment", [])
    candidate_values = resume_culture.get("value_alignment", [])
    
    if jd_values and candidate_values:
        scoring['values']['jd_values'] = jd_values
        scoring['values']['candidate_values'] = candidate_values
        
        # Calculate alignment score
        matched_values = 0
        for jd_val in jd_values:
            for cand_val in candidate_values:
                if similar(jd_val, cand_val) >= 0.8:  # Strong match
                    matched_values += 1
                    scoring['values']['matches'].append(f"Strong match: '{jd_val}' ↔ '{cand_val}'")
                    break
                elif similar(jd_val, cand_val) >= 0.6:  # Related match
                    matched_values += 0.5
                    scoring['values']['matches'].append(f"Related match: '{jd_val}' ~ '{cand_val}'")
                    break
        
        # Calculate proportional score
        if jd_values:
            scoring['values']['score'] = round((matched_values / len(jd_values)) * A)
    else:
        scoring['values']['matches'].append("No values specified for comparison → +0")
    
    # 2. Tone Assessment
    jd_tone = jd_culture.get("tone_and_communication", "").lower()
    candidate_tone = resume_culture.get("tone_and_communication", "").lower()
    
    if jd_tone and candidate_tone:
        tone_sim = similar(jd_tone, candidate_tone)
        if tone_sim >= 0.8:
            scoring['tone']['score'] = B
            scoring['tone']['assessment'] = f"Professional tone match → +{B}"
        elif tone_sim >= 0.6:
            scoring['tone']['score'] = B // 2
            scoring['tone']['assessment'] = f"Neutral tone → +{B//2}"
    else:
        scoring['tone']['assessment'] = "Insufficient tone data → +0"
    
    # Calculate total score
    total_score = scoring['values']['score'] + scoring['tone']['score']
    
    # Build detailed reasoning
    reasoning = f"""
CULTURAL FIT ANALYSIS:

Value Alignment (Max {A}):
JD Values: {', '.join(scoring['values']['jd_values'])}
Candidate Values: {', '.join(scoring['values']['candidate_values'])}
{chr(10).join(scoring['values']['matches'])}
→ Value Alignment Score: {scoring['values']['score']}/{A}

Tone Match (Max {B}):
{scoring['tone']['assessment']}
→ Tone Match Score: {scoring['tone']['score']}/{B}

→ TOTAL CULTURAL FIT SCORE: {total_score}/{culturalfit_max_score}
"""
    
    return {
        "Total_culturalfit_score": total_score,
        "reasoning": reasoning.strip(),
        "component_scores": {
            "value_alignment": scoring['values']['score'],
            "tone_match": scoring['tone']['score']
        },
        "TERMINATE": True
    }

async def diversity_score_tool(
    jd_requirements: Dict,
    resume_data: Dict,
    diversity_max_score: float = 100,
    diversity_weight: float = 0.15
) -> Dict:
    """
    Evaluate diversity alignment based on values, work style, and communication.
    
    Args:
        jd_requirements: Job description with 'ai_matching_parameters' structure
        resume_data: Candidate resume with matching structure
        diversity_max_score: Maximum possible score for diversity section
        diversity_weight: Weight of diversity section in total evaluation
        
    Returns:
        Dict with Total_diversity_score, reasoning, and TERMINATE flag
    """
    # Extract diversity parameters
    jd_div = jd_requirements.get("ai_matching_parameters", {}).get("diversity", {})
    resume_div = resume_data.get("ai_matching_parameters", {}).get("diversity", {})

    
    # Component weights (j > k > l) summing to diversity_weight
    base_weights = [3, 2, 1]  # 3:2:1 ratio
    total_base = sum(base_weights)
    j, k, l = [diversity_weight * w / total_base for w in base_weights]
    
    # Max points per component
    A = round(diversity_max_score * j)  # Values Alignment
    B = round(diversity_max_score * k)  # Work Style
    C = round(diversity_max_score * l)  # Communication
    
    # Initialize scoring
    scoring = {
        'values': {'score': 0, 'matches': [], 'jd_values': [], 'candidate_values': []},
        'work_style': {'score': 0, 'assessment': ""},
        'communication': {'score': 0, 'assessment': ""}
    }
    
    # 1. Values Alignment (Most Important)
    jd_values = jd_div.get("values", [])
    candidate_values = resume_div.get("values", [])
    
    if jd_values and candidate_values:
        scoring['values']['jd_values'] = jd_values
        scoring['values']['candidate_values'] = candidate_values
        
        matched_strength = 0
        for jd_val in jd_values:
            best_match = {"value": "", "score": 0}
            for cand_val in candidate_values:
                current_sim = await similar(jd_val, cand_val)
                if current_sim > best_match["score"]:
                    best_match = {"value": cand_val, "score": current_sim}
            
            if best_match["score"] >= 0.8:
                matched_strength += 1
                scoring['values']['matches'].append(f"Strong: '{jd_val}' ↔ '{best_match['value']}'")
            elif best_match["score"] >= 0.6:
                matched_strength += 0.5
                scoring['values']['matches'].append(f"Moderate: '{jd_val}' ~ '{best_match['value']}'")
        
        # Calculate proportional score
        if jd_values:
            scoring['values']['score'] = round((matched_strength / len(jd_values)) * A)
    else:
        scoring['values']['matches'].append("No values specified for comparison → +0")
    
    # 2. Work Style Match
    jd_work_style = jd_div.get("work_style", "").lower()
    candidate_work_style = resume_div.get("work_style", "").lower()
    
    if jd_work_style and candidate_work_style:
        style_sim = await similar(jd_work_style, candidate_work_style)
        if style_sim >= 0.8:
            scoring['work_style']['score'] = B
            scoring['work_style']['assessment'] = f"Full work style match → +{B}"
        elif style_sim >= 0.6:
            scoring['work_style']['score'] = B // 2
            scoring['work_style']['assessment'] = f"Partial work style match → +{B//2}"
    else:
        scoring['work_style']['assessment'] = "Insufficient work style data → +0"
    
    # 3. Communication Assessment
    communication_indicators = resume_div.get("communication_indicators", [])
    strong_terms = ["excellent communicator", "strong presentation skills", "effective cross-functional collaboration"]
    adequate_terms = ["good communication", "team communication", "clear written communication"]
    
    strong_count = sum(1 for term in communication_indicators 
                    if any(await similar(term, strong_term) >= 0.8 for strong_term in strong_terms))

    adequate_count = sum(1 for term in communication_indicators 
                        if any(await similar(term, adequate_term) >= 0.8 for adequate_term in adequate_terms))

    
    if strong_count >= 2:
        scoring['communication']['score'] = C
        scoring['communication']['assessment'] = f"Strong communicator ({strong_count} indicators) → +{C}"
    elif adequate_count >= 2 or strong_count >= 1:
        scoring['communication']['score'] = C // 2
        scoring['communication']['assessment'] = f"Adequate communicator → +{C//2}"
    else:
        scoring['communication']['assessment'] = "Weak communication evidence → +0"
    
    # Calculate total score
    total_score = sum([
        scoring['values']['score'],
        scoring['work_style']['score'],
        scoring['communication']['score']
    ])
    
    # Build detailed reasoning
    reasoning = f"""
            DIVERSITY ALIGNMENT ANALYSIS:

            Values Alignment (Max {A}):
            JD Values: {', '.join(scoring['values']['jd_values'])}
            Candidate Values: {', '.join(scoring['values']['candidate_values'])}
            {chr(10).join(scoring['values']['matches'])}
            → Values Score: {scoring['values']['score']}/{A}

            Work Style Match (Max {B}):
            {scoring['work_style']['assessment']}
            → Work Style Score: {scoring['work_style']['score']}/{B}

            Communication (Max {C}):
            {scoring['communication']['assessment']}
            → Communication Score: {scoring['communication']['score']}/{C}

            → TOTAL DIVERSITY SCORE: {total_score}/{diversity_max_score}
            """
    
    return {
        "Total_diversity_score": total_score,
        "reasoning": reasoning.strip(),
        "component_scores": {
            "values_alignment": scoring['values']['score'],
            "work_style": scoring['work_style']['score'],
            "communication": scoring['communication']['score']
        },
        "TERMINATE": True
    }