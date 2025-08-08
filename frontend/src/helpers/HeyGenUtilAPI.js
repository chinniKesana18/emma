const HEYGEN_API_KEY = process.env.REACT_APP_HEYGEN_API_KEY;
const HEY_GEN_URL = "https://api.heygen.com/v2";

const HEADERS = {
  "Content-Type": "application/json",
  "X-Api-Key": HEYGEN_API_KEY,
};

export async function getAvatars() {
  const options = {
    method: "GET",
    headers: HEADERS,
  };

  let res = await fetch(`${HEY_GEN_URL}/avatars`, options);
  let {
    data: { avatars },
  } = await res.json();
  return avatars;
}

export async function getVoices() {
  const options = {
    method: "GET",
    headers: HEADERS,
  };

  let res = await fetch(`${HEY_GEN_URL}/voices`, options);
  let {
    data: { voices },
  } = await res.json();
  return voices;
}
