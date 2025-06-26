# app/services/exceptions.py

from fastapi import HTTPException, status


class CallNotFoundException(HTTPException):
    """
    Exception raised when a call cannot be found.
    """
    def __init__(self, detail: str):
        super().__init__(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


class TranscriptNotFoundException(HTTPException):
    """
    Exception raised when transcript segments cannot be found.
    """
    def __init__(self, detail: str):
        super().__init__(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


class ReportGenerationException(HTTPException):
    """
    Exception raised when report generation fails.
    """
    def __init__(self, detail: str, status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR):
        super().__init__(status_code=status_code, detail=detail)


class InvalidCallIdException(HTTPException):
    """
    Exception raised when an invalid call ID is provided.
    """
    def __init__(self, detail: str):
        super().__init__(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


class DatabaseOperationException(HTTPException):
    """
    Exception raised when a database operation fails.
    """
    def __init__(self, detail: str):
        super().__init__(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=detail)