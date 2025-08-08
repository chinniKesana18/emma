# import requests
# import os
# from dotenv import load_dotenv
# import json

# load_dotenv()

# api_key = os.getenv("OPENAI_API_KEY")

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

# response_format = {
#   "scoring_config": {
#     "skill_max_score": "",
#     "experience_max_score": "",
#     "education_max_score":"" ,
#     "certification_max_score": "",
#     "location_max_score": "",
#     "availability_max_score":"" ,
#     "culturalfit_max_score": "",
#     "diversity_max_score": ""
#   },
#   "agent_weights": {
#     "SkillAssistant":"" ,
#     "ExperienceAssistant": "",
#     "EducationAssistant": "",
#     "CertificationAssistant": "",
#     "LocationAssistant": "",
#     "AvailabilityAssistant": "",
#     "CulturalfitAssistant": "",
#     "DiversityAssistant": ""
#   }
# }

# def normalize_weights(weights):
#     """Normalize weights to sum to exactly 100"""
#     total = sum(weights.values())
#     if total == 100:
#         return weights
    
#     # Calculate scaling factor
#     scale_factor = 100 / total
    
#     # Apply scaling and round to integers
#     normalized = {}
#     for key, value in weights.items():
#         normalized[key] = max(5, round(value * scale_factor))  # Minimum 5
    
#     # Adjust for rounding errors
#     current_sum = sum(normalized.values())
#     diff = 100 - current_sum
    
#     if diff != 0:
#         # Find the largest weight to adjust
#         max_key = max(normalized.keys(), key=lambda k: normalized[k])
#         normalized[max_key] += diff
    
#     return normalized

# def llm_calling(query):
#     prompt = f"""
# You are a configuration generator that creates JSON configurations for a hiring/evaluation system based on user preferences expressed in natural language.

# CRITICAL REQUIREMENTS:
# 1. Agent weights MUST sum to exactly 100
# 2. All scoring values must be EXACTLY 5 (fixed value)
# 3. All weights must be positive integers (minimum 5)

# Configuration Structure:

# scoring_config: All values must be EXACTLY 5 (fixed value)
# - skill_max_score: Technical skills evaluation (always 5)
# - experience_max_score: Work experience evaluation (always 5)  
# - education_max_score: Educational background evaluation (always 5)
# - certification_max_score: Professional certifications evaluation (always 5)
# - location_max_score: Geographic location evaluation (always 5)
# - availability_max_score: Schedule/timing availability evaluation (always 5)
# - culturalfit_max_score: Cultural fit evaluation (always 5)
# - diversity_max_score: Diversity considerations evaluation (always 5)

# agent_weights: Must sum to EXACTLY 100
# - SkillAssistant: Skills evaluation weight
# - ExperienceAssistant: Experience evaluation weight
# - EducationAssistant: Education evaluation weight
# - CertificationAssistant: Certification evaluation weight
# - LocationAssistant: Location evaluation weight
# - AvailabilityAssistant: Availability evaluation weight
# - CulturalfitAssistant: Cultural fit evaluation weight
# - DiversityAssistant: Diversity evaluation weight

# Weight Distribution Guidelines:
# - High priority: 25-30%
# - Medium priority: 15-20%
# - Low priority: 5-10%
# - Minimum weight: 5 for any agent

# Query Interpretation:
# - "default" → Use balanced weights (20, 20, 10, 10, 10, 10, 10, 10)
# - Single criterion → Give 25%, distribute remaining 75% among others
# - Two criteria → Give each 22%, distribute remaining 56% among others
# - "remote work" → LocationAssistant 25%, AvailabilityAssistant 20%
# - "technical skills" → SkillAssistant 25%, CertificationAssistant 15%
# - "entry level" → EducationAssistant 25%, DiversityAssistant 15%

# VERIFICATION CHECKLIST:
# ✓ All scoring_config values are EXACTLY 5
# ✓ All agent_weights are positive integers ≥ 5
# ✓ Agent weights sum to exactly 100
# ✓ Valid JSON format with no extra text

# Strictly return only a single JSON object with two keys: scoring_config and agent_weights.

# the format for the default weights will be as {default_values}

# Provide me the response in the json format like this {response_format} do not include any other keys or words or '''json like these.

# Do not include single quotes (') in the provided response use only double quotes (").

# here is the user query{query}
# """
#     response = requests.post(
#     url="https://api.openai.com/v1/chat/completions",
#     headers={
#         "Content-Type": "application/json",
#         "Authorization": f"Bearer {api_key}",
#     },
#     json={
#         "model": "gpt-4o-mini",
#         "messages": [
#             {"role": "system", "content": "You are a helpful assistant."},
#             {"role": "user", "content": prompt},
#         ],
#         "temperature": 0.1,
#     },
#     )
#     if response.status_code == 200:
#         try:
#             result_text = response.json()["choices"][0]["message"]["content"].strip()
            
#             # Clean up common formatting issues
#             result_text = result_text.replace("```json", "").replace("```", "").strip()
            
#             # Try to parse and normalize the weights
#             try:
#                 data = json.loads(result_text)
#                 if "agent_weights" in data:
#                     data["agent_weights"] = normalize_weights(data["agent_weights"])
#                     result_text = json.dumps(data)
#             except:
#                 pass
            
#             return result_text
        
#         except Exception as ex:
#             print(f"Exception during extraction {ex}")
#             return ""
#     else:
#         print(f"Request failed with status code {response.status_code}: {response.text}")
#         return ""
    
# def validate_response(response_text):
#     """Validate the JSON response"""
#     try:
#         data = json.loads(response_text)
        
#         # Check required keys
#         if "scoring_config" not in data or "agent_weights" not in data:
#             return False, "Missing required keys"
        
#         # Check scoring config has all required keys
#         required_scoring_keys = [
#             "skill_max_score", "experience_max_score", "education_max_score",
#             "certification_max_score", "location_max_score", "availability_max_score",
#             "culturalfit_max_score", "diversity_max_score"
#         ]
        
#         for key in required_scoring_keys:
#             if key not in data["scoring_config"]:
#                 return False, f"Missing scoring key: {key}"
        
#         # Check agent weights has all required keys
#         required_weight_keys = [
#             "SkillAssistant", "ExperienceAssistant", "EducationAssistant",
#             "CertificationAssistant", "LocationAssistant", "AvailabilityAssistant",
#             "CulturalfitAssistant", "DiversityAssistant"
#         ]
        
#         for key in required_weight_keys:
#             if key not in data["agent_weights"]:
#                 return False, f"Missing weight key: {key}"
        
#         # Check agent weights sum to 100
#         total_weight = sum(data["agent_weights"].values())
#         if total_weight != 100:
#             return False, f"Agent weights sum to {total_weight}, not 100"
        
#         # Check all scoring values are exactly 5
#         scores = list(data["scoring_config"].values())
#         if not all(score == 5 for score in scores):
#             return False, f"Scoring values must all be 5, got: {scores}"
        
#         # Check all weights are positive
#         for key, weight in data["agent_weights"].items():
#             if weight < 5:
#                 return False, f"{key} weight is {weight}, minimum is 5"
        
#         return True, "Valid response"
    
#     except json.JSONDecodeError:
#         return False, "Invalid JSON format"
#     except Exception as e:
#         return False, f"Validation error: {str(e)}"

# def generate_fallback_config(query):
#     """Generate a fallback configuration if LLM fails"""
#     query_lower = query.lower()
    
#     # Start with default weights
#     weights = {
#         "SkillAssistant": 20,
#         "ExperienceAssistant": 20,
#         "EducationAssistant": 10,
#         "CertificationAssistant": 10,
#         "LocationAssistant": 10,
#         "AvailabilityAssistant": 10,
#         "CulturalfitAssistant": 10,
#         "DiversityAssistant": 10
#     }
    
#     # Adjust based on query
#     if "skill" in query_lower:
#         weights["SkillAssistant"] = 25
#         weights["ExperienceAssistant"] = 15
#     elif "experience" in query_lower:
#         weights["ExperienceAssistant"] = 25
#         weights["SkillAssistant"] = 15
#     elif "diversity" in query_lower:
#         weights["DiversityAssistant"] = 25
#         weights["CulturalfitAssistant"] = 15
#     elif "cultural" in query_lower or "culture" in query_lower:
#         weights["CulturalfitAssistant"] = 25
#         weights["DiversityAssistant"] = 15
#     elif "remote" in query_lower or "location" in query_lower:
#         weights["LocationAssistant"] = 25
#         weights["AvailabilityAssistant"] = 20
#         weights["SkillAssistant"] = 15
#         weights["ExperienceAssistant"] = 15
#     elif "entry" in query_lower:
#         weights["EducationAssistant"] = 25
#         weights["DiversityAssistant"] = 15
#         weights["SkillAssistant"] = 15
#         weights["ExperienceAssistant"] = 15
    
#     # Normalize to sum to 100
#     weights = normalize_weights(weights)
    
#     return json.dumps({
#         "scoring_config": {
#             "skill_max_score": 5,
#             "experience_max_score": 5,
#             "education_max_score": 5,
#             "certification_max_score": 5,
#             "location_max_score": 5,
#             "availability_max_score": 5,
#             "culturalfit_max_score": 5,
#             "diversity_max_score": 5
#         },
#         "agent_weights": weights
#     })

# def test_queries():
#     """Test function with various queries"""
#     test_cases = [
#         "entry level but experienced",
#         "good fit for our company",
#         "don't care about location",
#         "skills matter more than education",
#         "startup hiring"
#     ]
    
#     print("Testing Configuration Generator")
#     print("=" * 50)
    
#     results = {"valid": 0, "invalid": 0}
    
#     for i, query in enumerate(test_cases, 1):
#         print(f"\nTest {i}: '{query}'")
#         print("-" * 30)
        
#         result = llm_calling(query)
#         if result:
#             print(f"Raw Response: {result}")
            
#             # Validate response
#             is_valid, message = validate_response(result)
#             if is_valid:
#                 print(f"✅ VALID: {message}")
#                 results["valid"] += 1
                
#                 # Pretty print the JSON
#                 try:
#                     parsed = json.loads(result)
#                     print("Formatted Response:")
#                     print(json.dumps(parsed, indent=2))
#                 except:
#                     pass
#             else:
#                 print(f"❌ INVALID: {message}")
#                 results["invalid"] += 1
                
#                 # Try fallback configuration
#                 print("Generating fallback configuration...")
#                 fallback = generate_fallback_config(query)
#                 is_valid_fallback, fallback_message = validate_response(fallback)
#                 if is_valid_fallback:
#                     print(f"✅ FALLBACK VALID: {fallback_message}")
#                     print("Fallback Configuration:")
#                     print(json.dumps(json.loads(fallback), indent=2))
#         else:
#             print("❌ No response received")
#             results["invalid"] += 1
        
#         print("-" * 30)
    
#     print(f"\nTest Summary: {results['valid']} valid, {results['invalid']} invalid")
#     print(f"Success rate: {results['valid']}/{len(test_cases)} ({results['valid']/len(test_cases)*100:.1f}%)")

# if __name__ == "__main__":
    # Check if API key is set
    # if not api_key:
    #     print("❌ Error: OPENAI_API_KEY not found in environment variables")
    #     print("Please create a .env file with your OpenAI API key:")
    #     print("OPENAI_API_KEY=your_api_key_here")
    #     exit(1)
    
    # print("Choose testing option:")
    # print("1. Run automated tests")
    # print("2. Interactive testing")
    
    # choice = input("Enter choice (1 or 2): ").strip()
    
    # if choice == "1":
    #     test_queries()
    # elif choice == "2":
    #     print("\nInteractive Testing Mode")
    #     print("Type 'quit' to exit")
    #     print("-" * 30)
        
    #     while True:
    #         query = input("\nEnter your query: ").strip()
    #         if query.lower() == 'quit':
    #             break
            
    #         if query:
    #             result = llm_calling(query)
    #             if result:
    #                 print(f"\nResponse: {result}")
                    
    #                 # Validate response
    #                 is_valid, message = validate_response(result)
    #                 print(f"Validation: {'✅ VALID' if is_valid else '❌ INVALID'} - {message}")
                    
    #                 if is_valid:
    #                     try:
    #                         parsed = json.loads(result)
    #                         print("\nFormatted Response:")
    #                         print(json.dumps(parsed, indent=2))
    #                     except:
    #                         pass
    #                 else:
    #                     # Offer fallback
    #                     print("Generating fallback configuration...")
    #                     fallback = generate_fallback_config(query)
    #                     print("Fallback Configuration:")
    #                     print(json.dumps(json.loads(fallback), indent=2))
    #             else:
    #                 print("No response received")
    # else:
    #     print("Invalid choice. Please run the script again.")

def generate_hiring_config(query):
    """
    Complete function to generate hiring configuration from natural language query.
    
    Args:
        query (str): Natural language description of hiring preferences
        
    Returns:
        dict: Configuration dictionary with scoring_config and agent_weights
        
    Raises:
        Exception: If API key is not set or other critical errors occur
    """
    import requests
    import os
    from dotenv import load_dotenv
    import json
    
    # Load environment variables
    load_dotenv()
    api_key = os.getenv("OPENAI_API_KEY")
    
    if not api_key:
        raise Exception("OPENAI_API_KEY not found in environment variables")
    
    def normalize_weights(weights):
        """Normalize weights to sum to exactly 100"""
        total = sum(weights.values())
        if total == 100:
            return weights
        
        # Calculate scaling factor
        scale_factor = 100 / total
        
        # Apply scaling and round to integers
        normalized = {}
        for key, value in weights.items():
            normalized[key] = max(5, round(value * scale_factor))  # Minimum 5
        
        # Adjust for rounding errors
        current_sum = sum(normalized.values())
        diff = 100 - current_sum
        
        if diff != 0:
            # Find the largest weight to adjust
            max_key = max(normalized.keys(), key=lambda k: normalized[k])
            normalized[max_key] += diff
        
        return normalized
    
    def validate_response(response_text):
        """Validate the JSON response"""
        try:
            data = json.loads(response_text)
            
            # Check required keys
            if "scoring_config" not in data or "agent_weights" not in data:
                return False, "Missing required keys"
            
            # Check scoring config has all required keys
            required_scoring_keys = [
                "skill_max_score", "experience_max_score", "education_max_score",
                "certification_max_score", "location_max_score", "availability_max_score",
                "culturalfit_max_score", "diversity_max_score"
            ]
            
            for key in required_scoring_keys:
                if key not in data["scoring_config"]:
                    return False, f"Missing scoring key: {key}"
            
            # Check agent weights has all required keys
            required_weight_keys = [
                "SkillAssistant", "ExperienceAssistant", "EducationAssistant",
                "CertificationAssistant", "LocationAssistant", "AvailabilityAssistant",
                "CulturalfitAssistant", "DiversityAssistant"
            ]
            
            for key in required_weight_keys:
                if key not in data["agent_weights"]:
                    return False, f"Missing weight key: {key}"
            
            # Check agent weights sum to 100
            total_weight = sum(data["agent_weights"].values())
            if total_weight != 100:
                return False, f"Agent weights sum to {total_weight}, not 100"
            
            # Check all scoring values are exactly 5
            scores = list(data["scoring_config"].values())
            if not all(score == 5 for score in scores):
                return False, f"Scoring values must all be 5, got: {scores}"
            
            # Check all weights are positive
            for key, weight in data["agent_weights"].items():
                if weight < 5:
                    return False, f"{key} weight is {weight}, minimum is 5"
            
            return True, "Valid response"
        
        except json.JSONDecodeError:
            return False, "Invalid JSON format"
        except Exception as e:
            return False, f"Validation error: {str(e)}"
    
    def generate_fallback_config(query):
        """Generate a fallback configuration if LLM fails"""
        query_lower = query.lower()
        
        # Start with default weights
        weights = {
            "SkillAssistant": 20,
            "ExperienceAssistant": 20,
            "EducationAssistant": 10,
            "CertificationAssistant": 10,
            "LocationAssistant": 10,
            "AvailabilityAssistant": 10,
            "CulturalfitAssistant": 10,
            "DiversityAssistant": 10
        }
        
        # Adjust based on query
        if "skill" in query_lower:
            weights["SkillAssistant"] = 25
            weights["ExperienceAssistant"] = 15
        elif "experience" in query_lower:
            weights["ExperienceAssistant"] = 25
            weights["SkillAssistant"] = 15
        elif "diversity" in query_lower:
            weights["DiversityAssistant"] = 25
            weights["CulturalfitAssistant"] = 15
        elif "cultural" in query_lower or "culture" in query_lower:
            weights["CulturalfitAssistant"] = 25
            weights["DiversityAssistant"] = 15
        elif "remote" in query_lower or "location" in query_lower:
            weights["LocationAssistant"] = 25
            weights["AvailabilityAssistant"] = 20
            weights["SkillAssistant"] = 15
            weights["ExperienceAssistant"] = 15
        elif "entry" in query_lower:
            weights["EducationAssistant"] = 25
            weights["DiversityAssistant"] = 15
            weights["SkillAssistant"] = 15
            weights["ExperienceAssistant"] = 15
        
        # Normalize to sum to 100
        weights = normalize_weights(weights)
        
        return {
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
            "agent_weights": weights
        }
    
    # Main logic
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
            "education_max_score": "",
            "certification_max_score": "",
            "location_max_score": "",
            "availability_max_score": "",
            "culturalfit_max_score": "",
            "diversity_max_score": ""
        },
        "agent_weights": {
            "SkillAssistant": "",
            "ExperienceAssistant": "",
            "EducationAssistant": "",
            "CertificationAssistant": "",
            "LocationAssistant": "",
            "AvailabilityAssistant": "",
            "CulturalfitAssistant": "",
            "DiversityAssistant": ""
        }
    }
    
    prompt = f"""
You are a configuration generator that creates JSON configurations for a hiring/evaluation system based on user preferences expressed in natural language.

CRITICAL REQUIREMENTS:
1. Agent weights MUST sum to exactly 100
2. All scoring values must be EXACTLY 5 (fixed value)
3. All weights must be positive integers (minimum 5)

Configuration Structure:

scoring_config: All values must be EXACTLY 5 (fixed value)
- skill_max_score: Technical skills evaluation (always 5)
- experience_max_score: Work experience evaluation (always 5)  
- education_max_score: Educational background evaluation (always 5)
- certification_max_score: Professional certifications evaluation (always 5)
- location_max_score: Geographic location evaluation (always 5)
- availability_max_score: Schedule/timing availability evaluation (always 5)
- culturalfit_max_score: Cultural fit evaluation (always 5)
- diversity_max_score: Diversity considerations evaluation (always 5)

agent_weights: Must sum to EXACTLY 100
- SkillAssistant: Skills evaluation weight
- ExperienceAssistant: Experience evaluation weight
- EducationAssistant: Education evaluation weight
- CertificationAssistant: Certification evaluation weight
- LocationAssistant: Location evaluation weight
- AvailabilityAssistant: Availability evaluation weight
- CulturalfitAssistant: Cultural fit evaluation weight
- DiversityAssistant: Diversity evaluation weight

Weight Distribution Guidelines:
- High priority: 25-30%
- Medium priority: 15-20%
- Low priority: 5-10%
- Minimum weight: 5 for any agent

Query Interpretation:
- "default" → Use balanced weights (20, 20, 10, 10, 10, 10, 10, 10)
- Single criterion → Give 25%, distribute remaining 75% among others
- Two criteria → Give each 22%, distribute remaining 56% among others
- "remote work" → LocationAssistant 25%, AvailabilityAssistant 20%
- "technical skills" → SkillAssistant 25%, CertificationAssistant 15%
- "entry level" → EducationAssistant 25%, DiversityAssistant 15%

VERIFICATION CHECKLIST:
✓ All scoring_config values are EXACTLY 5
✓ All agent_weights are positive integers ≥ 5
✓ Agent weights sum to exactly 100
✓ Valid JSON format with no extra text

Strictly return only a single JSON object with two keys: scoring_config and agent_weights.

the format for the default weights will be as {default_values}

Provide me the response in the json format like this {response_format} do not include any other keys or words or '''json like these.

Do not include single quotes (') in the provided response use only double quotes (").

here is the user query{query}
"""
    
    try:
        # Make API call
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
                "temperature": 0.1,
            },
        )
        
        if response.status_code == 200:
            result_text = response.json()["choices"][0]["message"]["content"].strip()
            
            # Clean up common formatting issues
            result_text = result_text.replace("```json", "").replace("```", "").strip()
            
            # Try to parse and normalize the weights
            try:
                data = json.loads(result_text)
                if "agent_weights" in data:
                    data["agent_weights"] = normalize_weights(data["agent_weights"])
                
                # Validate the response
                is_valid, message = validate_response(json.dumps(data))
                
                if is_valid:
                    return data
                else:
                    print(f"LLM response validation failed: {message}")
                    return generate_fallback_config(query)
                    
            except json.JSONDecodeError:
                return generate_fallback_config(query)
                
        else:
            return generate_fallback_config(query)
            
    except Exception as e:
        print(f"Error during API call: {str(e)}")
        return generate_fallback_config(query)