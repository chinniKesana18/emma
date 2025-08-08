async function initializeHeyGen() {
  //*Creating
  /**
   * @type {import("../../helpers/HeyGenModal").ResponseData}
   */
  let data = await createNewSession();
  let { ice_servers2, session_id, sdp } = data;

  let peerConnection = new RTCPeerConnection({ iceServers: ice_servers2 });

  peerConnection.ontrack = (event) => {
    if (event.track.kind === "audio" || event.track.kind === "video") {
      setMediaStream(event.streams[0]);
    }
  };

  peerConnection.ondatachannel = (event) => {
    let dataChannel = event.channel;
    dataChannel.onmessage = (e) => console.log("Message Received", e.data);
  };

  let remoteDescription = new RTCSessionDescription(sdp);
  await peerConnection.setRemoteDescription(remoteDescription);

  let localDescription = await peerConnection.createAnswer();
  await peerConnection.setLocalDescription(localDescription);

  //*Submit ICe
  peerConnection.onicecandidate = async ({ candidate }) => {
    if (candidate) {
      await submitIce(session_id, candidate.toJSON());
    }
  };

  peerConnection.getStats().then((stats) => {
    stats.forEach((report) => {
      console.log("Stats Report:", report);
      // Check for errors or any unexpected behavior
    });
  });

  peerConnection.onicecandidateerror = (event) => {
    console.error("ICE Candidate Error:", event.errorText);
  };

  peerConnection.oniceconnectionstatechange = (event) => {
    let state = peerConnection.iceConnectionState;
    let variant = getConnectionVariant(state);
    enqueueSnackbar({ message: state, variant });
  };

  await startSession(session_id, localDescription);
  peerConnection.getReceivers().forEach((receiver) => {
    receiver.jitterBufferTarget = 500;
  });

  setHeyGenSessionID(session_id);
}
