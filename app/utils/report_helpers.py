# app/utils/report_helpers.py

from typing import Union, List, Dict, Any
from bson import ObjectId
from datetime import datetime, timezone

from app.core.logger import logger


def ensure_object_id(id_value: Union[str, ObjectId]) -> ObjectId:
    """
    Convert a string to ObjectId if needed.

    Args:
        id_value: String or ObjectId to convert

    Returns:
        ObjectId: Valid ObjectId object

    Raises:
        ValueError: If the id_value is not a valid ObjectId format
    """
    if isinstance(id_value, ObjectId):
        return id_value
    elif isinstance(id_value, str) and ObjectId.is_valid(id_value):
        return ObjectId(id_value)
    else:
        raise ValueError(f"Invalid ObjectId format: {id_value}")


def validate_ultravox_call_id(ultravox_call_id: str) -> bool:
    """
    Validate if ultravox_call_id follows the expected format.

    Args:
        ultravox_call_id: The Ultravox call identifier

    Returns:
        bool: True if valid, False otherwise
    """
    # Add specific validation logic based on Ultravox ID format
    if not ultravox_call_id:
        return False

    # Ultravox IDs are typically UUIDs, so check for UUID format
    import re
    uuid_pattern = re.compile(
        r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
        re.IGNORECASE
    )
    return bool(uuid_pattern.match(ultravox_call_id))


def format_transcript_for_llm(segments: List[Dict[str, Any]]) -> str:
    """
    Format transcript segments for LLM processing.

    Args:
        segments: List of transcript segments

    Returns:
        str: Formatted transcript text
    """
    if not segments:
        return "(no transcript available)"

    formatted_lines = []

    for segment in segments:
        role = segment.get('role', 'unknown')
        text = segment.get('text', '')
        ordinal = segment.get('ordinal', 0)

        # Format: [Role] (ordinal): text
        formatted_lines.append(f"[{role.upper()}] ({ordinal}): {text}")

    return "\n".join(formatted_lines)


def calculate_report_metadata(segments: List[Dict[str, Any]], generation_time_ms: int) -> Dict[str, Any]:
    """
    Calculate metadata for the generated report.

    Args:
        segments: List of transcript segments used
        generation_time_ms: Time taken to generate report in milliseconds

    Returns:
        Dict[str, Any]: Metadata dictionary
    """
    user_segments = [s for s in segments if s.get('role') in ['user', 'candidate']]
    agent_segments = [s for s in segments if s.get('role') == 'agent']

    total_words = sum(len(s.get('text', '').split()) for s in segments)
    user_words = sum(len(s.get('text', '').split()) for s in user_segments)

    return {
        'transcript_segments_count': len(segments),
        'user_segments_count': len(user_segments),
        'agent_segments_count': len(agent_segments),
        'total_words': total_words,
        'user_words': user_words,
        'generation_time_ms': generation_time_ms,
        'model_used': 'gpt-4o-mini',
        'processed_at': datetime.now(timezone.utc).isoformat()
    }


def log_collection_stats(db) -> None:
    """
    Log statistics about database collections for debugging purposes.

    Args:
        db: Database connection object
    """
    try:
        logger.info("Database collection statistics:")
        collections = [
            'call_logs',
            'call_transcripts',
            'call_reports',
            'candidates',
            'jobs',
            'projects'
        ]

        for collection_name in collections:
            try:
                count = db[collection_name].count_documents({})
                logger.info(f"  - {collection_name}: {count} documents")
            except Exception as e:
                logger.warning(f"  - {collection_name}: Error getting count - {e}")

    except Exception as e:
        logger.error(f"Error retrieving collection statistics: {str(e)}")


def safe_get_nested_value(data: Dict[str, Any], key_path: str, default=None):
    """
    Safely get a nested value from a dictionary using dot notation.

    Args:
        data: Dictionary to search in
        key_path: Path to the value (e.g., 'level1.level2.level3')
        default: Default value if key not found

    Returns:
        Any: Value if found, else default
    """
    keys = key_path.split('.')
    current = data

    try:
        for key in keys:
            current = current[key]
        return current
    except (KeyError, TypeError):
        return default


def sanitize_text_for_processing(text: str) -> str:
    """
    Sanitize text for LLM processing by removing unwanted characters.

    Args:
        text: Raw text to sanitize

    Returns:
        str: Sanitized text
    """
    if not text:
        return ""

    # Remove excessive whitespace
    text = ' '.join(text.split())

    # Remove non-printable characters except newlines
    text = ''.join(char for char in text if char.isprintable() or char == '\n')

    # Limit text length to prevent token limit issues
    max_length = 8000  # Adjust based on your needs
    if len(text) > max_length:
        text = text[:max_length] + "... [truncated]"

    return text