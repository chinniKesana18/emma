import { RouterProvider } from "react-router-dom";
import router from "./routes/routes";
import { AuthProvider } from "./components/Contexts/Auth";

import { createTheme, ThemeProvider } from "@mui/material/styles";

const theme = createTheme({
  typography: {
    fontFamily: "'Inter', 'Open Sans', sans-serif",
  },
});

function App() {
  return (
    <ThemeProvider theme={theme}>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
