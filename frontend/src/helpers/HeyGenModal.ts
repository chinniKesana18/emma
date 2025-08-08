export interface ICEServer {
  urls: string;
  username?: string;
  credential?: string;
}

export interface SDP {
  type: string;
  sdp: string;
}

export interface ICECandidate {
  candidate: string;
  sdpMid: string;
  sdpMLineIndex: number;
  usernameFragment: string;
}

export interface ResponseData {
  ice_servers2: ICEServer[];
  sdp: SDP;
  session_id: string;
}

export interface CreateSessionResponse {
  code: number;
  message: string;
  data: ResponseData;
}

export interface SessionResponse {
  status: string;
}

export interface SendTaskSessionResponse {
  duration_ms: number;
  task_id: string;
}
