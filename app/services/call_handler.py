from app.db.client import get_db
from app.core.logger import logger
from app.utils.twilio_helper import initiate_twilio_call
from app.utils.ultravox_helper import get_ultravox_config, create_ultravox_call
from app.services.script_generator import generate_script_text
from bson import ObjectId
import datetime

#from app.utils.ultravox_stream_pool import ultravox_slot, wait_for_ultravox_slot


async def trigger_call(call_doc: dict):
    db = get_db()

    # Step 1: Fetch candidate, job, and project
    candidate = db.candidates.find_one({"_id": ObjectId(call_doc["candidate_id"])})
    job = db.jobs.find_one({"_id": ObjectId(call_doc["job_id"])})
    project = db.projects.find_one({"_id": ObjectId(call_doc["project_id"])})

    if not candidate or not job or not project:
        logger.error("Invalid candidate, job, or project ID")
        return

    # Step 2: Fetch the associated script template from the project
    template_id = project.get("template_id")
    if not template_id:
        logger.error("No template_id found in project")
        return

    template_doc = db.templates.find_one({"_id": ObjectId(template_id)})
    if not template_doc:
        logger.error(f"Template with ID {template_id} not found")
        return

    # Step 3: Render the prompt from template + data
    template_str = template_doc["template"]
    prompt = generate_script_text(candidate, job, template_str)
    logger.info(f"Generated script prompt for {candidate['name']}")
    #await wait_for_ultravox_slot()
    #
    # async with ultravox_slot():
    #     ultravox_config = get_ultravox_config(prompt)
    #     logger.info(f"Creating Ultravox call with payload: {ultravox_config}")



    # Step 4: Create config
    ultravox_config = get_ultravox_config(prompt)
    logger.info(f"Creating Ultravox call with payload: {ultravox_config}")

    response = create_ultravox_call(ultravox_config)
    logger.info(f"Response form Ultravox is: {response}")

    if response is None:
        raise RuntimeError("Ultravox Failed to, see logs for details")

    join_url = response.get('joinUrl')
    ultravox_call_id = response.get('callId')


    logger.info(f"JoinURl is: {join_url}")
    logger.info(f"Call_Handler Ultravox ID:{ultravox_call_id}")

    if not join_url:
        logger.error("Error: Failed to create Ultravox call")
        return

    # Step 6: Initiate Twilio outbound call
    call_sid = initiate_twilio_call(join_url, call_doc["phone_number"])

    # Step 7: Save call log
    db.call_logs.insert_one({
        "_id": call_doc["_id"],
        "candidate_id": call_doc["candidate_id"],
        "job_id": call_doc["job_id"],
        "project_id": call_doc.get("project_id"),
        "created_by": call_doc["created_by"],
        "phone_number": call_doc["phone_number"],
        "call_sid": call_sid,
        "ultravox_call_id": ultravox_call_id,
        "created_at": datetime.datetime.now(datetime.UTC)
    })

    logger.info(f"Call initiated to {candidate['name']} | Twilio SID: {call_sid}")
