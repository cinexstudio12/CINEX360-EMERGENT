import { Link, Navigate, Route, Routes } from "react-router-dom";
import "./product.css";
import { AuthProvider, useAuth } from "./AuthContext";
import Shell from "./Shell";
import { ForgotScreen, LoginScreen, ResetScreen, SignupScreen } from "./screens/AuthScreens";
import Onboarding from "./screens/Onboarding";
import Settings from "./screens/Settings";
import { CalendarScreen, ContentScreen, DinersScreen, ResultsScreen, ReviewsScreen } from "./screens/Stubs";
import Today from "./screens/Today";

function RequireAuth() {
  const { token, ready, account } = useAuth();
  if (!ready || (token && !account)) return <p className="product-loading">Loading…</p>;
  if (!token) return <Navigate to="/app/login" replace />;
  return <Shell />;
}

function AppNotFound() {
  return (
    <div className="auth-wrap">
      <p className="product-kicker">CINEX360</p>
      <h1>That page is not in the app</h1>
      <p className="quiet">Password reset lives at Forgot password on the log-in screen.</p>
      <p className="quiet">
        <Link to="/app/login">Log in</Link>
        {" · "}
        <Link to="/app/today">Today</Link>
        {" · "}
        <Link to="/">Marketing site</Link>
      </p>
    </div>
  );
}

function ProductRoutes() {
  // Paths are relative because App.js mounts this under /app/*.
  return (
    <Routes>
      <Route path="login" element={<LoginScreen />} />
      <Route path="signup" element={<SignupScreen />} />
      <Route path="forgot" element={<ForgotScreen />} />
      <Route path="reset" element={<ResetScreen />} />
      <Route element={<RequireAuth />}>
        <Route index element={<Navigate to="/app/today" replace />} />
        <Route path="today" element={<Today />} />
        <Route path="onboarding" element={<Onboarding />} />
        <Route path="calendar" element={<CalendarScreen />} />
        <Route path="content" element={<ContentScreen />} />
        <Route path="diners" element={<DinersScreen />} />
        <Route path="reviews" element={<ReviewsScreen />} />
        <Route path="results" element={<ResultsScreen />} />
        <Route path="settings" element={<Settings />} />
      </Route>
      <Route path="*" element={<AppNotFound />} />
    </Routes>
  );
}

export default function ProductApp() {
  return (
    <AuthProvider>
      <ProductRoutes />
    </AuthProvider>
  );
}
