# import asyncio
# import json
# from autogen_agentchat.agents import AssistantAgent
# from autogen_core import CancellationToken
# from autogen_agentchat.messages import TextMessage
# from autogen_ext.models.openai import OpenAIChatCompletionClient
# from templates import (skill_format_prompt, experience_format_prompt, education_format_prompt, location_format_prompt, availability_format_prompt, 
#                        certification_format_prompt, culturalfit_format_prompt, diversity_format_prompt)
# import asyncio
# from autogen_agentchat.conditions import TextMentionTermination
# from autogen_agentchat.ui import Console
# from autogen_agentchat.teams import RoundRobinGroupChat
# from pymongo import MongoClient
# from dotenv import load_dotenv
# import os
# import dirtyjson
# import datetime


# load_dotenv()
# os.environ["AUTOGEN_USE_DOCKER"] = "False"

# mongo_uri = os.getenv("MONGO_URI")
# client = MongoClient(mongo_uri)
# jd_collection = client["ATS"]["parsed_jds"]
# resume_collection = client["ATS"]["parsed_resumes"]
# score_collection = client["ATS"]["candidate_scores"]

# # Get latest JD and all resumes
# jd = jd_collection.find_one(sort=[("created_at", -1)])
# resumes = list(resume_collection.find({}))

# for resume in resumes:
#     evaluation_result = {
#         "candidate_name": resume["personal_info"]["full_name"],  # Access current resume in loop
#         "assessment_date": datetime.datetime.now(datetime.UTC),
#         "agents": [],
#         "total_score": 0,
#         "status": "completed"
#     }

# # jd = {
# #   "_id": {
# #     "$oid": "6847f0a45a3f97fec661f88f"
# #   },
# #   "job_title": "Services Software Engineer – Off-Shore",
# #   "company_name": "string",
# #   "department": "Professional Services",
# #   "job_level": "Mid-Level",
# #   "skills": {
# #     "hard_skills": [
# #       {
# #         "skill_name": "SQL",
# #         "proficiency_required": "Intermediate",
# #         "is_mandatory": True,
# #         "alternatives": [
# #           "SQL Server Management Studio",
# #           "SQL Server Reporting Services",
# #           "SQL Server Integration Services"
# #         ]
# #       },
# #       {
# #         "skill_name": "JavaScript",
# #         "proficiency_required": "Intermediate",
# #         "is_mandatory": False,
# #         "alternatives": [
# #           "HTML",
# #           "CSS"
# #         ]
# #       },
# #       {
# #         "skill_name": "Microsoft Excel",
# #         "proficiency_required": "Intermediate",
# #         "is_mandatory": False,
# #         "alternatives": []
# #       },
# #       {
# #         "skill_name": "Object-Oriented Programming",
# #         "proficiency_required": "Intermediate",
# #         "is_mandatory": False,
# #         "alternatives": [
# #           "C#",
# #           "ASP.NET"
# #         ]
# #       },
# #       {
# #         "skill_name": "Azure DevOps",
# #         "proficiency_required": "Beginner",
# #         "is_mandatory": False,
# #         "alternatives": []
# #       }
# #     ],
# #     "soft_skills": [
# #       "Time management",
# #       "Leadership",
# #       "Interpersonal skills",
# #       "Critical thinking",
# #       "Problem-solving",
# #       "Communication"
# #     ],
# #     "tools_technologies": [
# #       {
# #         "tool_name": "Microsoft Office",
# #         "proficiency_required": "Intermediate",
# #         "is_mandatory": False
# #       }
# #     ]
# #   },
# #   "experience": {
# #     "total_years_required": {
# #       "min": 1,
# #       "max": 3
# #     },
# #     "relevant_experience_years": {
# #       "min": 1,
# #       "max": 3
# #     },
# #     "preferred_job_titles": [
# #       "SQL Developer",
# #       "Software Engineer"
# #     ],
# #     "preferred_industries": [
# #       "Information Technology",
# #       "Software Development"
# #     ],
# #     "acceptable_employment_gap": 6
# #   },
# #   "education": {
# #     "minimum_degree": "Bachelor",
# #     "preferred_specializations": [
# #       "Computer Science",
# #       "Engineering"
# #     ],
# #     "institution_tier_preference": "Any",
# #     "minimum_gpa": 3,
# #     "is_education_mandatory": True
# #   },
# #   "certifications": {
# #     "required_certifications": [],
# #     "preferred_certifications": []
# #   },
# #   "location": {
# #     "work_locations": [
# #       "Off-Shore"
# #     ],
# #     "work_mode": "Remote",
# #     "relocation_required": False,
# #     "relocation_assistance": False
# #   },
# #   "availability": {
# #     "max_notice_period": 30,
# #     "preferred_start_date": "2023-11-01",
# #     "urgency_level": "Normal"
# #   },
# #   "cultural_fit": {
# #     "company_values": [
# #       "Dedication to client success",
# #       "Collaboration",
# #       "Innovation"
# #     ],
# #     "work_culture_keywords": [
# #       "Fast-paced",
# #       "Team-oriented"
# #     ],
# #     "team_structure": "Collaborative"
# #   },
# #   "diversity_preferences": {
# #     "diversity_goals": [],
# #     "inclusive_language": []
# #   },
# #   "compensation": {
# #     "salary_range": {
# #       "min": 60000,
# #       "max": 80000,
# #       "currency": "USD"
# #     }
# #   },
# #   "metadata": {
# #     "created_date": "2023-10-15",
# #     "posted_by": "HR Department",
# #     "job_priority": "High",
# #     "application_deadline": "2023-11-15"
# #   },
# #   "job_summary": "The Services Software Engineer - Off-Shore at a professional services company is responsible for creating databases and managing data in both pre-and post-sales. Key responsibilities include building and analyzing SQL queries, creating SQL scripts, optimizing conversions, and assisting support teams. Required qualifications include a Bachelor's degree in Computer Science or Engineering, 1-3 years of experience with SQL Server, HTML, JavaScript, and experience in a similar role. Strong skills in time management, leadership, critical thinking, and communication are essential.",
# #   "created_at": {
# #     "$date": "2025-06-10T08:45:24.001Z"
# #   }
# # }

# # resumes = {
# #   "_id": {
# #     "$oid": "6847f60c19f84464adbf5e43"
# #   },
# #   "personal_info": {
# #     "full_name": "Sneha Kulkarni",
# #     "email": "sneha.qa@datavalidate.in",
# #     "phone": "+91-8887744556",
# #     "current_location": {
# #       "city": "Chennai",
# #       "state": "Tamil Nadu",
# #       "country": "India"
# #     },
# #     "linkedin_url": "string",
# #     "portfolio_url": "string"
# #   },
# #   "skills": {
# #     "hard_skills": [
# #       {
# #         "skill_name": "Manual Testing",
# #         "proficiency_level": "Expert",
# #         "years_of_experience": 5,
# #         "last_used": "Currently using",
# #         "frequency_mentioned": 1,
# #         "context": "Key Skills"
# #       },
# #       {
# #         "skill_name": "Data Validation",
# #         "proficiency_level": "Expert",
# #         "years_of_experience": 5,
# #         "last_used": "Currently using",
# #         "frequency_mentioned": 1,
# #         "context": "Key Skills"
# #       },
# #       {
# #         "skill_name": "Regression Testing",
# #         "proficiency_level": "Expert",
# #         "years_of_experience": 5,
# #         "last_used": "Currently using",
# #         "frequency_mentioned": 1,
# #         "context": "Key Skills"
# #       },
# #       {
# #         "skill_name": "SQL (Complex Queries, Joins, Aggregations)",
# #         "proficiency_level": "Expert",
# #         "years_of_experience": 5,
# #         "last_used": "Currently using",
# #         "frequency_mentioned": 1,
# #         "context": "Key Skills"
# #       },
# #       {
# #         "skill_name": "ETL Test Planning & Verification",
# #         "proficiency_level": "Expert",
# #         "years_of_experience": 5,
# #         "last_used": "Currently using",
# #         "frequency_mentioned": 1,
# #         "context": "Key Skills"
# #       },
# #       {
# #         "skill_name": "Report & Dashboard Testing (SSRS, Tableau basics)",
# #         "proficiency_level": "Intermediate",
# #         "years_of_experience": 2,
# #         "last_used": "Currently using",
# #         "frequency_mentioned": 1,
# #         "context": "Key Skills"
# #       },
# #       {
# #         "skill_name": "QA Process Improvement",
# #         "proficiency_level": "Expert",
# #         "years_of_experience": 5,
# #         "last_used": "Currently using",
# #         "frequency_mentioned": 1,
# #         "context": "Key Skills"
# #       },
# #       {
# #         "skill_name": "Mapping Documents Review",
# #         "proficiency_level": "Expert",
# #         "years_of_experience": 5,
# #         "last_used": "Currently using",
# #         "frequency_mentioned": 1,
# #         "context": "Key Skills"
# #       },
# #       {
# #         "skill_name": "Cross-Functional Communication",
# #         "proficiency_level": "Expert",
# #         "years_of_experience": 5,
# #         "last_used": "Currently using",
# #         "frequency_mentioned": 1,
# #         "context": "Key Skills"
# #       },
# #       {
# #         "skill_name": "Agile / Scrum",
# #         "proficiency_level": "Intermediate",
# #         "years_of_experience": 5,
# #         "last_used": "Currently using",
# #         "frequency_mentioned": 1,
# #         "context": "Key Skills"
# #       },
# #       {
# #         "skill_name": "JIRA",
# #         "proficiency_level": "Expert",
# #         "years_of_experience": 5,
# #         "last_used": "Currently using",
# #         "frequency_mentioned": 1,
# #         "context": "Technical Tools"
# #       },
# #       {
# #         "skill_name": "TestRail",
# #         "proficiency_level": "Intermediate",
# #         "years_of_experience": 2,
# #         "last_used": "Currently using",
# #         "frequency_mentioned": 1,
# #         "context": "Technical Tools"
# #       }
# #     ],
# #     "soft_skills": [
# #       "Attention to detail",
# #       "Collaboration",
# #       "Analytical thinking"
# #     ],
# #     "tools_technologies": [
# #       {
# #         "tool_name": "SQL Server",
# #         "proficiency_level": "Expert",
# #         "years_of_experience": 5,
# #         "last_used": "Currently using"
# #       },
# #       {
# #         "tool_name": "SSRS",
# #         "proficiency_level": "Intermediate",
# #         "years_of_experience": 2,
# #         "last_used": "Currently using"
# #       },
# #       {
# #         "tool_name": "MS Excel",
# #         "proficiency_level": "Expert",
# #         "years_of_experience": 5,
# #         "last_used": "Currently using"
# #       },
# #       {
# #         "tool_name": "Azure DevOps",
# #         "proficiency_level": "Intermediate",
# #         "years_of_experience": 2,
# #         "last_used": "Currently using"
# #       },
# #       {
# #         "tool_name": "Agile Boards",
# #         "proficiency_level": "Intermediate",
# #         "years_of_experience": 2,
# #         "last_used": "Currently using"
# #       },
# #       {
# #         "tool_name": "Confluence",
# #         "proficiency_level": "Intermediate",
# #         "years_of_experience": 2,
# #         "last_used": "Currently using"
# #       }
# #     ]
# #   },
# #   "experience": {
# #     "total_years": 5,
# #     "relevant_years": 5,
# #     "employment_history": [
# #       {
# #         "job_title": "Senior QA Engineer – Data Services",
# #         "company_name": "IntegraTech Consulting",
# #         "industry": "IT/Consulting",
# #         "start_date": "2021-03-01",
# #         "end_date": "Present",
# #         "duration_months": 33,
# #         "responsibilities": [
# #           "Designed and implemented test cases for data conversion projects for healthcare and insurance clients.",
# #           "Validated over 150 custom reports by mapping functional requirements to underlying SQL logic.",
# #           "Partnered with software engineers and business analysts to flag data mismatches during integration cycles.",
# #           "Improved QA turnaround time by 20% by proposing reusable test templates and checklists.",
# #           "Led internal sessions on writing efficient SQL queries for non-technical QA team members.",
# #           "Maintained clear documentation and test logs for internal handovers and client audits."
# #         ],
# #         "achievements": [
# #           "Improved QA turnaround time by 20%."
# #         ],
# #         "technologies_used": [
# #           "SQL",
# #           "JIRA",
# #           "TestRail"
# #         ]
# #       },
# #       {
# #         "job_title": "QA Analyst (Data & Reporting)",
# #         "company_name": "CodeAnchor Solutions",
# #         "industry": "IT/Consulting",
# #         "start_date": "2018-08-01",
# #         "end_date": "2021-02-28",
# #         "duration_months": 31,
# #         "responsibilities": [
# #           "Executed QA for data loading and transformation projects using client mapping documents.",
# #           "Wrote and optimized SQL queries to verify data against source systems.",
# #           "Participated in requirement grooming sessions to clarify test scenarios and field-level validations.",
# #           "Reported defects via JIRA and tracked their resolution closely through QA cycles."
# #         ],
# #         "achievements": [],
# #         "technologies_used": [
# #           "SQL",
# #           "JIRA"
# #         ]
# #       }
# #     ],
# #     "employment_gaps": [],
# #     "career_progression": "Upward"
# #   },
# #   "education": {
# #     "degrees": [
# #       {
# #         "degree_type": "Bachelor",
# #         "specialization": "Computer Science",
# #         "institution_name": "University of Madras",
# #         "institution_tier": "Tier-2",
# #         "graduation_year": 2018,
# #         "gpa": "string",
# #         "gpa_scale": "string",
# #         "relevant_coursework": []
# #       }
# #     ],
# #     "additional_education": []
# #   },
# #   "certifications": [
# #     {
# #       "certification_name": "Advanced SQL for Testers",
# #       "issuing_organization": "Udemy",
# #       "issue_date": "string",
# #       "expiry_date": "No expiry",
# #       "credential_id": "string",
# #       "status": "Active",
# #       "verification_url": "string"
# #     },
# #     {
# #       "certification_name": "ETL Testing Masterclass",
# #       "issuing_organization": "Simplilearn",
# #       "issue_date": "string",
# #       "expiry_date": "No expiry",
# #       "credential_id": "string",
# #       "status": "Active",
# #       "verification_url": "string"
# #     }
# #   ],
# #   "location_preferences": {
# #     "current_location": {
# #       "city": "Chennai",
# #       "state": "Tamil Nadu",
# #       "country": "India"
# #     },
# #     "willing_to_relocate": False,
# #     "preferred_locations": [],
# #     "remote_work_preference": "Onsite"
# #   },
# #   "availability": {
# #     "current_notice_period": 30,
# #     "earliest_start_date": "2023-11-01",
# #     "current_employment_status": "Employed",
# #     "availability_for_interview": "Weekends only"
# #   },
# #   "cultural_fit_indicators": {
# #     "value_keywords": [
# #       "Data integrity",
# #       "Collaboration",
# #       "Efficiency"
# #     ],
# #     "work_style_indicators": [
# #       "Team player",
# #       "Detail-oriented"
# #     ],
# #     "language_tone": "Professional",
# #     "leadership_indicators": [
# #       "Mentorship",
# #       "Initiative"
# #     ],
# #     "innovation_indicators": [
# #       "Process improvement"
# #     ]
# #   },
# #   "additional_info": {
# #     "languages": [
# #       {
# #         "language": "English",
# #         "proficiency": "Fluent"
# #       },
# #       {
# #         "language": "Tamil",
# #         "proficiency": "Fluent"
# #       }
# #     ],
# #     "publications": [],
# #     "awards": [],
# #     "volunteer_work": [],
# #     "interests": []
# #   },
# #   "metadata": {
# #     "resume_version": "1.0",
# #     "last_updated": "2023-10-10",
# #     "source": "Upload",
# #     "parsing_confidence": 0.95,
# #     "file_format": "PDF",
# #     "total_sections_parsed": 6
# #   },
# #   "summary": "Meticulous and data-driven QA Engineer with over 5 years of experience in validating complex ETL pipelines, reporting modules, and database transformations. Proven expertise in SQL and a strong track record in QA process design, test documentation, and cross-functional collaboration. Recognized for data integrity and efficiency improvements, leading to a 20% reduction in QA turnaround time. Effective communicator and mentor, experienced in Agile environments and dedicated to enhancing QA processes.",
# #   "created_at": {
# #     "$date": "2025-06-10T09:08:28.255Z"
# #   }
# # }

# # name = resumes["personal_info"]["full_name"]

# # async def main() -> None:
# #     model_client = OpenAIChatCompletionClient(model="gpt-4o-mini", seed=42, temperature=0)
 
# #     assistant = AssistantAgent(
# #         name="assistant",
# #         system_message=skill_format_prompt,
# #         model_client=model_client,
# #     )
 
# #     cancellation_token = CancellationToken()
    
# #     response = await assistant.on_messages([TextMessage(content=f"{jd}, {resumes}", source="user")], cancellation_token)
# #     result = response.chat_message.content
    
# #     if isinstance(result,str):
# #         try:
# #             result = json.loads(result)
# #         except json.JSONDecodeError:
# #             try:
# #                 result = dirtyjson.loads(result)
# #             except Exception as e:
# #                 result = result
                
# #     print(result)
    
# #     experience_total = sum(float(value) for key, value in result.items() if key != "Remarks")
# #     print(experience_total)
    
# #     await model_client.close()
 
# # asyncio.run(main())

# async def evaluate_single_resume(jd, resumes) -> None:
#     model_client = OpenAIChatCompletionClient(model="gpt-4o-mini", seed=42, temperature=0)

#     agent1 = AssistantAgent("SkillAssistant", system_message=skill_format_prompt, model_client=model_client)
#     agent2 = AssistantAgent("ExperienceAssistant", system_message=experience_format_prompt, model_client=model_client)
#     agent3 = AssistantAgent("EducationAssistant", system_message=education_format_prompt, model_client=model_client)
#     agent4 = AssistantAgent("LocationAssistant", system_message=location_format_prompt, model_client=model_client)
#     agent5 = AssistantAgent("AvailabilityAssistant", system_message=availability_format_prompt, model_client=model_client)
#     agent6 = AssistantAgent("CertificationAssistant", system_message=certification_format_prompt, model_client=model_client)
#     agent7 = AssistantAgent("CulturalfitAssistant", system_message=culturalfit_format_prompt, model_client=model_client)
#     agent8 = AssistantAgent("DiversityAssistant", system_message=diversity_format_prompt, model_client=model_client)
   
#     termination = TextMentionTermination("TERMINATE")
#     team = RoundRobinGroupChat([agent1, agent2, agent3, agent4, agent5, agent6, agent7, agent8], termination_condition=termination, max_turns=8)

#     result = await Console(team.run_stream(task=f"{jd}, {resumes}"))   

#     print("\nAgent Output with Scores:\n")
#     total_combined_score = 0

#     for message in result.messages:
#         if hasattr(message, 'source') and message.source.endswith('Assistant'):
#             print(f"Processing agent: {message.source}")
            
#             try:
#                 content = json.loads(message.content) if isinstance(message.content, str) else message.content
#                 numeric_scores = [
#                     float(value) 
#                     for key, value in content.items() 
#                     if key != "Remarks" and str(value).replace('.', '').isdigit()
#                 ]
#                 agent_score = sum(numeric_scores)
#                 total_combined_score += agent_score
                
#                 # Add agent to the agents array
#                 evaluation_result["agents"].append({
#                     "agent_name": message.source,
#                     "content": content,
#                     "total_agent_score": agent_score,
#                     "remarks": content.get("Remarks", "")
#                 })
                
#             except (json.JSONDecodeError, AttributeError) as e:
#                 print(f"Error parsing content: {e}")
#                 evaluation_result["agents"].append({
#                     "agent_name": message.source,
#                     "error": str(e)
#                 })

#     evaluation_result["total_score"] = total_combined_score

#     return evaluation_result
#     # Update the total score in the document
#     # evaluation_result["total_score"] = total_combined_score

#     # Insert the complete evaluation document
#     # result = score_collection.insert_one(evaluation_result)
#     # document_id = result.inserted_id

#     # print(f"Total Combined Score: {total_combined_score}")
#     # print(f"All results stored under single document ID: {document_id}")

# # asyncio.run(evaluate_single_resume(jd, resumes))

# async def main() -> None:
#     # Assuming jd is your job description
#     # and resumes is a list of resumes to evaluate
#     resumes = list(resume_collection.find({}))
    
#     evaluation_results = []
    
#     for resume in resumes[0,10]:
#         print(f"\nEvaluating resume: {resume}") 
#         try:
#             result = await evaluate_single_resume(jd, resume)
#             evaluation_results.append(result)
            
#             # Insert each evaluation into MongoDB
#             score_collection.insert_one(result)
#             print(f"Stored evaluation for resume with total score: {result['total_score']}")
            
#         except Exception as e:
#             print(f"Error evaluating resume: {e}")
#             evaluation_results.append({
#                 "resume": resume,
#                 "error": str(e)
#             })
    
#     print("\nBatch processing complete!")
#     print(f"Evaluated {len(evaluation_results)} resumes")

# asyncio.run(main())

# ________________________________________________________________________________________________________________

# import asyncio
# import json
# from autogen_agentchat.agents import AssistantAgent
# from autogen_core import CancellationToken
# from autogen_agentchat.messages import TextMessage
# from autogen_ext.models.openai import OpenAIChatCompletionClient
# from templates import (skill_format_prompt, experience_format_prompt, education_format_prompt, location_format_prompt, 
#                       availability_format_prompt, certification_format_prompt, culturalfit_format_prompt, diversity_format_prompt)
# from autogen_agentchat.conditions import TextMentionTermination
# from autogen_agentchat.ui import Console
# from autogen_agentchat.teams import RoundRobinGroupChat
# from pymongo import MongoClient
# from dotenv import load_dotenv
# import os
# import dirtyjson
# import datetime
# from typing import List, Dict, Any
# from tenacity import retry, stop_after_attempt, wait_exponential

# load_dotenv()
# os.environ["AUTOGEN_USE_DOCKER"] = "False"

# # MongoDB setup
# mongo_uri = os.getenv("MONGO_URI")
# client = MongoClient(mongo_uri)
# jd_collection = client["ATS"]["parsed_jds"]
# resume_collection = client["ATS"]["parsed_resumes"]
# score_collection = client["ATS"]["candidate_scores"]
# rank_collection = client["ATS"]["candidate_ranks"]

# skill_weight= 30
# experience_weight= 10
# education_weight= 10
# certification_weight= 10
# location_weight= 10
# availability_weight= 10
# culturalfit_weight= 10
# diversity_weight= 10

# # Configuration
# BATCH_SIZE = 5  # Number of resumes to process in parallel
# MAX_RETRIES = 3  # Max retries for each resume evaluation
# MODEL_NAME = "gpt-4o-mini"

# async def create_evaluation_result(resume: Dict) -> Dict:
#     """Create a fresh evaluation result dictionary for a resume."""
#     return {
#         "candidate_name": resume["personal_info"]["full_name"],
#         "assessment_date": datetime.datetime.now(datetime.UTC),
#         "job_description_id": jd["_id"],
#         "resume_id": resume["_id"],
#         "agents": [],
#         "total_score": 0,
#         "status": "pending",
#         "attempts": 0,
#         "errors": []
#     }

# async def rank_candidates(jd_id: str) -> None:
#     """Rank all evaluated candidates using only their latest evaluation."""
#     # Get only the most recent evaluation for each candidate
#     pipeline = [
#         {"$match": {"job_description_id": jd_id, "status": "completed"}},
#         {"$sort": {"assessment_date": -1}},  # Newest first
#         {"$group": {
#             "_id": "$resume_id",
#             "candidate_name": {"$first": "$candidate_name"},
#             "latest_score": {"$first": "$total_score"},
#             "resume_id": {"$first": "$resume_id"},
#             "assessment_date": {"$first": "$assessment_date"}
#         }},
#         {"$sort": {"latest_score": -1}},
#         {"$project": {
#             "candidate_name": 1,
#             "latest_score": 1,
#             "resume_id": 1,
#             "assessment_date": 1
#         }}
#     ]
    
#     evaluations = list(score_collection.aggregate(pipeline))
    
#     # Prepare ranking data
#     ranking_data = {
#         "job_description_id": jd_id,
#         "ranking_date": datetime.datetime.now(datetime.UTC),
#         "total_candidates": len(evaluations),
#         "rankings": [
#             {
#                 "rank": rank,
#                 "resume_id": eval["resume_id"],
#                 "candidate_name": eval["candidate_name"],
#                 "score": eval["latest_score"],
#                 "assessment_date": eval["assessment_date"]
#             }
#             for rank, eval in enumerate(evaluations, start=1)
#         ],
#         "statistics": {
#             "average_score": sum(e["latest_score"] for e in evaluations) / len(evaluations) if evaluations else 0,
#             "top_score": evaluations[0]["latest_score"] if evaluations else 0,
#             "lowest_score": evaluations[-1]["latest_score"] if evaluations else 0
#         }
#     }
    
#     # Store in database
#     rank_collection.update_one(
#         {"job_description_id": jd_id},
#         {"$set": ranking_data},
#         upsert=True
#     )
    
#     return ranking_data

# @retry(stop=stop_after_attempt(MAX_RETRIES), wait=wait_exponential(multiplier=1, min=4, max=10))
# async def evaluate_single_resume(jd: Dict, resume: Dict, evaluation_result: Dict) -> Dict:
#     """Evaluate a single resume against the job description with retry logic."""
#     try:
#         model_client = OpenAIChatCompletionClient(model=MODEL_NAME, seed=42, temperature=0)

#         # Create agents
#         agents = [
#             AssistantAgent("SkillAssistant", system_message=skill_format_prompt, model_client=model_client),
#             AssistantAgent("ExperienceAssistant", system_message=experience_format_prompt, model_client=model_client),
#             AssistantAgent("EducationAssistant", system_message=education_format_prompt, model_client=model_client),
#             AssistantAgent("LocationAssistant", system_message=location_format_prompt, model_client=model_client),
#             AssistantAgent("AvailabilityAssistant", system_message=availability_format_prompt, model_client=model_client),
#             AssistantAgent("CertificationAssistant", system_message=certification_format_prompt, model_client=model_client),
#             AssistantAgent("CulturalfitAssistant", system_message=culturalfit_format_prompt, model_client=model_client),
#             AssistantAgent("DiversityAssistant", system_message=diversity_format_prompt, model_client=model_client)
#         ]
        
#         termination = TextMentionTermination("TERMINATE")
#         team = RoundRobinGroupChat(agents, termination_condition=termination, max_turns=8)

#         # Run evaluation
#         result = await Console(team.run_stream(task=f"{jd}, {resume}"))
        
#         # Process results
#         total_combined_score = 0
#         evaluation_result["agents"] = []

#         for message in result.messages:
#             if hasattr(message, 'source') and message.source.endswith('Assistant'):
#                 try:
#                     content = json.loads(message.content) if isinstance(message.content, str) else message.content
#                     numeric_scores = [
#                         float(value) 
#                         for key, value in content.items() 
#                         if key != "Remarks" and str(value).replace('.', '').isdigit()
#                     ]
#                     agent_score = sum(numeric_scores)
#                     total_combined_score += agent_score
                    
#                     evaluation_result["agents"].append({
#                         "agent_name": message.source,
#                         "content": content,
#                         "total_agent_score": agent_score,
#                         "remarks": content.get("Remarks", "")
#                     })
                    
#                 except (json.JSONDecodeError, AttributeError) as e:
#                     evaluation_result["agents"].append({
#                         "agent_name": message.source,
#                         "error": str(e)
#                     })
#                     raise  # Will trigger retry

#         evaluation_result["total_score"] = total_combined_score
#         evaluation_result["status"] = "completed"
#         evaluation_result["completed_at"] = datetime.datetime.now(datetime.UTC)
        
#         return evaluation_result
        
#     except Exception as e:
#         evaluation_result["attempts"] += 1
#         evaluation_result["errors"].append({
#             "attempt": evaluation_result["attempts"],
#             "error": str(e),
#             "timestamp": datetime.datetime.now(datetime.UTC)
#         })
#         raise  # Will trigger retry
#     finally:
#         try:
#             await model_client.close()
#         except:
#             pass

# async def process_batch(batch: List[Dict], jd: Dict) -> List[Dict]:
#     """Process a batch of resumes in parallel."""
#     tasks = []
#     for resume in batch:
#         evaluation_result = await create_evaluation_result(resume)
#         task = asyncio.create_task(
#             evaluate_single_resume(jd, resume, evaluation_result),
#             name=f"eval_{resume['_id']}"
#         )
#         tasks.append(task)
    
#     return await asyncio.gather(*tasks, return_exceptions=True)

# async def main() -> None:
#     """Main function to process all resumes in batches."""
#     # Get the latest JD and all resumes
#     global jd
#     jd = jd_collection.find_one(sort=[("created_at", -1)])
#     all_resumes = list(resume_collection.find({}))
    
#     print(f"\nStarting batch processing for {len(all_resumes)} resumes against JD: {jd['job_title']}")
#     print(f"Configuration: {BATCH_SIZE} resumes per batch, {MAX_RETRIES} max retries per resume\n")
    
#     # Process in batches
#     for i in range(0, len(all_resumes), BATCH_SIZE):
#         batch = all_resumes[i:i + BATCH_SIZE]
#         print(f"\nProcessing batch {i//BATCH_SIZE + 1} of {(len(all_resumes)-1)//BATCH_SIZE + 1} "
#               f"({len(batch)} resumes): {', '.join(r['personal_info']['full_name'] for r in batch)}")
        
#         try:
#             batch_results = await process_batch(batch, jd)
            
#             # Store results and handle errors
#             successful = 0
#             for result in batch_results:
#                 if isinstance(result, Exception):
#                     print(f"Error processing resume: {str(result)}")
#                     continue
                
#                 # Store in MongoDB
#                 score_collection.insert_one(result)
#                 successful += 1
#                 print(f"  ✓ {result['candidate_name']}: Score {result['total_score']}")
            
#             print(f"Batch completed: {successful} successful, {len(batch) - successful} failed")
            
#         except Exception as e:
#             print(f"Error processing batch: {str(e)}")
    
#     # After all batches are processed, rank the candidates
#     print("\nGenerating candidate rankings...")
#     ranking_data = await rank_candidates(jd["_id"])
    
#     # Print summary
#     print("\nTop Candidates:")
#     for rank in ranking_data["rankings"][:5]:
#         print(f"{rank['rank']}. {rank['candidate_name']} (Score: {rank['score']:.2f})")
    
#     print("\nBatch processing complete!")
    
#     # Generate summary report
#     print(f"\nSummary:")
#     print(f"- Total resumes processed: {len(all_resumes)}")
#     print(f"- Unique candidates ranked: {ranking_data['total_candidates']}")
#     print(f"- Average score: {ranking_data['statistics']['average_score']:.2f}")
#     print(f"- Top score: {ranking_data['statistics']['top_score']:.2f}")
#     print(f"- Score range: {ranking_data['statistics']['lowest_score']:.2f} to {ranking_data['statistics']['top_score']:.2f}")

# if __name__ == "__main__":
#     asyncio.run(main())

import asyncio
import json
from autogen_agentchat.agents import AssistantAgent
from autogen_ext.models.openai import OpenAIChatCompletionClient
from templates import (skill_format_prompt, experience_format_prompt, education_format_prompt, location_format_prompt, 
                      availability_format_prompt, certification_format_prompt, culturalfit_format_prompt, diversity_format_prompt)
from autogen_agentchat.conditions import TextMentionTermination
from autogen_agentchat.ui import Console
from autogen_agentchat.teams import RoundRobinGroupChat
from pymongo import MongoClient
from dotenv import load_dotenv
import os
import datetime
from typing import List, Dict
from tenacity import retry, stop_after_attempt, wait_exponential

load_dotenv()
os.environ["AUTOGEN_USE_DOCKER"] = "False"

# MongoDB setup
mongo_uri = os.getenv("MONGO_URI")
client = MongoClient(mongo_uri)
jd_collection = client["ATS"]["parsed_jds"]
resume_collection = client["ATS"]["parsed_resumes"]
score_collection = client["ATS"]["candidate_scores"]
rank_collection = client["ATS"]["candidate_ranks"]

# Weight configuration
AGENT_WEIGHTS = {
    "SkillAssistant": 30,
    "ExperienceAssistant": 10,
    "EducationAssistant": 10,
    "CertificationAssistant": 10,
    "LocationAssistant": 10,
    "AvailabilityAssistant": 10,
    "CulturalfitAssistant": 10,
    "DiversityAssistant": 10
}

# Configuration
BATCH_SIZE = 5  # Number of resumes to process in parallel
MAX_RETRIES = 3  # Max retries for each resume evaluation
MODEL_NAME = "gpt-4o-mini"

async def create_evaluation_result(resume: Dict) -> Dict:
    """Create a fresh evaluation result dictionary for a resume."""
    return {
        "candidate_name": resume["personal_info"]["full_name"],
        "assessment_date": datetime.datetime.now(datetime.UTC),
        "job_description_id": jd["_id"],
        "resume_id": resume["_id"],
        "agents": [],
        "total_raw_score": 0,
        "status": "pending",
        "attempts": 0,
        "errors": []
    }

async def rank_candidates(jd_id: str) -> None:
    """Rank all evaluated candidates using only their latest evaluation."""
    # Get only the most recent evaluation for each candidate
    pipeline = [
        {"$match": {"job_description_id": jd_id, "status": "completed"}},
        {"$sort": {"assessment_date": -1}},  # Newest first
        {"$group": {
            "_id": "$resume_id",
            "candidate_name": {"$first": "$candidate_name"},
            "latest_weighted_score": {"$first": "$total_weighted_score"},
            "latest_raw_score": {"$first": "$total_raw_score"},
            "resume_id": {"$first": "$resume_id"},
            "assessment_date": {"$first": "$assessment_date"}
        }},
        {"$sort": {"latest_weighted_score": -1}},
        {"$project": {
            "candidate_name": 1,
            "latest_weighted_score": 1,
            "latest_raw_score": 1,
            "resume_id": 1,
            "assessment_date": 1
        }}
    ]
    
    evaluations = list(score_collection.aggregate(pipeline))
    
    # Prepare ranking data
    ranking_data = {
        "job_description_id": jd_id,
        "ranking_date": datetime.datetime.now(datetime.UTC),
        "total_candidates": len(evaluations),
        "rankings": [
            {
                "rank": rank,
                "resume_id": eval["resume_id"],
                "candidate_name": eval["candidate_name"],
                "weighted_score": eval["latest_weighted_score"],
                "raw_score": eval["latest_raw_score"],
                "assessment_date": eval["assessment_date"]
            }
            for rank, eval in enumerate(evaluations, start=1)
        ],
        "statistics": {
            "average_weighted_score": sum(e["latest_weighted_score"] for e in evaluations) / len(evaluations) if evaluations else 0,
            "average_raw_score": sum(e["latest_raw_score"] for e in evaluations) / len(evaluations) if evaluations else 0,
            "top_weighted_score": evaluations[0]["latest_weighted_score"] if evaluations else 0,
            "lowest_weighted_score": evaluations[-1]["latest_weighted_score"] if evaluations else 0
        }
    }
    
    # Store in database
    rank_collection.update_one(
        {"job_description_id": jd_id},
        {"$set": ranking_data},
        upsert=True
    )
    
    return ranking_data

@retry(stop=stop_after_attempt(MAX_RETRIES), wait=wait_exponential(multiplier=1, min=4, max=10))
async def evaluate_single_resume(jd: Dict, resume: Dict, evaluation_result: Dict) -> Dict:
    """Evaluate a single resume against the job description with retry logic."""
    try:
        model_client = OpenAIChatCompletionClient(model=MODEL_NAME, seed=42, temperature=0)
        
        # Create agents
        agents = [
            AssistantAgent("SkillAssistant", system_message=skill_format_prompt, model_client=model_client),
            AssistantAgent("ExperienceAssistant", system_message=experience_format_prompt, model_client=model_client),
            AssistantAgent("EducationAssistant", system_message=education_format_prompt, model_client=model_client),
            AssistantAgent("LocationAssistant", system_message=location_format_prompt, model_client=model_client),
            AssistantAgent("AvailabilityAssistant", system_message=availability_format_prompt, model_client=model_client),
            AssistantAgent("CertificationAssistant", system_message=certification_format_prompt, model_client=model_client),
            AssistantAgent("CulturalfitAssistant", system_message=culturalfit_format_prompt, model_client=model_client),
            AssistantAgent("DiversityAssistant", system_message=diversity_format_prompt, model_client=model_client)
        ]
        
        termination = TextMentionTermination("TERMINATE")
        team = RoundRobinGroupChat(agents, termination_condition=termination, max_turns=8)

        # Run evaluation
        result = await Console(team.run_stream(task=f"{jd}, {resume}"))
        
        # Process results - Only collect raw scores
        total_raw_score = 0
        evaluation_result["agents"] = []

        for message in result.messages:
            if hasattr(message, 'source') and message.source.endswith('Assistant'):
                try:
                    content = json.loads(message.content) if isinstance(message.content, str) else message.content
                    numeric_scores = [
                        float(value) 
                        for key, value in content.items() 
                        if key != "Remarks" and str(value).replace('.', '').isdigit()
                    ]
                    agent_raw_score = sum(numeric_scores)
                    total_raw_score += agent_raw_score
                    
                    evaluation_result["agents"].append({
                        "agent_name": message.source,
                        "content": content,
                        "raw_score": agent_raw_score,
                        "remarks": content.get("Remarks", "")
                    })
                    
                except (json.JSONDecodeError, AttributeError) as e:
                    evaluation_result["agents"].append({
                        "agent_name": message.source,
                        "error": str(e)
                    })
                    raise  # Will trigger retry

        evaluation_result["total_raw_score"] = total_raw_score
        evaluation_result["status"] = "completed"
        evaluation_result["completed_at"] = datetime.datetime.now(datetime.UTC)
        
        return evaluation_result
        
    except Exception as e:
        evaluation_result["attempts"] += 1
        evaluation_result["errors"].append({
            "attempt": evaluation_result["attempts"],
            "error": str(e),
            "timestamp": datetime.datetime.now(datetime.UTC)
        })
        raise  
    finally:
        try:
            await model_client.close()
        except:
            pass

async def process_batch(batch: List[Dict], jd: Dict) -> List[Dict]:
    """Process a batch of resumes in parallel."""
    tasks = []
    for resume in batch:
        evaluation_result = await create_evaluation_result(resume)
        task = asyncio.create_task(
            evaluate_single_resume(jd, resume, evaluation_result),
            name=f"eval_{resume['_id']}"
        )
        tasks.append(task)
    
    return await asyncio.gather(*tasks, return_exceptions=True)

async def main() -> None:
    """Main function to process all resumes in batches."""
    # Get the latest JD and all resumes
    global jd
    jd = jd_collection.find_one(sort=[("created_at", -1)])
    all_resumes = list(resume_collection.find({}))
    
    print(f"\nStarting batch processing for {len(all_resumes)} resumes against JD: {jd['job_title']}")
    print(f"Configuration: {BATCH_SIZE} resumes per batch, {MAX_RETRIES} max retries per resume")
    
    # Process in batches
    for i in range(0, len(all_resumes), BATCH_SIZE):
        batch = all_resumes[i:i + BATCH_SIZE]
        print(f"\nProcessing batch {i//BATCH_SIZE + 1} of {(len(all_resumes)-1)//BATCH_SIZE + 1} "
              f"({len(batch)} resumes): {', '.join(r['personal_info']['full_name'] for r in batch)}")
        
        try:
            batch_results = await process_batch(batch, jd)
            
            # Store results and handle errors
            successful = 0
            for result in batch_results:
                if isinstance(result, Exception):
                    print(f"Error processing resume: {str(result)}")
                    continue
                
                # Calculate weighted scores here in main function
                total_weighted_score = 0
                for agent_data in result["agents"]:
                    if "raw_score" in agent_data:
                        agent_weight = AGENT_WEIGHTS.get(agent_data["agent_name"], 1)
                        agent_weighted_score = agent_data["raw_score"] * agent_weight
                        
                        # Add weight info to agent data
                        agent_data["weight"] = agent_weight
                        agent_data["weighted_score"] = agent_weighted_score
                        
                        total_weighted_score += agent_weighted_score
                        
                        # Print individual agent scores
                        print(f"    {agent_data['agent_name']}: Raw Score = {agent_data['raw_score']:.2f}, Weight = {agent_weight}, Weighted Score = {agent_weighted_score:.2f}")
                
                # Add weighted score to result
                result["total_weighted_score"] = total_weighted_score
                
                # Store in MongoDB
                score_collection.insert_one(result)
                successful += 1
                print(f"  ✓ {result['candidate_name']}: Raw Score = {result['total_raw_score']:.2f}, Weighted Score = {result['total_weighted_score']:.2f}")
            
            print(f"Batch completed: {successful} successful, {len(batch) - successful} failed")
            
        except Exception as e:
            print(f"Error processing batch: {str(e)}")
    
    # After all batches are processed, rank the candidates
    print("\nGenerating candidate rankings...")
    ranking_data = await rank_candidates(jd["_id"])
    
    # Print summary with both raw and weighted scores
    print("\nTop Candidates (Ranked by Weighted Score):")
    for rank in ranking_data["rankings"][:10]:  # Show top 10
        print(f"{rank['rank']:2d}. {rank['candidate_name']:<25} | Raw: {rank['raw_score']:6.2f} | Weighted: {rank['weighted_score']:7.2f}")
    
    print("\nBatch processing complete!")
    
    # Generate summary report
    print(f"\nSummary:")
    print(f"- Total resumes processed: {len(all_resumes)}")
    print(f"- Unique candidates ranked: {ranking_data['total_candidates']}")
    print(f"- Average raw score: {ranking_data['statistics']['average_raw_score']:.2f}")
    print(f"- Average weighted score: {ranking_data['statistics']['average_weighted_score']:.2f}")
    print(f"- Top weighted score: {ranking_data['statistics']['top_weighted_score']:.2f}")
    print(f"- Weighted score range: {ranking_data['statistics']['lowest_weighted_score']:.2f} to {ranking_data['statistics']['top_weighted_score']:.2f}")

if __name__ == "__main__":
    asyncio.run(main())