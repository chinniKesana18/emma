import React, { useState, useEffect } from "react";
import {
  Box,
  Typography,
  Divider,
  Paper,
  List,
  ListItem,
  ListItemIcon,
  ListItemAvatar,
  ListItemText,
  Avatar,
  Stack,
  IconButton,
  CircularProgress,
  CardHeader,
} from "@mui/material";
import {
  Phone,
  Email,
  Home,
  School,
  WorkHistory,
  Psychology,
  PrecisionManufacturing,
  ContactPage,
  Summarize,
} from "@mui/icons-material";
import { useLoaderData } from "react-router-dom";
import { enqueueSnackbar, SnackbarProvider } from "notistack";

const CHAT_BOT_URL = "https://chat.nimbleio.ai/rag";

const icons = {
  School: <School sx={{ fontSize: 20, color: "white" }} />,
  WorkHistory: <WorkHistory sx={{ fontSize: 20, color: "white" }} />,
  Psychology: <Psychology sx={{ fontSize: 20, color: "white" }} />,
  PrecisionManufacturing: (
    <PrecisionManufacturing sx={{ fontSize: 20, color: "white" }} />
  ),
  ContactPage: <ContactPage sx={{ fontSize: 20, color: "white" }} />,
  Summarize: <Summarize sx={{ fontSize: 20, color: "white" }} />,

  Phone: <Phone sx={{ fontSize: 18 }} />,
  Email: <Email sx={{ fontSize: 18 }} />,
  Home: <Home sx={{ fontSize: 18 }} />,
};

const Section = ({ title, content, icon }) => {
  if (!Array.isArray(content) || content.length === 0) {
    return null;
  }

  return (
    <Box sx={{ mb: 3 }}>
      <Stack direction="row" alignItems="center" gap={1}>
        <IconButton
          sx={{
            borderRadius: 1,
            p: 0.5,
            bgcolor: "grey",
            ":hover": { bgcolor: "grey" },
          }}
        >
          {icon}
        </IconButton>
        <Typography variant="h6" fontWeight="bold" color="text.secondary">
          {title}
        </Typography>
      </Stack>
      {Array.isArray(content) ? (
        <>
          <List disablePadding sx={{ mt: 1.5 }}>
            {content.map((item, i) => (
              <ListItem key={i}>
                <Typography variant="body1">{item}</Typography>
              </ListItem>
            ))}
          </List>
          <Divider sx={{ mt: 3 }} />
        </>
      ) : (
        <Box mt={2} ml={1}>
          <Typography variant="body1">{content}</Typography>
          <Divider sx={{ mt: 3 }} />
        </Box>
      )}
    </Box>
  );
};

const ContactDetails = ({ personal }) => (
  <Stack direction="column" spacing={1.5} sx={{ mt: 2, ml: 2 }}>
    {[
      { icon: icons.Phone, text: personal.contact },
      { icon: icons.Email, text: personal.email },
      { icon: icons.Home, text: personal.address },
    ].map(({ icon, text }, key) => (
      <Box key={key} sx={{ display: "flex", alignItems: "center" }}>
        <Avatar sx={{ bgcolor: "#808080", width: 30, height: 30, mr: 1 }}>
          {icon}
        </Avatar>
        <Typography variant="body1" sx={{ wordBreak: "break-word" }}>
          {text}
        </Typography>
      </Box>
    ))}
  </Stack>
);

const DirectContact = () => {
  const { email } = useLoaderData();

  const [loading, setLoading] = useState({
    mail: false,
    call: false,
  });

  async function sendMail() {
    setLoading((prev) => ({ ...prev, mail: true }));
    let res = await fetch(`${CHAT_BOT_URL}/send_mail?email=${email}`);
    let data = await res.text();
    enqueueSnackbar(data, { variant: "success" });
    setLoading((prev) => ({ ...prev, mail: false }));
  }

  async function initiateCall() {
    setLoading((prev) => ({ ...prev, call: true }));
    let res = await fetch(`${CHAT_BOT_URL}/call_person?email=${email}`);
    let data = await res.json();
    enqueueSnackbar(data["message"], { variant: "success" });
    setLoading((prev) => ({ ...prev, call: false }));
  }

  return (
    <Stack direction="row" spacing={2}>
      <IconButton
        color="primary"
        size="large"
        onClick={() => initiateCall()}
        disabled={loading.call}
      >
        {loading.call ? (
          <CircularProgress size={20} />
        ) : (
          <Phone sx={{ fontSize: 20 }} />
        )}
      </IconButton>
      <IconButton
        color="primary"
        size="large"
        onClick={() => sendMail()}
        disabled={loading.mail}
      >
        {loading.mail ? (
          <CircularProgress size={20} />
        ) : (
          <Email sx={{ fontSize: 20 }} />
        )}
      </IconButton>
    </Stack>
  );
};

const getExperience = (years) => {
  if (Array.isArray(years) && years[0] > 0) {
    return `${years[0]} Year${years[0] > 1 ? "s" : ""} Experience as`;
  }
  return "";
};

function getUserTag({ experience, position }) {
  if (
    !Array.isArray(experience) ||
    !Array.isArray(position) ||
    experience.length === 0 ||
    position.length === 0 ||
    experience[0] === 0
  ) {
    return "";
  }
  const exp = experience[0];
  return `${exp} year${exp > 1 ? "s" : ""} Experience as ${position[0]}`;
}

const Resume = () => {
  const { resumeData } = useLoaderData();

  // const { personal, skills, education, company, position, experience, projects } = resumeData;

  return (
    <SnackbarProvider>
      <Box sx={{ p: 4 }}>
        <Paper
          elevation={4}
          sx={{
            p: 4,
            mb: 4,
            borderRadius: 2,
            bgcolor: "#f9f9f9",
            position: "relative",
          }}
        >
          {/* <Box sx={{ mb: 3, textAlign: "center" }}>
              <Typography variant="h4" fontWeight="bold" color="primary">
                {resumeData.personal.name}
              </Typography>
              <Typography
                variant="h6"
                color="text.secondary"
              >{`${resumeData.experience} as  ${resumeData.position[0]}`}</Typography>
              <Divider sx={{ width: "100%", mt: 10 }} />
              
            </Box> */}

          <CardHeader
            sx={{ mb: 3 }}
            title={
              <Typography variant="h4" fontWeight="bold" color="primary">
                {resumeData.personal.name}
              </Typography>
            }
            subheader={
              <Typography variant="h6" color="text.secondary">
                {getUserTag(resumeData)}
              </Typography>
            }
            action={<DirectContact />}
          />

          <Divider />

          <Section
            title="Summary"
            content={resumeData.personal.summary}
            icon={icons.Summarize}
          />
          <Section
            title="Education"
            content={resumeData.education}
            icon={icons.School}
          />
          <Section
            title="Work Experience"
            content={resumeData.company}
            icon={icons.WorkHistory}
          />
          <Section
            title="Programming Skills"
            content={resumeData.skills}
            icon={icons.Psychology}
          />
          <Section
            title="Projects"
            content={resumeData.projects}
            icon={icons.PrecisionManufacturing}
          />

          <Box sx={{ mb: 3 }}>
            <Stack direction="row" alignItems="center" gap={1}>
              <IconButton
                sx={{
                  borderRadius: 1,
                  p: 0.5,
                  bgcolor: "grey",
                  ":hover": { bgcolor: "grey" },
                }}
              >
                {icons.ContactPage}
              </IconButton>
              <Typography variant="h6" color="text.secondary" fontWeight="bold">
                Contact Details
              </Typography>
            </Stack>
            <ContactDetails personal={resumeData.personal} />
          </Box>
        </Paper>
      </Box>
    </SnackbarProvider>
  );
};

export default Resume;
