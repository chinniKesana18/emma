import {
  CreateSessionResponse,
  SessionResponse,
  SendTaskSessionResponse,
  SDP,
  ICECandidate,
} from "./HeyGenModal.ts";

const HEYGEN_API_KEY = process.env.REACT_APP_HEYGEN_API_KEY;
const HEY_GEN_URL = "https://api.heygen.com/v1";

const HEADERS = {
  "Content-Type": "application/json",
  "X-Api-Key": HEYGEN_API_KEY,
};

export async function createNewSession(
  quality = "high",
  avatar_name = "ef08039a41354ed5a20565db899373f3",
  voice_id = "26b2064088674c80b1e5fc5ab1a068eb"
) {
  let response = await fetch(`${HEY_GEN_URL}/streaming.new`, {
    method: "POST",
    headers: HEADERS,
    body: JSON.stringify({
      quality,
      avatar_name,
      voice: { voice_id },
    }),
  });

  let response_data = await response.json();

  if (response.ok) {
    /**
     * @type {CreateSessionResponse}
     */
    let { data, message, code } = response_data;
    console.log(code);
    return data;
  }

  throw new Error(`Error with heyGen, ${response_data.message}`);
}

/**
 * @param {string} session_id
 * @param {SDP} sdp
 */
export async function startSession(session_id, sdp) {
  let response = await fetch(`${HEY_GEN_URL}/streaming.start`, {
    method: "POST",
    headers: HEADERS,
    body: JSON.stringify({ session_id, sdp }),
  });

  let response_data = await response.json();

  if (response.ok) {
    /**
     * @type {SessionResponse}
     */
    let { status } = response_data;
    return status;
  }

  throw new Error(`Error with heyGen, ${response_data.message}`);
}

export async function closeSession(session_id) {
  let response = await fetch(`${HEY_GEN_URL}/streaming.stop`, {
    method: "POST",
    headers: HEADERS,
    body: JSON.stringify({ session_id }),
  });

  let response_data = await response.json();

  if (response.ok) {
    /**
     * @type {SessionResponse}
     */
    let { status } = response_data;
    return status;
  }
  throw new Error(`Error with heyGen, ${response_data.message}`);
}

/**
 * @param {string} session_id
 * @param {ICECandidate} candidate
 */
export async function submitIce(session_id, candidate) {
  let response = await fetch(`${HEY_GEN_URL}/streaming.ice`, {
    method: "POST",
    headers: HEADERS,
    body: JSON.stringify({ session_id, candidate }),
  });
  let response_data = await response.json();
  if (response.ok) {
    /**
     * @type {SessionResponse}
     */
    let { status } = response_data;
    return status;
  }
  throw new Error(`Error with heyGen, ${response_data.message}`);
}

export async function sendTask(session_id, text) {
  let response = await fetch(`${HEY_GEN_URL}/streaming.task`, {
    method: "POST",
    headers: HEADERS,
    body: JSON.stringify({ session_id, text }),
  });
  let response_data = await response.json();
  if (response.ok) {
    /**
     * @type {SendTaskSessionResponse}
     */
    let { duration_ms, task_id } = response_data;
    return task_id;
  }
  throw new Error(`Error with heyGen, ${response_data.message}`);
}
