import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api } from "./api";

const TOKEN_KEY = "cinex_token";
const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_KEY));
  const [account, setAccount] = useState(null);
  const [ready, setReady] = useState(!localStorage.getItem(TOKEN_KEY));

  useEffect(() => {
    let cancelled = false;
    if (!token) {
      setAccount(null);
      setReady(true);
      return undefined;
    }
    setReady(false);
    api("/auth/me", { token })
      .then((me) => {
        if (!cancelled) setAccount(me);
      })
      .catch(() => {
        if (cancelled) return;
        localStorage.removeItem(TOKEN_KEY);
        setToken(null);
        setAccount(null);
      })
      .finally(() => {
        if (!cancelled) setReady(true);
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  const acceptSession = useCallback((payload) => {
    localStorage.setItem(TOKEN_KEY, payload.token);
    setToken(payload.token);
    setAccount(payload.account);
    setReady(true);
  }, []);

  const logout = useCallback(async () => {
    if (token) {
      try {
        await api("/auth/logout", { method: "POST", token });
      } catch {
        // Drop the token either way. A failed call still logs the owner out on this phone.
      }
    }
    localStorage.removeItem(TOKEN_KEY);
    setToken(null);
    setAccount(null);
  }, [token]);

  const value = useMemo(
    () => ({ token, account, ready, acceptSession, logout, setAccount }),
    [token, account, ready, acceptSession, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
