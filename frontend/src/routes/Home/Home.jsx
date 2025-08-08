import React, { useEffect, useState } from "react";
import { socket } from "../../socket";
import {
  Box,
  CircularProgress,
  Dialog,
  DialogContent,
  Fab,
  FormControlLabel,
  IconButton,
  Stack,
  Switch,
  Tooltip,
} from "@mui/material";
import DialogTitle from '@mui/material/DialogTitle';
import VideoComponent from "../../components/VideoComponent";
import Chat from "../Chat/Chat";
import {
  closeSession,
  createNewSession,
  startSession,
  submitIce,
} from "../../helpers/HeyGenAPI";
import ChatIcon from "@mui/icons-material/Chat";
import { SnackbarProvider, enqueueSnackbar } from "notistack";
import { FileUpload, Refresh } from "@mui/icons-material";
import { useLoaderData } from "react-router-dom";
import CloseIcon from '@mui/icons-material/Close';
import DiconnectedIcon from '../../assets/images/disconnected.svg';
import ConnectedIcon from '../../assets/images/connected.svg';

const RESUME_UPLOAD_URL = "https://chat.nimbleio.ai/resume_parser";

const Home = () => {
  const { roomID } = useLoaderData();

  const [heyGenSessionID, setHeyGenSessionID] = useState(null);
  const [openChat, setOpenChat] = useState(false);
  const [loading, setLoading] = useState(false);
  const [isUploading, setIsUploading] = useState(false);

  /**
   * @type {[MediaStream, React.Dispatch<MediaStream>]}
   */
  const [mediaStream, setMediaStream] = useState(null);

  /**
   *  @type {[RTCIceConnectionState, React.Dispatch<RTCIceConnectionState>]}
   */
  const [peerConnectionStatus, setPeerConnectionStatus] = useState(null);

  /**
   *  @type {[RTCPeerConnection, React.Dispatch<RTCPeerConnection>]}
   */
  const [peerConnection, setPeerConnection] = useState(null);

  const peerConnected = peerConnectionStatus === "connected";

  useEffect(() => {
    socket.connect();
    socket.emit("joinRoom", roomID);
    return () => {
      socket.disconnect();
    };
  }, []);

  //Todo: Instead of HeyGen API call move to SDK based After Demo or POC done

  async function initializeHeyGen() {
    setLoading(true);
    //*Creating
    /**
     * @type {import("../../helpers/HeyGenModal").ResponseData}
     */
    let data = await createNewSession();
    let { ice_servers2, session_id, sdp } = data;

    //Establishing Connection
    let peerConnection = new RTCPeerConnection({ iceServers: ice_servers2 });

    //Getting Video or audio
    peerConnection.ontrack = (event) => {
      if (event.track.kind === "audio" || event.track.kind === "video") {
        setMediaStream(event.streams[0]);
      }
    };

    // Remote connection
    let remoteDescription = new RTCSessionDescription(sdp);
    await peerConnection.setRemoteDescription(remoteDescription);

    //Local connection
    let localDescription = await peerConnection.createAnswer();
    await peerConnection.setLocalDescription(localDescription);

    //*Submit ICe
    peerConnection.onicecandidate = async ({ candidate }) => {
      if (candidate) {
        await submitIce(session_id, candidate.toJSON());
      }
    };

    peerConnection.oniceconnectionstatechange = async (event) => {
      let state = peerConnection.iceConnectionState;
      let variant = getConnectionVariant(state);
      enqueueSnackbar({ message: state, variant });
      setPeerConnectionStatus(state);
      if (state === "disconnected") {
        disconnectRTCPeer();
      }
    };

    //*Start
    await startSession(session_id, localDescription);
    peerConnection.getReceivers().forEach((receiver) => {
      receiver.jitterBufferTarget = 500;
    });
    setHeyGenSessionID(session_id);
    setPeerConnection(peerConnection);
    setLoading(false);
  }

  async function disconnectHeyGen() {
    setLoading(true);
    await closeSession(heyGenSessionID);
  }

  function disconnectRTCPeer() {
    setPeerConnection(null);
    setMediaStream(null);
    setHeyGenSessionID(null);
    setLoading(false);
  }

  function uploadEvent() {
    let input = document.createElement("input");
    input.type = "file";
    input.accept = ".pdf, .jpg, .jpeg, .png, .docx";
    input.multiple = false;
    input.onchange = (_) => {
      // you can use this method to get file and perform respective operations
      let files = Array.from(input.files);
      uploadFile(files[0]);
    };
    input.click();
  }

  /**
   *
   * @param {File} file
   */
  async function uploadFile(file) {
    setIsUploading(true);

    const formData = new FormData();
    formData.append("file", file);

    const response = await fetch(`${RESUME_UPLOAD_URL}/process_document/`, {
      method: "POST",
      body: formData,
    });

    if (response.status === 200) {
      enqueueSnackbar("Upload successful", { variant: "success" });
    } else {
      enqueueSnackbar(response.statusText, { variant: "error" });
    }
    setIsUploading(false);
  }

  return (
    <SnackbarProvider>
      <Box height={"100%"} position={"relative"}>
        <Stack gap={2} position={"absolute"} bottom={40} right={40}>
          <Tooltip arrow placement="top" title="Upload Resume">
            <Fab color="secondary" onClick={uploadEvent}>
              {isUploading ? (
                <CircularProgress size={20} color="inherit" />
              ) : (
                <FileUpload />
              )}
            </Fab>
          </Tooltip>
          <Fab color="primary" onClick={() => setOpenChat(true)}>
            <ChatIcon />
          </Fab>
        </Stack>
      </Box>

      <Dialog open={openChat} fullScreen className="chat-dialog">
        <DialogTitle sx={{ m: 0, p: 2 }} className="chat-header">
          Emma: Your AI Recruitment Assistant!
        </DialogTitle>
        <IconButton
          aria-label="close"
          onClick={() => setOpenChat(false)}
          sx={(theme) => ({
            position: 'absolute',
            right: 8,
            top: 8,
            color: theme.palette.grey[500],
          })}
        >
          <CloseIcon />
        </IconButton>
        <DialogContent className="chat-dialog-content">
          <Stack
            height={"100%"}          
            direction={"row"}
            overflow={"hidden"}            
          >
            <Box sx={{        
                    width: {
                      xs: '100%',
                      sm: '50%',
                      md: '60%',
                      lg: '70%'
                    },
                  }} 
                  position={"relative"}>
              <Box className={loading ? "video-header center" : "video-header" }>

               {loading ? (
                  <CircularProgress size={20} sx={{ color: "white" }} />
                ) : (
                  <Tooltip
                    placement="right"
                    title={peerConnected ? "Click to disconnect" : "Click to connect"} 
                  >
                  <FormControlLabel
                    sx={{ color: "white" }}
                    control={
                      <Switch
                        checked={peerConnected ? true : false}
                        onChange={(e) =>
                          e.target.checked
                            ? initializeHeyGen()
                            : disconnectHeyGen()
                        }
                        color={peerConnected ? "success" : "primary"}
                        sx={{
                          width: 50,
                          height: 24,
                          padding: 0,
                          '& .MuiSwitch-switchBase': {
                            margin: 0,
                            padding: 0,
                            transform: 'translateX(4px) translateY(0px)',
                           
                            '&.Mui-checked': {
                              color: '#fff',                              
                              '& .MuiSwitch-thumb:before': {
                                content: '""',
                                width: '24px',
                                height: '24px',
                                backgroundRepeat: 'no-repeat',
                                backgroundPosition: 'center',
                                backgroundSize: 'cover',
                                backgroundImage:`url(${ConnectedIcon})`,
                              },
                              '& + .MuiSwitch-track': {
                                opacity: 1,                                                          
                              },
                            },
                          },
                          '& .MuiSwitch-thumb': {
                            backgroundColor: 'transparent',
                            width: 50,
                            height: 24,
                            padding: 0,
                            margin: 0,  
                            boxShadow: 'unset',
                            transform: 'translateX(0px) translateY(-3px)',
                            '&::before': {
                              content: "''",
                              position: 'absolute',                             
                              left: '1px',
                              top: '3px',
                              width: '24px',
                              height: '24px',
                              backgroundRepeat: 'no-repeat',
                              backgroundPosition: 'center',
                              backgroundSize: 'cover',
                              backgroundImage:  `url(${DiconnectedIcon})`
                            },
                          },
                          '& .MuiSwitch-track': {
                            opacity: 1,
                            backgroundColor: '#aab4be',
                            borderRadius: 20 / 2,
                            display: 'none'
                          },
                        }}                        
                      />
                    }
                    className={peerConnected ? "swich-connected" : "connection-label"}
                    label={peerConnected ? "Connected" : "Disconnected"}          
                  />
                  </Tooltip>
                )} 
              </Box>

              <VideoComponent mediaStream={mediaStream} />
            </Box>

            <Box sx={{        
                    width: {
                      xs: '100%',
                      sm: '50%',
                      md: '40%',
                      lg: '30%'
                    },
                  }}  className="chat-section">
              <Chat
                heyGenSessionID={heyGenSessionID}
                setOpenChat={setOpenChat}
                peerConnected={peerConnected}
              />
            </Box>
          </Stack>
        </DialogContent>
      </Dialog>
    </SnackbarProvider>
  );
};

export default Home;

function getConnectionVariant(state) {
  let variant;
  switch (state) {
    case "checking":
      variant = "info"; // Informational state
      break;
    case "closed":
      variant = "error"; // Closed connection could indicate an issue
      break;
    case "completed":
      variant = "success"; // Connection was successfully completed
      break;
    case "connected":
      variant = "success"; // Successfully connected
      break;
    case "disconnected":
      variant = "warning"; // Disconnected, might need user intervention
      break;
    case "failed":
      variant = "error"; // Failure state, error condition
      break;
    case "new":
      variant = "info"; // New state, connection just started
      break;
    default:
      variant = "default"; // Default variant if no match
  }
  return variant;
}
