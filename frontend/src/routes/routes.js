import { createBrowserRouter, Navigate, Outlet } from "react-router-dom";

import { useAuth } from "../components/Contexts/Auth";
import Login from "./Login/Login";
import Home from "./Home/Home";
import { v4 as uuidv4 } from "uuid";
import Resume from "./Resume/Resume";
import Interview from "./Interview/Interview";

const ProtectedRoute = () => {
  const { isAuthenticated, logout } = useAuth();

  if (!isAuthenticated()) {
    logout();
    return <Navigate to="/" />;
  }

  return <Outlet />;
};

// This is a demo/proof of concept (POC) build, so there is no user system or database in place.
// Some parts are hardcoded, including user credentials.
// For rooms, we are not maintaining any database records or storing messages.
// A room ID is generated using UUID for each time route mount.

// Once the POC is complete, we will integrate with the database to store messages and implement room validation.

const INTERVIEW_URL = "https://agent.nimbleio.ai/interview_api";

const router = createBrowserRouter([
  {
    path: "/",
    element: <Login />,
  },
  {
    path: "/interview",
    loader: async ({ request }) => {
      const url = new URL(request.url);
      const interviewID = url.searchParams.get("i");
      if (!interviewID || interviewID.trim() === "") {
        throw new Error("unauthorized");
      }

      let res = await fetch(
        `${INTERVIEW_URL}/get_session?interview_id=${interviewID}`
      );

      let data = await res.json();
      return { ...data, interviewID };
    },
    element: <Interview />,
  },
  {
    element: <ProtectedRoute />,
    children: [
      {
        path: "/home",
        loader: () => {
          return { roomID: uuidv4() };
        },
        element: <Home />,
      },
      {
        path: "/resume",
        loader: async ({ request }) => {
          const url = new URL(request.url);
          const email = url.searchParams.get("email");
          if (!email || email.trim() === "") {
            throw new Error("Email is required and cannot be empty");
          }

          const res = await fetch(
            `https://chat.nimbleio.ai/rag/resume?email=${email}`
          );
          const resumeData = await res.json();

          if (!resumeData || Object.keys(resumeData).length === 0) {
            throw new Error("Resume data not found");
          }

          return { resumeData, email };
        },
        element: <Resume />,
      },
    ],
  },
]);

export default router;
