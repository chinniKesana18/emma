from enum import IntEnum

class CallOutcomeEnum(IntEnum):
    interview_scheduled = 0
    call_rescheduled = 1
    candidate_not_interested = 2
    no_result = 3

CALL_OUTCOME_LABELS = {
    CallOutcomeEnum.interview_scheduled: "Interview Scheduled",
    CallOutcomeEnum.call_rescheduled: "Call Rescheduled",
    CallOutcomeEnum.candidate_not_interested: "Candidate Not Interested",
    CallOutcomeEnum.no_result: "No Result"
}

def get_call_outcome(code: CallOutcomeEnum):
    """
    Utility to get standardized call outcome payload
    """
    return {
        "code": code,
        "label": CALL_OUTCOME_LABELS[code]
    }
