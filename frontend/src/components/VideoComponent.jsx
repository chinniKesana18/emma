import {
  Box,
  IconButton,
  lighten,
  Stack,
  styled,
  Toolbar,
} from "@mui/material";
import React, { useEffect, useRef, useState } from "react";
import {
  PlayArrowOutlined,
  PauseOutlined,
  MicNoneOutlined,
  VolumeMute,
  VolumeUpOutlined,
  VolumeOffOutlined,
} from "@mui/icons-material";
import AutoSizer from "react-virtualized-auto-sizer";

/**
 *
 * @param {object} param
 * @param {MediaStream} param.mediaStream
 * @returns
 */
const VideoComponent = ({ mediaStream }) => {
  /**
   *  @type {React.LegacyRef<HTMLVideoElement>}
   */
  const videoRef = useRef(null);
  const videoElement = videoRef.current;

  /**
   *  @type {React.LegacyRef<HTMLCanvasElement>}
   */
  const canvasRef = useRef(null);
  const canvasElement = canvasRef.current;

  useEffect(() => {
    if (
      videoElement &&
      // canvasElement &&
      mediaStream
    ) {
      videoElement.srcObject = mediaStream;
      videoElement.play().catch((reason) => console.log(reason));

      // This method is used to remove the green screen from a video and render it onto a canvas instead of the video element.
      // However, the current implementation degrades the video quality and avatar, making it worse.
      //!Note: To make this work, the video element must have `display: none` applied.
      // TODO: Improve the process to achieve better performance and quality.

      // const ctx = canvasElement.getContext("2d", { willReadFrequently: true });
      // let animationFrameId;
      // function processFrame() {
      //   let canvasHeight = canvasElement.height;
      //   let canvasWidth = canvasElement.width;

      //   ctx.drawImage(videoElement, 0, 0, canvasWidth, canvasHeight);
      //   ctx.getContextAttributes().willReadFrequently = true;

      //   const imageData = ctx.getImageData(0, 0, canvasWidth, canvasHeight);
      //   const data = imageData.data;

      //   for (let i = 0; i < data.length; i += 4) {
      //     const red = data[i];
      //     const green = data[i + 1];
      //     const blue = data[i + 2];

      //     if (green > 90 && red < 90 && blue < 90) {
      //       data[i + 3] = 0;
      //     }
      //   }
      //   ctx.putImageData(imageData, 0, 0);

      //   animationFrameId = requestAnimationFrame(processFrame);
      // }
      // processFrame();

      return () => {
        if (videoElement) {
          videoElement.pause();
          videoElement.srcObject = null;
        }
        // cancelAnimationFrame(animationFrameId);
      };
    }
  }, [mediaStream]);

  return (
    <Stack
      height={"100%"}
      bgcolor={"#374151"}
      borderRadius={"6px"}
      alignItems={"center"}
      marginRight={"10px"}
    >
      <Stack
        height={"100%"}
        width={"100%"}       
        alignItems={"center"}
        justifyContent={"center"}
      >
        <video
          ref={videoRef}
          style={{
            height: "100%",
            width: "100%",
            // display: "none",
          }}
        />
        {/* <Box height={"100%"} width={"100%"} position={"relative"}>
          <AutoSizer>
            {({ height, width }) => (
              <canvas height={height} width={width} ref={canvasRef} />
            )}
          </AutoSizer>
        </Box> */}
      </Stack>
    </Stack>
  );
};

export default VideoComponent;
