import React, { useState } from "react";
import { Stack } from "@mui/material";
import ChatHeader from "../../components/ChatComponents/ChatHeader";
import ChatBody from "../../components/ChatComponents/ChatBody";
import ChatFooter from "../../components/ChatComponents/ChatFooter";
import { Mic } from "@mui/icons-material";

const Chat = ({ heyGenSessionID, setOpenChat, peerConnected }) => {
  const [isMsgSending, setIsMsgSending] = useState(false);
  return (
    <Stack height={"100%"}>
      <ChatHeader setOpenChat={setOpenChat} />
      <ChatBody setIsMsgSending={setIsMsgSending} />
      <ChatFooter
        heyGenSessionID={heyGenSessionID}
        setIsMsgSending={setIsMsgSending}
        isMsgSending={isMsgSending}
        peerConnected={peerConnected}
      />
    </Stack>
  );
};

export default Chat;
