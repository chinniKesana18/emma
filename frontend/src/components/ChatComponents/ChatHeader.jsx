import { Avatar, Toolbar, Typography } from "@mui/material";
import React from "react";
import Img from '../../assets/images/avatar.png';

const ChatHeader = ({ setOpenChat }) => {
  const username = "Emma";
  return (
    <Toolbar
      disableGutters
      sx={{
        gap: 2,
        alignItems: "center",
        borderBottom: 1,
        borderColor: "divider",
        pl: 2,
        pr: 2,
      }}
    >
      <Avatar 
      alt="Emma"
      src={Img}
      sx={{ width: 32, height: 32 }}>
      </Avatar>
      <Typography sx={{ fontWeight: 'bold' }} flexGrow={1}>{username}</Typography>
    </Toolbar>
  );
};

export default ChatHeader;
