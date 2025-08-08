import React, { useState } from "react";
import {
  Button,
  TextField,
  Typography,
  Box,
  OutlinedInput,
  IconButton,
  InputLabel,
  FormControl,
  FormHelperText,
} from "@mui/material";
import { useFormik } from "formik";
import * as Yup from "yup";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../components/Contexts/Auth";
import { Visibility, VisibilityOff } from "@mui/icons-material";

// Allowed domains for email
const allowedDomains = ["nimbleaccounting.com"];

// Validation schema with Yup
const validationSchema = Yup.object({
  email: Yup.string()
    .email("Enter a valid email")
    .test("domain-check", "Email domain is not allowed", (value) => {
      if (!value) return false;
      const domain = value.split("@")[1];
      return allowedDomains.includes(domain);
    })
    .required("Email is required"),
  password: Yup.string()
    .min(8, "Password should be at least 8 characters")
    .max(20, "Password should not exceed 20 characters")
    .matches(/[a-z]/, "Password must contain at least one lowercase letter")
    .matches(/[A-Z]/, "Password must contain at least one uppercase letter")
    .matches(/\d/, "Password must contain at least one number")
    .matches(
      /[@$!%*?&#]/,
      "Password must contain at least one special character"
    )
    .required("Password is required"),
});

const Login = () => {
  const navigate = useNavigate();
  const { login } = useAuth();

  const formik = useFormik({
    initialValues: {
      email: "",
      password: "",
    },
    validationSchema: validationSchema,
    onSubmit: (values, { setFieldError }) => {
      const { email, password } = values;

      const correctEmail = "admin@nimbleaccounting.com";
      const correctPassword = "Nimble#2023";

      if (email !== correctEmail) {
        setFieldError("email", "User not found");
      } else if (password !== correctPassword) {
        setFieldError("password", "Incorrect password");
      } else {
        login();
        navigate("/home");
      }
    },
  });

  const [showPassword, setShowPassword] = useState(false);

  return (
    <Box
      sx={{
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        height: "100%",
      }}
    >
      <Box
        sx={{
          width: 500,
          padding: 4,
          boxShadow: 3,
          borderRadius: 2,
        }}
      >
        <Typography variant="h5" component="h1" textAlign="center" gutterBottom>
          Login
        </Typography>
        <form onSubmit={formik.handleSubmit}>
          <TextField
            fullWidth
            id="email"
            name="email"
            label="Email"
            value={formik.values.email}
            onChange={formik.handleChange}
            onBlur={formik.handleBlur}
            error={formik.touched.email && Boolean(formik.errors.email)}
            helperText={formik.touched.email && formik.errors.email}
            margin="normal"
            variant="outlined"
          />
          <FormControl
            error={formik.touched.password && Boolean(formik.errors.password)}
            fullWidth
            margin="normal"
          >
            <InputLabel>Password</InputLabel>
            <OutlinedInput
              id="password"
              name="password"
              label="password"
              type={showPassword ? "text" : "password"}
              value={formik.values.password}
              onChange={formik.handleChange}
              onBlur={formik.handleBlur}
              endAdornment={
                <IconButton
                  aria-label="toggle password visibility"
                  onClick={() => setShowPassword((prev) => !prev)}
                  edge="end"
                  color={
                    formik.touched.password && Boolean(formik.errors.password)
                      ? "error"
                      : "default"
                  }
                >
                  {showPassword ? <VisibilityOff /> : <Visibility />}
                </IconButton>
              }
            />
            <FormHelperText>
              {formik.touched.password && formik.errors.password}
            </FormHelperText>
          </FormControl>
          <Button
            color="primary"
            variant="contained"
            fullWidth
            type="submit"
            sx={{ marginTop: 2 }}
          >
            Login
          </Button>
        </form>
      </Box>
    </Box>
  );
};

export default Login;
