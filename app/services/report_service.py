# app/services/report_service.py

import json
import time
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone

import openai
from bson import ObjectId

from app.core.logger import logger
from app.db.client import get_db
from app.models.report_model import CandidateReport, TranscriptSegment
from app.utils.report_helpers import (
    ensure_object_id,
    validate_ultravox_call_id,
    format_transcript_for_llm,
    calculate_report_metadata,
    sanitize_text_for_processing
)
from app.services.exceptions import (
    CallNotFoundException,
    TranscriptNotFoundException,
    ReportGenerationException
)


class ReportService:
    """
    Service class for handling report generation and management.
    """

    # OpenAI Configuration
    OPENAI_MODEL = "gpt-4o-mini"
    MAX_TOKENS = 1000
    TEMPERATURE = 0.2

    # System prompt for LLM
    SYSTEM_PROMPT = (
        "You are an expert recruitment assistant. "
        "Given the transcript of a prescreening phone call, extract a JSON report "
        "with the keys defined in the schema you will receive. If information is "
        "missing, output null or an empty string. Use short phrases for values, "
        "not full sentences. You must follow the JSON schema exactly."
    )

    # Function schema for OpenAI
    REPORT_FUNCTION_SCHEMA = {
        "name": "generate_candidate_report",
        "description": "Creates a structured prescreening report from the transcript.",
        "parameters": {
            "type": "object",
            "properties": {
                "interest_level": {
                    "type": "string",
                    "enum": ["Interested", "Not Interested", "Partially Interested", "Need More Info"]
                },
                "education_background": {"type": ["string", "null"]},
                "professional_experience": {
                    "type": "string",
                    "enum": ["Fresher", "Experienced"]
                },
                "years_experience": {"type": ["number", "null"]},
                "current_ctc_lpa": {"type": ["number", "null"]},
                "expected_ctc_lpa": {"type": ["number", "null"]},
                "shift_willingness": {"type": ["string", "null"]},
                "work_preference": {"type": ["string", "null"]},
                "avg_communication_score": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 5
                },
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

    def __init__(self, db_connection=None):
        """Initialize the report service with database connection."""
        self.db = db_connection or get_db()

    def lookup_call_by_ultravox_id(self, ultravox_call_id: str) -> ObjectId:
        """
        Find the ObjectId of a call document given its Ultravox call ID.

        Attempts multiple lookup strategies:
        1. Direct lookup in call_logs collection
        2. Lookup via call_transcripts collection
        3. Direct match in call_transcripts by ultravox_call_id

        Args:
            ultravox_call_id: The Ultravox call identifier

        Returns:
            ObjectId: The call document's ObjectId

        Raises:
            CallNotFoundException: If no matching call is found
        """
        if not validate_ultravox_call_id(ultravox_call_id):
            logger.warning(f"Invalid ultravox_call_id format: {ultravox_call_id}")

        logger.info(f"Looking up call_id for ultravox_call_id: {ultravox_call_id}")

        try:
            # Strategy 1: Direct lookup in call_logs
            call = self.db.call_logs.find_one(
                {"ultravox_call_id": ultravox_call_id},
                {"_id": 1}
            )

            if call:
                logger.info(f"Found call_id in call_logs: {call['_id']}")
                return call["_id"]

            # Strategy 2: Lookup via call_transcripts collection
            logger.info("Call not found in call_logs, checking call_transcripts")
            transcript_doc = self.db.call_transcripts.find_one(
                {"ultravox_call_id": ultravox_call_id},
                {"call_id": 1}
            )

            if transcript_doc and "call_id" in transcript_doc:
                call_id = ensure_object_id(transcript_doc["call_id"])
                logger.info(f"Found call_id in call_transcripts: {call_id}")
                return call_id

            # Strategy 3: Direct match in call_transcripts
            transcript_direct = self.db.call_transcripts.find_one(
                {"ultravox_call_id": ultravox_call_id},
                {"_id": 1}
            )

            if transcript_direct:
                logger.info(f"Found transcript directly with ultravox_call_id")
                return transcript_direct["_id"]

            # No match found
            logger.error(f"No call found for ultravox_call_id: {ultravox_call_id}")
            raise CallNotFoundException(f"Call not found for ultravox_call_id: {ultravox_call_id}")

        except CallNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Unexpected error during call lookup: {str(e)}")
            raise CallNotFoundException(f"Error looking up call: {str(e)}")

    def fetch_transcript_segments(self, call_oid: ObjectId) -> List[Dict[str, Any]]:
        """
        Retrieve user/candidate transcript segments for a given call.

        Returns segments sorted by ordinal number. Handles both ObjectId and
        string call_id formats for backward compatibility.

        Args:
            call_oid: The call's ObjectId

        Returns:
            List[Dict]: List of transcript segments with text, ordinal, and role

        Raises:
            TranscriptNotFoundException: If no segments are found
        """
        logger.info(f"Fetching transcript segments for call_id: {call_oid}")

        try:
            # Use aggregation pipeline for better performance
            pipeline = [
                {
                    "$match": {
                        "$or": [
                            {"call_id": call_oid},
                            {"call_id": str(call_oid)}
                        ],
                        "role": {"$in": ["user", "candidate"]}
                    }
                },
                {
                    "$sort": {"ordinal": 1}
                },
                {
                    "$project": {
                        "text": 1,
                        "ordinal": 1,
                        "role": 1,
                        "_id": 0
                    }
                }
            ]

            segments = list(self.db.call_transcripts.aggregate(pipeline))

            logger.info(f"Retrieved {len(segments)} transcript segments")

            if not segments:
                raise TranscriptNotFoundException(f"No transcript segments found for call_id: {call_oid}")

            return segments

        except TranscriptNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error fetching transcript segments: {str(e)}")
            raise TranscriptNotFoundException(f"Error retrieving transcript: {str(e)}")

    def generate_report_from_transcript(self, segments: List[Dict[str, Any]]) -> tuple[CandidateReport, int]:
        """
        Generate a structured candidate report using OpenAI function calling.

        Args:
            segments: List of transcript segments with text, ordinal, and role

        Returns:
            tuple: (CandidateReport object, generation time in ms)

        Raises:
            ReportGenerationException: If report generation fails
        """
        if not segments:
            logger.warning("No transcript segments provided for report generation")
            raise ReportGenerationException("No transcript segments provided", 400)

        try:
            start_time = time.time()

            # Format transcript for LLM
            transcript_text = format_transcript_for_llm(segments)
            transcript_text = sanitize_text_for_processing(transcript_text)

            logger.info(f"Generating report from {len(segments)} segments")
            logger.debug(f"Transcript length: {len(transcript_text)} characters")

            messages = [
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {"role": "user", "content": transcript_text},
            ]

            response = openai.chat.completions.create(
                model=self.OPENAI_MODEL,
                messages=messages,
                tools=[{"type": "function", "function": self.REPORT_FUNCTION_SCHEMA}],
                tool_choice={"type": "function", "function": {"name": self.REPORT_FUNCTION_SCHEMA["name"]}},
                temperature=self.TEMPERATURE,
                max_tokens=self.MAX_TOKENS
            )

            # Extract the function call response
            if not response.choices or not response.choices[0].message.tool_calls:
                raise ReportGenerationException("OpenAI did not return a function call response")

            tool_call = response.choices[0].message.tool_calls[0]
            report_dict = json.loads(tool_call.function.arguments)

            generation_time_ms = int((time.time() - start_time) * 1000)

            logger.info(f"Successfully generated report in {generation_time_ms}ms")
            logger.debug(f"Report data: {json.dumps(report_dict, indent=2)}")

            return CandidateReport(**report_dict), generation_time_ms

        except openai.OpenAIError as e:
            logger.error(f"OpenAI API error: {str(e)}")
            raise ReportGenerationException(f"OpenAI API error: {str(e)}", 502)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse OpenAI response: {str(e)}")
            raise ReportGenerationException(f"Invalid JSON response from OpenAI: {str(e)}")
        except ValueError as e:
            logger.error(f"Invalid report data: {str(e)}")
            raise ReportGenerationException(f"Invalid report data: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error generating report: {str(e)}")
            raise ReportGenerationException(f"Report generation failed: {str(e)}")

    def save_or_update_report(self, call_oid: ObjectId, ultravox_call_id: str,
                              report: CandidateReport, metadata: Dict[str, Any]) -> None:
        """
        Save a new report or update an existing one in the database.

        Args:
            call_oid: The call's ObjectId
            ultravox_call_id: The Ultravox call identifier
            report: The generated CandidateReport object
            metadata: Additional metadata about the report

        Raises:
            ReportGenerationException: If database operation fails
        """
        try:
            existing_report = self.db.call_reports.find_one({"call_id": call_oid})

            report_data = {
                **report.dict(exclude={"generated_at"}),
                "metadata": metadata
            }

            if existing_report:
                logger.info(f"Updating existing report for call_id: {call_oid}")
                result = self.db.call_reports.update_one(
                    {"call_id": call_oid},
                    {
                        "$set": {
                            **report_data,
                            "updated_at": datetime.now(timezone.utc)
                        }
                    }
                )

                if result.modified_count == 0:
                    logger.warning(f"No changes made to existing report for call_id: {call_oid}")
                else:
                    logger.info(f"Successfully updated report for call_id: {call_oid}")
            else:
                logger.info(f"Creating new report for call_id: {call_oid}")
                full_report_data = {
                    "call_id": call_oid,
                    "ultravox_call_id": ultravox_call_id,
                    **report_data,
                    "created_at": datetime.now(timezone.utc)
                }

                result = self.db.call_reports.insert_one(full_report_data)
                logger.info(f"Created new report with ID: {result.inserted_id}")

        except Exception as e:
            logger.error(f"Error saving report: {str(e)}")
            raise ReportGenerationException(f"Failed to save report: {str(e)}")

    def get_existing_report(self, call_oid: ObjectId) -> Optional[Dict[str, Any]]:
        """
        Retrieve an existing report from the database.

        Args:
            call_oid: The call's ObjectId

        Returns:
            Optional[Dict]: Report document if found, None otherwise
        """
        try:
            report = self.db.call_reports.find_one({"call_id": call_oid})
            if report:
                logger.info(f"Found existing report for call_id: {call_oid}")
            return report
        except Exception as e:
            logger.error(f"Error retrieving existing report: {str(e)}")
            return None

    def generate_report(self, ultravox_call_id: str, force_regenerate: bool = False) -> tuple[
        CandidateReport, Dict[str, Any]]:
        """
        Main method to generate a report for a call.

        Args:
            ultravox_call_id: The Ultravox call identifier
            force_regenerate: Whether to regenerate if report already exists

        Returns:
            tuple: (CandidateReport, metadata dict)

        Raises:
            Various exceptions based on failure type
        """
        # Step 1: Look up the call ID
        call_oid = self.lookup_call_by_ultravox_id(ultravox_call_id)
        logger.info(f"Found call_id: {call_oid}")

        # Step 2: Check if report already exists
        if not force_regenerate:
            existing_report = self.get_existing_report(call_oid)
            if existing_report:
                logger.info(f"Using existing report for call_id: {call_oid}")
                report_dict = {k: v for k, v in existing_report.items()
                               if k not in ["_id", "call_id", "ultravox_call_id", "created_at", "updated_at"]}
                metadata = report_dict.pop("metadata", {})
                return CandidateReport(**report_dict), metadata

        # Step 3: Fetch transcript segments
        segments = self.fetch_transcript_segments(call_oid)
        logger.info(f"Retrieved {len(segments)} transcript segments")

        # Step 4: Generate the report
        report, generation_time_ms = self.generate_report_from_transcript(segments)
        logger.info("Report generated successfully")

        # Step 5: Calculate metadata
        metadata = calculate_report_metadata(segments, generation_time_ms)

        # Step 6: Save the report
        self.save_or_update_report(call_oid, ultravox_call_id, report, metadata)
        logger.info("Report saved to database")

        return report, metadata