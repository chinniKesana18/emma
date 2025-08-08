import * as React from "react";
import { styled, useTheme } from "@mui/material/styles";
import {
  Box,
  Drawer,
  CssBaseline,
  AppBar as MuiAppBar,
  Toolbar,
  List,
  Typography,
  Divider,
  IconButton,
  ListItem,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Stack,
  TextField,
  Button,
  FormControl,
  FormControlLabel,
  CircularProgress,
  Backdrop,
  Dialog,
  DialogContent,
} from "@mui/material";
import {
  Menu as MenuIcon,
  ChevronLeft as ChevronLeftIcon,
  ChevronRight as ChevronRightIcon,
  MoveToInbox as InboxIcon,
  Mail as MailIcon,
  GifBoxRounded,
} from "@mui/icons-material";
import { ThemeProvider, createTheme } from "@mui/material/styles";
import { useLoaderData } from "react-router-dom";

const drawerWidth = 240;

const Main = styled("main", { shouldForwardProp: (prop) => prop !== "open" })(
  ({ theme }) => ({
    flexGrow: 1,
    padding: theme.spacing(3),
    transition: theme.transitions.create("margin", {
      easing: theme.transitions.easing.sharp,
      duration: theme.transitions.duration.leavingScreen,
    }),
    marginLeft: `-${drawerWidth}px`,
    variants: [
      {
        props: ({ open }) => open,
        style: {
          transition: theme.transitions.create("margin", {
            easing: theme.transitions.easing.easeOut,
            duration: theme.transitions.duration.enteringScreen,
          }),
          marginLeft: 0,
        },
      },
    ],
  })
);

const AppBar = styled(MuiAppBar, {
  shouldForwardProp: (prop) => prop !== "open",
})(({ theme }) => ({
  transition: theme.transitions.create(["margin", "width"], {
    easing: theme.transitions.easing.sharp,
    duration: theme.transitions.duration.leavingScreen,
  }),
  variants: [
    {
      props: ({ open }) => open,
      style: {
        width: `calc(100% - ${drawerWidth}px)`,
        marginLeft: `${drawerWidth}px`,
        transition: theme.transitions.create(["margin", "width"], {
          easing: theme.transitions.easing.easeOut,
          duration: theme.transitions.duration.enteringScreen,
        }),
      },
    },
  ],
}));

const DrawerHeader = styled("div")(({ theme }) => ({
  display: "flex",
  alignItems: "center",
  padding: theme.spacing(0, 1),
  // necessary for content to be below app bar
  ...theme.mixins.toolbar,
  justifyContent: "flex-end",
}));

const INTERVIEW_URL = "https://agent.nimbleio.ai/interview_api";

export default function Interview() {
  const theme = useTheme();

  const {
    interviewID,
    session_id,
    email,
    prev_questions = [],
  } = useLoaderData();

  const questionsLimit = 10;

  const initialQuestionIndex =
    prev_questions.length > 0 ? prev_questions.length - 1 : 0;

  const [open, setOpen] = React.useState(false);

  const [loading, setLoading] = React.useState(false);
  const [questions, setQuestions] = React.useState(prev_questions);
  const [currentQuestionIndex, setCurrenQuestionIndex] =
    React.useState(initialQuestionIndex);
  const [reportData, setReportData] = React.useState(null);

  const [answer, setAnswer] = React.useState("");

  const currentQuestion = questions[currentQuestionIndex];
  const lastQuestionIndex = questionsLimit - 1;

  React.useEffect(() => {
    if (!currentQuestion) {
      getQuestion();
    }
  }, []);

  async function getQuestion() {
    let res = await fetch(`${INTERVIEW_URL}/generate_question?email=${email}`);
    let question = await res.json();
    setQuestions((prev) => [...prev, question]);
  }

  async function nextQuestion() {
    setLoading(true);
    await submitAnswer();
    await getQuestion();
    setCurrenQuestionIndex((prev) => prev + 1);
    setAnswer("");
    setLoading(false);
  }

  async function submitAnswer() {
    let res = await fetch(
      `${INTERVIEW_URL}/submit_answer?session_id=${session_id}`,
      {
        method: "POST",
        headers: {
          "Content-type": "application/json",
        },
        body: JSON.stringify({ answer, ...currentQuestion }),
      }
    );
  }

  async function finalSubmit() {
    setLoading(true);
    await submitAnswer();
    let res = await fetch(
      `${INTERVIEW_URL}/final_submit?session_id=${session_id}`
    );
    let data = await res.json();
    setReportData(data);
    setLoading(false);
  }

  return (
    <ThemeProvider theme={darkTheme}>
      <Box sx={{ display: "flex" }}>
        <CssBaseline />
        <AppBar
          position="fixed"
          color="transparent"
          sx={{ boxShadow: "none" }}
          open={open}
        >
          <Toolbar>
            <IconButton
              color="inherit"
              aria-label="open drawer"
              onClick={() => setOpen(true)}
              edge="start"
              sx={[
                {
                  mr: 2,
                },
                open && { display: "none" },
              ]}
            >
              <ChevronRightIcon />
            </IconButton>
          </Toolbar>
        </AppBar>

        <Drawer
          sx={{
            width: drawerWidth,
            flexShrink: 0,
            "& .MuiDrawer-paper": {
              width: drawerWidth,
              boxSizing: "border-box",
            },
          }}
          variant="persistent"
          anchor="left"
          open={open}
        >
          <DrawerHeader>
            <IconButton onClick={() => setOpen(false)}>
              {theme.direction === "ltr" ? (
                <ChevronLeftIcon />
              ) : (
                <ChevronRightIcon />
              )}
            </IconButton>
          </DrawerHeader>

          <List>
            <ListItem>
              <ListItemText
                primary={"Progress"}
                primaryTypographyProps={{ style: { fontWeight: "bold" } }}
              />
            </ListItem>
            <ListItem>
              <ListItemText
                primary={`Questions Asked: ${questions.length}/${questionsLimit}`}
              />
            </ListItem>
          </List>
        </Drawer>

        <Main open={open}>
          <DrawerHeader />

          <Box pl={40} pr={40}>
            <Stack gap={2} justifyContent={"center"}>
              <Typography variant="h2" fontWeight={"bold"}>
                Welcome to the Interview
              </Typography>

              <Stack gap={2}>
                <Typography variant="h4">
                  Question: {currentQuestionIndex + 1}
                </Typography>
                <Typography>{currentQuestion?.question}</Typography>
              </Stack>

              <TextField
                value={answer}
                onChange={(e) => setAnswer(e.target.value)}
                name="answer"
                fullWidth
                placeholder="Answer"
                multiline
                minRows={3}
              />

              <Stack direction={"row"} justifyContent={"space-between"}>
                <Button
                  variant="outlined"
                  color="success"
                  onClick={() =>
                    currentQuestionIndex === lastQuestionIndex
                      ? finalSubmit()
                      : nextQuestion()
                  }
                >
                  {currentQuestionIndex === lastQuestionIndex
                    ? "Finish"
                    : "Next"}
                </Button>
              </Stack>
            </Stack>
          </Box>
        </Main>
      </Box>

      <Dialog fullWidth maxWidth="md" open={Boolean(reportData)}>
        <DialogContent>
          <Typography variant="h6" gutterBottom>
            You have completed the interview
          </Typography>

          <Typography variant="h5" color="primary">
            {reportData?.filter((item) => item.correct).length}/{questionsLimit}
          </Typography>

          <Typography variant="body1" color="textSecondary" sx={{ mt: 2 }}>
            Your score is based on the correct answers provided during the
            interview. Review your performance to identify strengths and areas
            for improvement.
          </Typography>
          
        </DialogContent>
      </Dialog>

      <Backdrop open={loading}>
        <CircularProgress />
      </Backdrop>
    </ThemeProvider>
  );
}

const darkTheme = createTheme({
  palette: {
    mode: "dark",
  },
});
