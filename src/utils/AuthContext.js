import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { FASTAPI_BASE_URL } from "./constants";

const AuthContext = createContext(null);

const requestAuth = async (path, method, body) => {
  let response;
  try {
    response = await fetch(`${FASTAPI_BASE_URL}/auth${path}`, {
      method,
      credentials: "include",
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error("Could not reach the authentication service. Check that FastAPI is running.");
    }
    throw error;
  }

  const payload = await response.json();
  if (!response.ok) {
    const detail = Array.isArray(payload.detail)
      ? payload.detail.map((issue) => issue.msg).join(" ")
      : payload.detail;
    throw new Error(detail || "Authentication request failed.");
  }
  return payload;
};

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;

    const restoreSession = async () => {
      try {
        const response = await fetch(`${FASTAPI_BASE_URL}/auth/me`, {
          credentials: "include",
        });
        if (response.status === 401) return;

        const payload = await response.json();
        if (!response.ok) {
          throw new Error(payload.detail || "Could not verify the current session.");
        }
        if (active) setUser(payload);
      } catch (error) {
        console.error("Could not restore the authentication session:", error);
      } finally {
        if (active) setLoading(false);
      }
    };

    restoreSession();
    return () => {
      active = false;
    };
  }, []);

  const register = (details) => requestAuth("/register", "POST", details);

  const login = async (credentials) => {
    const loggedInUser = await requestAuth("/login", "POST", credentials);
    setUser(loggedInUser);
    return loggedInUser;
  };

  const logout = async () => {
    await requestAuth("/logout", "POST");
    setUser(null);
  };

  const value = useMemo(
    () => ({ user, loading, register, login, logout }),
    [user, loading]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }
  return context;
};
