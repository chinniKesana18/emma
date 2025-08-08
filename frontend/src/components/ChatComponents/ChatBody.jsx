import { Chip, Stack, styled,  } from "@mui/material";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { socket } from "../../socket";
import { TypeAnimation } from "react-type-animation";
import { Virtuoso } from "react-virtuoso";
import Linkify from "linkify-react";
import Img from '../../assets/images/avatar.png';
const UserIcon = 'https://avatar.iran.liara.run/public/boy?username=Ash';

const ChatBody = ({ setIsMsgSending }) => {
  const [messages, setMessages] = useState([]);
  const lastMessage = messages?.length ? messages[messages?.length - 1] : null;

  /**
   * @type {React.RefObject<import("react-virtuoso").VirtuosoHandle> | null}
   */
  const virtuosoRef = useRef(null);
  const userID = "user123";

  useEffect(() => {
    socket.on("receiveTextMessage", (message) => {
      if (message["senderType"] === "bot") {
        message["botTyping"] = true;
      }
      setMessages((prevMessages) => [...prevMessages, message]);
    });
  }, []);

  const onFollowOutputHandler = useCallback(
    (atBottom) => {
      if (atBottom && lastMessage?.botTyping) {
        return "auto";
      } else if (atBottom || lastMessage?.senderID === userID) {
        return "auto";
      }
      return false;
    },
    [lastMessage]
  );

  useEffect(() => {
    let frameId;

    const scrollToLastMessage = () => {
      virtuosoRef.current.scrollToIndex({
        index: messages.findIndex((msg) => msg === lastMessage),
        align: "end",
        behavior: "smooth",
      });
      frameId = requestAnimationFrame(scrollToLastMessage);
    };

    if (virtuosoRef.current) {
      if (Boolean(lastMessage?.botTyping)) {
        scrollToLastMessage();
      } else {
        cancelAnimationFrame(frameId);
      }
    }

    return () => {
      cancelAnimationFrame(frameId);
    };
  }, [lastMessage]);

  const itemContent = useCallback((index, message) => {
    const { senderID, content, botTyping } = message;
    const isCurrentUser = senderID === userID;

    const label = botTyping ? (
      <TypeAnimation
        sequence={[
          100,
          content,
          () => {
            setMessages((prev) =>
              prev.map((i) => (i.botTyping ? { ...i, botTyping: false } : i))
            );
            setIsMsgSending(false);
          },
        ]}
        cursor
        repeat={0}
        speed={60}
      />
    ) : (
      <Linkify
        as="p"
        options={{
          nl2br: true,
          formatHref: (value, type, token) => {
            const { t, v, tk } = token;
            if (type === "email") {
              return `http://agent.nimbleio.ai/resume?email=${v}`;
            }
            return value;
          },
          attributes: (href, type) => {
            if (type === "email") {
              return {
                target: "_blank",
              };
            }
          },
        }}
      >
        {content}
      </Linkify>
    );

    return (
      <Stack p={1}>
        {isCurrentUser ? (
          <RightTextBubble label={label} />
        ) : (
          <LeftTextBubble label={label} />
        )}
      </Stack>
    );
  }, []);

  return (
    <Stack flexGrow={1} gap={2} overflow={"auto"}>
      <Virtuoso
        // ref={virtuosoRef}
        className="video-container"
        data={messages}
        followOutput={onFollowOutputHandler}
        initialTopMostItemIndex={messages.length}
        itemContent={itemContent}
      />
    </Stack>
  );
};

export default ChatBody;

/**
 *
 * @param {import("@mui/material").Theme} theme
 * @returns {import('@mui/system').SxProps & Record<string, any>}
 */
const commonBubbleStyles = (theme) => ({
  height: "auto",
  paddingTop: theme.spacing(1),
  paddingBottom: theme.spacing(1),
  width: "fit-content",
  maxWidth: "90%",
  "& .MuiChip-label": {
    display: "block",
    whiteSpace: "normal",
  },
  borderRadius: "12px",
  fontSize: "14px",
});

const RightTextBubble = styled(Chip)(({ theme }) => ({
  ...commonBubbleStyles(theme),
  alignSelf: "flex-end",
  backgroundColor: "#3C445C",
  color: "#fff",
  borderBottomRightRadius: 0,
  position: 'relative', 
  marginRight: '30px',
  marginLeft: '100px',
  '&::after': {
    content: '""',
    position: 'absolute',
    right: '-30px',
    bottom: '-12px',
    transform: 'translateY(-50%)',
    width: '24px',
    height: '24px',
    borderRadius: '12px',
    backgroundImage: `url(${UserIcon})`,
    backgroundSize: 'cover',
    backgroundPosition: 'center',
  },
})); 

const LeftTextBubble = styled(Chip)(({ theme }) => ({
  ...commonBubbleStyles(theme),
  borderBottomLeftRadius: 0,
  backgroundColor: "#f3f4f6",
  color: "#1f2937",
  position: 'relative', 
  marginLeft: '30px',
  marginRight: '100px',
  '&::after': {
    content: '""',
    position: 'absolute',
    left: '-30px',
    bottom: '-12px',
    transform: 'translateY(-50%)',
    width: '24px',
    height: '24px',
    borderRadius: '12px',
    backgroundImage: `url(${Img})`,
    backgroundSize: 'cover',
    backgroundPosition: 'center',
  },
}));
