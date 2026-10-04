import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { fetchMe, googleLogin, loginUser, registerUser, updateProfile as updateProfileApi } from "../api/auth.js";

const AuthContext = createContext(null);
const TOKEN_KEY = "signal_token";

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_KEY));
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;

    async function loadUser() {
      if (!token) {
        setLoading(false);
        return;
      }
      try {
        const me = await fetchMe(token);
        if (!cancelled) setUser(me);
      } catch {
        // Token is missing/expired/invalid — clear it and fall back to login.
        if (!cancelled) {
          setToken(null);
          localStorage.removeItem(TOKEN_KEY);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadUser();
    return () => {
      cancelled = true;
    };
  }, [token]);

  const persistToken = (nextToken) => {
    setToken(nextToken);
    if (nextToken) {
      localStorage.setItem(TOKEN_KEY, nextToken);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
  };

  const login = useCallback(async (email, password) => {
    const res = await loginUser({ email, password });
    persistToken(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const register = useCallback(async (email, displayName, password) => {
    const res = await registerUser({ email, displayName, password });
    persistToken(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const loginWithGoogle = useCallback(async (credential) => {
    const res = await googleLogin(credential);
    persistToken(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const logout = useCallback(() => {
    persistToken(null);
    setUser(null);
  }, []);

  const updateProfile = useCallback(
    async (displayName) => {
      const updated = await updateProfileApi({ displayName }, token);
      setUser(updated);
      return updated;
    },
    [token]
  );

  const value = { token, user, loading, login, register, loginWithGoogle, logout, updateProfile };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within an AuthProvider");
  return ctx;
}
