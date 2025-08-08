import {
  IconButton,
  styled,
  TextField,
  Toolbar,
} from "@mui/material";
import React, { useEffect, useRef, useState } from "react";
import { enqueueSnackbar } from "notistack";
import { socket } from "../../socket";
import { sendTask } from "../../helpers/HeyGenAPI";
import SpeechRecognition, {
  useSpeechRecognition,
} from "react-speech-recognition";
import "./Chat.css";
import { useLoaderData } from "react-router-dom";
import { BouncingLoader } from "../Animations/Animations";
import SendIcon from "../../assets/icons/SendIcon";
import MicIcon from "../../assets/icons/MicIcon";

const CHAT_BOT_URL = "https://chat.nimbleio.ai/rag";

const ChatFooter = ({
  heyGenSessionID,
  setIsMsgSending,
  isMsgSending,
  peerConnected,
}) => {
  const { roomID } = useLoaderData();
  const username = "Admin";
  const userID = "user123";
  const botStatus = true; // Maintain this

  const {
    transcript,
    listening,
    resetTranscript,
    browserSupportsSpeechRecognition,
    browserSupportsContinuousListening,
    isMicrophoneAvailable,
  } = useSpeechRecognition();

  const [text, setText] = useState("");
  const inputRef = useRef(null);

  const trimmedText = text.trim();

  useEffect(() => {
    if (trimmedText === "") {
      inputRef.current?.focus();
    }
  }, [trimmedText, isMsgSending]);

  async function sendTextMessage(finalText = trimmedText, senderType = "user") {
    
    if (finalText === "") {
      return alert("Please enter text");
    }else{
      setIsMsgSending(true);
      let isBot = senderType === "bot";
      let message = {
        senderID: isBot ? null : userID, //Discuss this
        senderName: isBot ? null : username,
        content: finalText,
        type: "text",
        senderType,
        ...(isBot && { question: trimmedText }),
      };

      socket.emit("chatSupportMessage", { roomID, message });
      setText("");

      if (botStatus && senderType === "user") {
        let botReplay = await getBotReply(text);
        botReplay = botReplay.replace(/^"|"$/g, "");
        botReplay = botReplay.replace(/\\+n/g, " \n ");
        botReplay = botReplay.replace(/`+$/, "");

        botReplay = botReplay.replace(/\*+/g, "");

        if (peerConnected) {
          await sendTask(heyGenSessionID, botReplay);
        }

        sendTextMessage(botReplay, "bot");
        setIsMsgSending(false);
      }
    }
  }

  async function getBotReply(text) {
    let res = await fetch(`${CHAT_BOT_URL}/emma`, {
      headers: {
        "Content-Type": "application/json",
      },
      method: "POST",
      body: JSON.stringify({
        query: text,
        rid: roomID,
      }),
    });
    return await res.text();
  }

  useEffect(() => {
    if (!browserSupportsSpeechRecognition) {
      enqueueSnackbar(
        "Sorry, your browser doesn't support speech recognition."
      );
    }
  }, []);

  useEffect(() => {
    if (transcript !== "") {
      if (browserSupportsContinuousListening) {
        setText(transcript);
      } else {
        setText((prev) => prev + " " + transcript);
      }
    }
  }, [transcript]);

  return (
    <Toolbar
      variant="dense"
      sx={{
        height: "61px",
        width: "100%",
        alignItems: "center",
        justifyContent: "space-between",
        borderTop: 1,
        borderColor: "divider",
      }}
    >
      {isMsgSending ? (
        <BouncingLoader />
      ) : (
        <>
        <StyledMicButton 
          sx={{
            backgroundColor: "rgb(60, 68, 92, 0.1)",
            marginRight: "10px",
          }}
          size="large"
          listening={listening && isMicrophoneAvailable}
          onClick={() => {
            if (listening) {
              SpeechRecognition.stopListening();
              resetTranscript();
            } else {
              SpeechRecognition.startListening({
                continuous: browserSupportsContinuousListening,
                language: "en-IN",
              });
            }
          }}
        >
          <MicIcon />
        </StyledMicButton>
          <TextField
            inputRef={inputRef}
            fullWidth
            size="small"
            variant="standard"
            multiline
            value={text}
            placeholder="Type here"
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                sendTextMessage();
              }
            }}
            sx={{
              margin: "5px 0",
              backgroundColor: "rgb(60, 68, 92, 0.1)",
              borderRadius: "30px",
              "& .MuiInputBase-root": {
                borderRadius: "20px",
                padding: "0 0 0 15px",
                fontSize: "16px",
                color: "#333",
              },
              "& .MuiInputBase-underline": {
                display: "none",
              },
              "& .MuiOutlinedInput-notchedOutline": {
                border: "none",
              },
              "& .MuiInputBase-root:before": {
                display: "none",
              },
              "& .MuiInputBase-root:after": {
                display: "none",
              },
            }}
            slotProps={{
              input: {                
                disableUnderline: true,
                endAdornment: (               
                  <IconButton                       
                    size="large" 
                    onClick={() => sendTextMessage()}
                    disabled={text == ''}
                    className="send-button"
                  >
                    <SendIcon />                     
                  </IconButton>                  
                ),
              },
            }}
          />
        </>
      )}
    </Toolbar>
  );
};

export default ChatFooter;

const StyledMicButton = styled(IconButton)(({ theme, listening }) => ({
  zIndex: 100,
  "&:before": {
    content: '""',
    position: "absolute",
    width: "100%",
    height: "100%",
    borderRadius: "50%",
    backgroundColor: listening ? theme.palette.primary.main : "none",
    zIndex: -1,
    animation: listening ? "listening 1.3s infinite" : "none",
  },
  "@keyframes listening": {
    "0%": { opacity: 0.25 },
    "100%": { transform: "scale(2)", opacity: 0 },
  },
}));
