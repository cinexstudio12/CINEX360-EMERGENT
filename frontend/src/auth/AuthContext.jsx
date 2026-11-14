import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { api } from "@/lib/api";

const AuthCtx = createContext(null);

export const AuthProvider = ({ children }) => {
  // undefined = still checking the session, null = signed out
  const [user, setUser] = useState(undefined);

  useEffect(() => {
    api.get("/auth/me").then((r) => setUser(r.data)).catch(() => setUser(null));
  }, []);

  const login = useCallback(async (email, password) => {
    const r = await api.post("/auth/login", { email, password });
    setUser(r.data);
    return r.data;
  }, []);

  const signup = useCallback(async (form) => {
    const r = await api.post("/auth/signup", form);
    setUser(r.data);
    return r.data;
  }, []);

  const logout = useCallback(async () => {
    await api.post("/auth/logout").catch(() => {});
    setUser(null);
  }, []);

  // Sign out on every device, including this one
  const logoutAll = useCallback(async () => {
    await api.post("/auth/logout-all").catch(() => {});
    setUser(null);
  }, []);

  const refresh = useCallback(async () => {
    const r = await api.get("/auth/me").catch(() => null);
    setUser(r ? r.data : null);
  }, []);

  const value = useMemo(() => ({ user, loading: user === undefined, login, signup, logout, logoutAll, refresh, setUser }),
    [user, login, signup, logout, logoutAll, refresh]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
};

export const useAuth = () => useContext(AuthCtx);

export const RequireAuth = ({ children }) => {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <div className="min-h-screen bg-[var(--bg)]" />;
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  return children;
};
