# from datetime import datetime, timezone
# from typing import List, Optional, Literal, Dict, Any, Union
# import json
#
# import openai
# from fastapi import APIRouter, Depends, HTTPException, status
# from app.core.logger import logger
# from bson import ObjectId, json_util
#
# from app.db.client import get_db
# from app.models.report_model import CandidateReport
#
#
#
#
#
#
#
# # ───────────────────────────────────────────────────────────────────────────────
# # LLM prompt + function spec
# # ───────────────────────────────────────────────────────────────────────────────
# SYSTEM_PROMPT = (
#     "You are an expert recruitment assistant. "
#     "Given the transcript of a prescreening phone call, extract a JSON report "
#     "with the keys defined in the schema you will receive. If information is "
#     "missing, output null or an empty string. Use short phrases for values, "
#     "not full sentences. You must follow the JSON schema exactly."
# )
#
# REPORT_FUNC = {
#     "name": "generate_candidate_report",
#     "description": "Creates a structured prescreening report from the transcript.",
#     "parameters": {
#         "type": "object",
#         "properties": {
#             "interest_level": {"type": "string", "enum": [
#                 "Interested",
#                 "Not Interested",
#                 "Partially Interested",
#                 "Need More Info",
#             ]},
#             "education_background": {"type": ["string", "null"]},
#             "professional_experience": {"type": "string", "enum": ["Fresher", "Experienced"]},
#             "years_experience": {"type": ["number", "null"]},
#             "current_ctc_lpa": {"type": ["number", "null"]},
#             "expected_ctc_lpa": {"type": ["number", "null"]},
#             "shift_willingness": {"type": ["string", "null"]},
#             "work_preference": {"type": ["string", "null"]},
#             "avg_communication_score": {"type": "number", "minimum": 0, "maximum": 5},
#             "score_justification": {"type": "string"},
#         },
#         "required": [
#             "interest_level",
#             "professional_experience",
#             "avg_communication_score",
#             "score_justification",
#         ],
#     },
# }
#
#
# # ───────────────────────────────────────────────────────────────────────────────
# # Helpers
# # ───────────────────────────────────────────────────────────────────────────────
# def _ensure_object_id(id_value: Union[str, ObjectId]) -> ObjectId:
#     """Convert a string to ObjectId if needed."""
#     if isinstance(id_value, ObjectId):
#         return id_value
#     elif isinstance(id_value, str) and ObjectId.is_valid(id_value):
#         return ObjectId(id_value)
#     else:
#         raise ValueError(f"Invalid ObjectId format: {id_value}")
#
#
# def _lookup_call_id(ultravox_call_id: str, db) -> ObjectId:
#     """
#     Return ObjectId of the matching call_log.
#     Fallback: if call_logs entry is missing, infer it from call_transcripts.
#     """
#     try:
#         # First try in call_logs
#         logger.info(f"Looking up call_id for ultravox_call_id: {ultravox_call_id}")
#         call = db.call_logs.find_one(
#             {"ultravox_call_id": ultravox_call_id},
#             {"_id": 1}
#         )
#
#         if call:
#             logger.info(f"Found call_id in call_logs: {call['_id']}")
#             return call["_id"]
#
#         # Fallback to call_transcripts
#         logger.info(f"Call not found in call_logs, checking call_transcripts")
#         row = db.call_transcripts.find_one(
#             {"ultravox_call_id": ultravox_call_id},
#             {"call_id": 1},
#         )
#
#         if row and "call_id" in row:
#             call_id = _ensure_object_id(row["call_id"])
#             logger.info(f"Found call_id in call_transcripts: {call_id}")
#             return call_id
#
#         # Additional fallback: search directly for transcripts with matching ultravox_call_id
#         transcript = db.call_transcripts.find_one(
#             {"ultravox_call_id": ultravox_call_id},
#             {"_id": 1}
#         )
#
#         if transcript:
#             logger.info(f"Found transcript with matching ultravox_call_id")
#             # In this case, we might need to create a stub call_log
#             return transcript["_id"]
#
#         logger.error(f"No call found for ultravox_call_id: {ultravox_call_id}")
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail=f"Call log not found for ultravox_call_id: {ultravox_call_id}"
#         )
#     except Exception as e:
#         logger.error(f"Error looking up call_id: {str(e)}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail=f"Error looking up call: {str(e)}"
#         )
#
#
# def _fetch_user_segments(call_oid: ObjectId, db) -> List[str]:
#     """
#     Return user/candidate utterances, regardless of whether call_id is
#     stored as ObjectId or string.
#     """
#     try:
#         logger.info(f"Fetching transcript segments for call_id: {call_oid}")
#
#         # Log the number of documents that match each condition
#         str_id_count = db.call_transcripts.count_documents({"call_id": str(call_oid)})
#         obj_id_count = db.call_transcripts.count_documents({"call_id": call_oid})
#         logger.info(f"Found {str_id_count} documents with string call_id and {obj_id_count} with ObjectId call_id")
#
#         cursor = db.call_transcripts.find(
#             {
#                 "$or": [
#                     {"call_id": call_oid},
#                     {"call_id": str(call_oid)},  # legacy rows
#                 ],
#                 "role": {"$in": ["user", "candidate"]},
#             },
#             sort=[("ordinal", 1)],
#             projection={"text": 1, "ordinal": 1, "role": 1}
#         )
#
#         segments = []
#         for seg in cursor:
#             segments.append(seg["text"])
#             logger.debug(f"Found segment: ordinal={seg.get('ordinal')}, role={seg.get('role')}")
#
#         logger.info(f"Retrieved {len(segments)} transcript segments")
#         return segments
#     except Exception as e:
#         logger.error(f"Error fetching transcript segments: {str(e)}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail=f"Error fetching transcript segments: {str(e)}"
#         )
#
#
# def _generate_report(segments: List[str]) -> CandidateReport:
#     """Generate structured report via OpenAI function calling."""
#     try:
#         if not segments:
#             logger.warning("No transcript segments provided for report generation")
#             raise ValueError("No transcript segments provided")
#
#         transcript_text = "\n".join(segments) or "(no candidate speech)"
#         logger.info(f"Generating report from {len(segments)} segments")
#
#         messages = [
#             {"role": "system", "content": SYSTEM_PROMPT},
#             {"role": "user", "content": transcript_text},
#         ]
#
#         try:
#             response = openai.chat.completions.create(
#                 model="gpt-4o-mini",
#                 messages=messages,
#                 tools=[{"type": "function", "function": REPORT_FUNC}],
#                 tool_choice={"type": "function", "function": {"name": REPORT_FUNC["name"]}},
#                 temperature=0.2,
#             )
#
#             tool_call = response.choices[0].message.tool_calls[0]
#             report_dict = json.loads(tool_call.function.arguments)
#
#             logger.info(f"Successfully generated report: {json.dumps(report_dict)}")
#             return CandidateReport(**report_dict)
#         except openai.OpenAIError as e:
#             logger.error(f"OpenAI API error: {str(e)}")
#             raise HTTPException(
#                 status_code=status.HTTP_502_BAD_GATEWAY,
#                 detail=f"Error from OpenAI API: {str(e)}"
#             )
#     except Exception as e:
#         logger.error(f"Error generating report: {str(e)}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail=f"Error generating report: {str(e)}"
#         )
#
#
# def _log_collection_info(db):
#     """Debug helper to log information about the database collections."""
#     try:
#         logger.info("Database collections info:")
#         for collection_name in db.list_collection_names():
#             count = db[collection_name].count_documents({})
#             logger.info(f"Collection '{collection_name}': {count} documents")
#     except Exception as e:
#         logger.error(f"Error logging collection info: {str(e)}")
#
#
# # ───────────────────────────────────────────────────────────────────────────────
# # FastAPI router
# # ───────────────────────────────────────────────────────────────────────────────
# router = APIRouter(prefix="/reports", tags=["Reports"])
#
#
# @router.post("/{ultravox_call_id}", response_model=CandidateReport)
# def create_report(ultravox_call_id: str, db=Depends(get_db)):
#     """
#     Generate & persist a candidate report for the specified Ultravox UUID.
#     Works even if call_id in transcripts is stored as a string.
#     """
#     # Log database collection info for debugging
#     _log_collection_info(db)
#
#     try:
#         logger.info(f"Processing report request for ultravox_call_id: {ultravox_call_id}")
#
#         # Look up the call ID
#         call_oid = _lookup_call_id(ultravox_call_id, db)
#         logger.info(f"Found call_id: {call_oid}")
#
#         # Fetch user segments
#         segments = _fetch_user_segments(call_oid, db)
#         if not segments:
#             logger.warning(f"No transcript segments found for call_id: {call_oid}")
#             raise HTTPException(
#                 status_code=status.HTTP_400_BAD_REQUEST,
#                 detail="No user transcript found for this call"
#             )
#
#         # Generate the report
#         report = _generate_report(segments)
#
#         # Check if a report already exists
#         existing_report = db.call_reports.find_one({"call_id": call_oid})
#
#         if existing_report:
#             logger.info(f"Updating existing report for call_id: {call_oid}")
#             # Update existing report
#             result = db.call_reports.update_one(
#                 {"call_id": call_oid},
#                 {"$set": report.dict(exclude={"generated_at"})}
#             )
#             if result.modified_count == 0:
#                 logger.warning(f"No changes made to existing report for call_id: {call_oid}")
#         else:
#             logger.info(f"Creating new report for call_id: {call_oid}")
#             # Create new report
#             result = db.call_reports.insert_one({
#                 "call_id": call_oid,
#                 "ultravox_call_id": ultravox_call_id,
#                 **report.dict()
#             })
#             logger.info(f"Created new report with ID: {result.inserted_id}")
#
#         return report
#     except HTTPException as e:
#         # Re-raise HTTP exceptions without modification
#         raise
#     except Exception as e:
#         logger.error(f"Unexpected error creating report: {str(e)}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail=f"Unexpected error: {str(e)}"
#         )