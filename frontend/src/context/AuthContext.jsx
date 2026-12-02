
import { createContext, useContext, useState, useEffect, useCallback } from "react";
import {
  loginUser,
  getCurrentUser,
  logoutUser,
} from "../services/authService";

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    const token = localStorage.getItem("access_token");
    if (!token) {
      setUser(null);
      return null;
    }

    try {
      const currentUser = await getCurrentUser();
      setUser(currentUser);
      return currentUser;
    } catch (error) {
      logoutUser();
      setUser(null);
      throw error;
    }
  }, []);

  useEffect(() => {
    let active = true;
    const checkAuth = async () => {
      try {
        await refreshUser();
      } catch {
        // refreshUser clears an invalid or expired session.
      } finally {
        if (active) setLoading(false);
      }
    };

    checkAuth();
    return () => { active = false; };
  }, [refreshUser]);

  const login = async (credentials) => {
    const data = await loginUser(credentials);

    localStorage.setItem("access_token", data.access_token);

    try {
      const currentUser = await getCurrentUser();
      setUser(currentUser);
      return currentUser;
    } catch (error) {
      logoutUser();
      setUser(null);
      throw error;
    }
  };

  const logout = () => {
    logoutUser();
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
