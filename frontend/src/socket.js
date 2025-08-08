import { io } from "socket.io-client";

const URL = "wss://chat.nimbleio.ai";

export const socket = io(URL, {
  path: "/socket.io/",
  autoConnect: false,
});
