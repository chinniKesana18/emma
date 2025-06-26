# app/constants.py

# Project statuses
STATUS_DRAFT = "draft"
STATUS_READY = "ready"
STATUS_IN_PROGRESS = "in-progress"
STATUS_COMPLETED = "completed"

# User roles
ROLE_ADMIN = "Admin"
ROLE_RECRUITER = "Recruiter"
ROLE_VIEWER = "Viewer"

# Template defaults
DEFAULT_TEMPLATE_NAME = "Standard Recruitment Flow"

ALLOWED_OUTCOMES = [
    "Interview Scheduled",
    "Callback Requested",
    "Not Interested",
    "No Result"
]

#Candidate status
STATUS_SHORTLISTED = "Shortlisted"  ##Recruiter can mark candidate as shortlisted
STATUS_REJECTED ="Rejected"  ##Recruiter can mark candidate as Rejected.
STATUS_PS_PENDING="Pre-Screening Pending"  ##Default: When CSV of candidates will be uploaded in DB
STATUS_PS_COMPLETED="Pre-Screening Completed" ## Emma Successfully Called the candidate
STATUS_PS_NOT_COMPLETED="Pre-Screening Not Completed" ## Somehow candidate missed the call or call not completed.

STATUS_RELEASED="offer_letter_released"



