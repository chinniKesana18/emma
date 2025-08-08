import React, { createContext, useContext } from "react";

// Create Auth Context
const AuthContext = createContext();

// AuthProvider component to provide auth state to the app
export const AuthProvider = ({ children }) => {
  const login = () => localStorage.setItem("isLogin", true);
  const logout = () => localStorage.removeItem("isLogin");

  const isAuthenticated = () =>
    localStorage.getItem("isLogin") === "true" ? true : false;

  return (
    <AuthContext.Provider value={{ isAuthenticated, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

// Custom hook to access the auth state
export const useAuth = () => useContext(AuthContext);
